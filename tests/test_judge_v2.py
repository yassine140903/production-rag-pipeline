import pytest

from core import llm
from core.llm import DailyLimitReached, LLMResult, TransportError, Usage
from pipelines.evaluation import judge_v2 as j

def judged(n_facts=1, verdicts=None, f_score=4):
    import json
    verdicts = verdicts or ["present"] * n_facts
    return json.dumps({"faithfulness": {"reason": "ok", "score": f_score},
                       "key_facts": [{"fact_no": i + 1, "reason": "r", "verdict": v} for i, v in enumerate(verdicts)]})


GOOD = judged(1)


def res(text, hit=False):
    return LLMResult(text=text, tool_calls=[], raw={}, usage=Usage(10, 5, None, 15), latency_s=0.5, cache_hit=hit,
                     provider="groq", model="m", rate_limits={})


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("JUDGE_GEMINI_MODEL", "gemma-4-31b-it")


def patch_calls(monkeypatch, replies):
    """Replace call_llm with a scripted sequence of results / exceptions; returns the call log."""
    log, it = [], iter(replies)

    def fake(role, messages, tools=None, **kw):
        log.append((role, messages, kw))
        r = next(it)
        if isinstance(r, Exception):
            raise r
        llm.request_count += 1
        return r
    monkeypatch.setattr(j, "call_llm", fake)
    return log


# ---- parser
def test_parse_plain_fenced_and_thought():
    out, err = j.parse_judge_output(GOOD, 1)
    assert err is None and out["faithfulness"]["score"] == 4 and out["key_facts"][0]["verdict"] == "present"
    assert j.parse_judge_output(f"```json\n{GOOD}\n```", 1)[0]["correctness"]["score"] == 5
    out, err = j.parse_judge_output(f'<thought>maybe {{"x": 1}} hmm</thought>\n{GOOD}', 1)
    assert err is None and out["faithfulness"]["reason"] == "ok"


def test_parse_takes_last_valid_object_and_ignores_braces_in_strings():
    first = judged(1, f_score=1)
    assert j.parse_judge_output(first + "\nfinal:\n" + GOOD, 1)[0]["faithfulness"]["score"] == 4
    braces = GOOD.replace('"reason": "ok"', '"reason": "a } b { c"', 1)
    assert j.parse_judge_output(braces, 1)[0]["faithfulness"]["reason"] == "a } b { c"


@pytest.mark.parametrize("verdicts,expected", [
    (["present"] * 4, 5), (["present"] * 3 + ["missing_or_wrong"], 4), (["present", "present", "missing_or_wrong", "missing_or_wrong"], 3),
    (["present"] + ["missing_or_wrong"] * 3, 2), (["missing_or_wrong"] * 4, 1),
    (["present", "present", "present", "contradicted"], 1), (["contradicted"] + ["present"] * 3, 1),
])
def test_correctness_derived_from_verdicts(verdicts, expected):
    out, err = j.parse_judge_output(judged(4, verdicts), 4)
    assert err is None and out["correctness"]["score"] == expected
    assert out["correctness"]["total"] == 4 and out["correctness"]["present"] == verdicts.count("present")


def test_correctness_rounding_half_up_and_odd_counts():
    d = j.derive_correctness
    assert d(["present", "missing_or_wrong"])["score"] == 3        # 1 + 4*0.5 = 3
    assert d(["present"] + ["missing_or_wrong"] * 2)["score"] == 2  # 1 + 1.33 = 2.33 -> 2
    assert d(["present"] * 2 + ["missing_or_wrong"])["score"] == 4  # 1 + 2.67 = 3.67 -> 4
    assert d(["present"] + ["missing_or_wrong"] * 4)["score"] == 2  # 1 + 0.8 = 1.8 -> 2
    assert d(["present"] + ["missing_or_wrong"] * 7)["score"] == 2  # 1 + 0.5 = 1.5 -> 2 (half up)
    with pytest.raises(ValueError):
        d([])


def test_raw_verdicts_are_kept_and_order_normalised():
    import json
    obj = json.loads(judged(3, ["present", "missing_or_wrong", "contradicted"]))
    obj["key_facts"].reverse()
    out, _ = j.parse_judge_output(json.dumps(obj), 3)
    assert [k["fact_no"] for k in out["key_facts"]] == [1, 2, 3]
    assert [k["verdict"] for k in out["key_facts"]] == ["present", "missing_or_wrong", "contradicted"]
    assert out["correctness"]["contradicted"] is True


@pytest.mark.parametrize("bad", [
    "", "no json here", '{"faithfulness": {"score": 6, "reason": ""}, "key_facts": []}',
    '{"faithfulness": {"score": 4.5, "reason": ""}, "key_facts": []}', '{"faithfulness": {"score": "4", "reason": ""}}',
    '{"faithfulness": {"score": true, "reason": ""}, "key_facts": []}', '{"score": 4}', "[1,2]", '{"faithfulness": {"score": 4,',
])
def test_parse_rejects_invalid_shapes(bad):
    out, err = j.parse_judge_output(bad, 1)
    assert out is None and err


@pytest.mark.parametrize("mutate", [
    lambda o: o["key_facts"].clear(),                                      # no facts
    lambda o: o["key_facts"].append({"fact_no": 2, "reason": "", "verdict": "present"}),   # too many
    lambda o: o["key_facts"][0].update(verdict="maybe"),                   # bad verdict
    lambda o: o["key_facts"][0].update(fact_no=2),                         # wrong numbering
    lambda o: o["key_facts"].append(dict(o["key_facts"][0])),              # duplicate
    lambda o: o["key_facts"][0].update(fact_no="1"),                       # not an int
    lambda o: o.__setitem__("key_facts", "present"),                       # not a list
])
def test_parse_rejects_bad_key_fact_lists(mutate):
    import json
    obj = json.loads(judged(1))
    mutate(obj)
    out, err = j.parse_judge_output(json.dumps(obj), 1)
    assert out is None and err


def test_parse_none_and_no_facts():
    assert j.parse_judge_output(None, 1) == (None, "empty reply")
    assert j.parse_judge_output(GOOD, 0)[0] is None


# ---- prompt
def test_prompt_file_loads_and_fills_placeholders():
    msgs = j.build_messages("Q {x}?", "CTX {y}", ["a: one", "b: two"], "ANS")
    sysm = " ".join(msgs[0]["content"].split())
    assert msgs[0]["role"] == "system" and "FAITHFULNESS" in sysm and "KEY FACTS" in sysm
    assert "Restating facts given in the question (including any clarification the user gave) is supported" in sysm
    assert "missing_or_wrong" in sysm and "contradicted" in sysm and "BEFORE the score" in sysm
    u = msgs[1]["content"]
    assert "Q {x}?" in u and "CTX {y}" in u and "1. a: one" in u and "2. b: two" in u and u.rstrip().endswith("ANS")
    assert "{{" not in u


def test_one_prompt_for_both_candidates(monkeypatch):
    log = patch_calls(monkeypatch, [res(GOOD), res(GOOD)])
    j.judge_row("judge_groq", "q", "c", ["f"], "a")
    j.judge_row("judge_gemini", "q", "c", ["f"], "a")
    assert log[0][1] == log[1][1]


# ---- row
def test_judge_row_ok_records_host_and_attempts(monkeypatch):
    patch_calls(monkeypatch, [res(GOOD)])
    r = j.judge_row("judge_groq", "q", "c", ["f"], "a")
    assert r.status == "ok" and r.scores["faithfulness"]["score"] == 4 and not r.repaired
    assert r.scores["correctness"]["score"] == 5 and r.scores["key_facts"][0]["verdict"] == "present"
    assert r.attempts == 1 and r.serving_host["url_host"] == "api.groq.com" and r.provider == "groq"
    assert r.wall_s >= 0 and isinstance(r.wall_s, float)


def test_gemma_gets_extra_tries_and_attempt_count_includes_retries(monkeypatch):
    log = patch_calls(monkeypatch, [res(GOOD)])
    j.judge_row("judge_gemini", "q", "c", ["f"], "a")
    assert log[0][2]["max_tries"] == 10 and log[0][2]["temperature"] == 0

    def fake(role, messages, tools=None, **kw):  # simulates 2 x 503 retried inside core.llm, then success
        llm.request_count += 3
        return res(GOOD)
    monkeypatch.setattr(j, "call_llm", fake)
    assert j.judge_row("judge_gemini", "q", "c", ["f"], "a").attempts == 3


def test_repair_retry_succeeds_and_is_not_cached(monkeypatch):
    log = patch_calls(monkeypatch, [res("Sure! Here you go"), res(GOOD)])
    r = j.judge_row("judge_groq", "q", "c", ["f"], "a")
    assert r.status == "ok" and r.repaired and r.attempts == 2
    assert "bypass_cache" not in log[0][2] and log[1][2]["bypass_cache"] is True
    assert log[1][1][-2] == {"role": "assistant", "content": "Sure! Here you go"}


def test_parse_failed_after_one_repair_is_marked_not_scored(monkeypatch):
    log = patch_calls(monkeypatch, [res("nope"), res("still nope")])
    r = j.judge_row("judge_groq", "q", "c", ["f"], "a")
    assert r.status == "parse_failed" and r.scores is None and "repair" in r.error and len(log) == 2


# ---- batch
ROWS = [{"key": i, "question": "q", "context": "c", "key_facts": ["f"], "answer": "a"} for i in range(4)]


def test_batch_stops_cleanly_at_daily_limit(monkeypatch):
    patch_calls(monkeypatch, [res(GOOD), res(GOOD), DailyLimitReached("rpd", "3h")])
    out = j.judge_batch("judge_gemini", ROWS)
    assert out.finished == 2 and "daily limit" in out.stopped and "2/4" in out.stopped


def test_batch_stops_cleanly_on_transport_error(monkeypatch):
    patch_calls(monkeypatch, [res(GOOD), TransportError("HTTP 503 after 6 tries", 503)])
    out = j.judge_batch("judge_gemini", ROWS)
    assert out.finished == 1 and "transport failure" in out.stopped


def test_batch_all_rows(monkeypatch):
    patch_calls(monkeypatch, [res(GOOD)] * 4)
    out = j.judge_batch("judge_groq", ROWS)
    assert out.finished == 4 and out.stopped is None and [k for k, _ in out.results] == [0, 1, 2, 3]
