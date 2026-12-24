"""M7 test runner (scripts/run_m7.py) with mocked LLMs and a fake search. No network, no real dataset rows."""
import json
from types import SimpleNamespace

import pytest

from core.llm import DailyLimitReached, LLMResult, Usage
from pipelines.evaluation.v1_runner import ABSTENTION, Pacer, prompt_hash, writer_messages
from scripts import run_m5, run_m7
from tests.test_agent import Decider, Search, chunk, reply

POOL = [chunk(i) for i in range(1, 8)]
ANSWER = reply("answer", parts=[{"need": "a", "label": "covered", "article": 1}])
MISSING = reply("answer", parts=[{"need": "a", "label": "covered", "article": 1},
                                 {"need": "the other bit", "label": "not_found", "search_query": "q"}])
DECLINE = reply("decline", reason="outside", parts=[{"need": "a", "label": "other_law"}])
SEARCH = reply("search", query="q", parts=[{"need": "the other bit", "label": "not_found", "search_query": "q"}])
ASK = reply("ask_clarification", question="Where?", parts=[{"need": "a", "label": "user_must_say"}])


def question(qid, expected="answer_single", missing_info=None, turn2=None):
    return SimpleNamespace(id=qid, question=f"Question {qid}?", expected_action=expected, turn2_action=turn2,
                           missing_info=missing_info, split="test", relevant_articles=["1"],
                           key_facts=["a fact"])


def item(q, turn=1):
    return q, turn, f"{q.question} {q.missing_info}" if turn == 2 else q.question


def writer(*texts):
    queue, seen = list(texts), []

    def call(messages):
        seen.append(messages)
        value = queue.pop(0)
        if isinstance(value, Exception):
            raise value
        return LLMResult(text=value, tool_calls=[], raw={}, usage=Usage(10, 5, None, 15), latency_s=0.2,
                         cache_hit=False, provider="groq", model="openai/gpt-oss-120b")
    call.seen = seen
    return call


def pacer():
    return Pacer(10**9, 0)


def files(tmp_path):
    return tmp_path / "d.jsonl", tmp_path / "a.jsonl", tmp_path / "t.jsonl"


def decide(tmp_path, items, *replies):
    d = files(tmp_path)[0]
    assert run_m7.run_decisions(items, Search(POOL), Decider(*replies), d)
    return run_m5.read_jsonl(d)


def test_an_answer_decision_keeps_the_loops_writer_input(tmp_path):
    [rec] = decide(tmp_path, [item(question("T1"))], ANSWER)
    context = rec["writer_input"]["context"]
    assert rec["action"] == "answer" and rec["outcome"] is None and rec["text"] is None and "writer" not in rec
    assert context.startswith("CONTEXT 1") and rec["writer_articles"] == [1]
    assert rec["writer_input"]["prompt_hash"] == prompt_hash(writer_messages("Question T1?", context))
    assert rec["first_search_articles"] and rec["shown_articles"] and rec["decisions"][0]["calls"]


def test_turn_2_sends_the_reply_with_the_question(tmp_path):
    q = question("T2", "clarify", missing_info="I am in France.", turn2="answer")
    decider = Decider(ANSWER)
    d = files(tmp_path)[0]
    run_m7.run_decisions([item(q, 2)], Search(POOL), decider, d)
    [rec] = run_m5.read_jsonl(d)
    assert rec["turn"] == 2 and rec["question_sent"] == "Question T2? I am in France."
    assert "I am in France." in decider.calls[0][0][1]["content"]
    assert "ask_clarification" not in decider.calls[0][1]


def test_a_daily_limit_saves_the_finished_rows_and_a_rerun_skips_them(tmp_path):
    items = [item(question("T1")), item(question("T2"))]

    def limited(messages, tools):
        if "Question T2?" in messages[1]["content"]:
            raise DailyLimitReached("neurons")
        return ANSWER

    d = files(tmp_path)[0]
    assert not run_m7.run_decisions(items, Search(POOL), limited, d)
    assert [r["id"] for r in run_m5.read_jsonl(d)] == ["T1"]
    decider = Decider(DECLINE)
    assert run_m7.run_decisions(items, Search(POOL), decider, d)
    assert len(decider.calls) == 1 and [r["id"] for r in run_m5.read_jsonl(d)] == ["T1", "T2"]


def test_the_writer_runs_only_on_answer_rows_and_parts_not_found_stay_out(tmp_path):
    items = [item(question(i)) for i in ("T1", "T2", "T3", "T4")]
    records = decide(tmp_path, items, SEARCH, SEARCH, MISSING, DECLINE, ASK, ANSWER)  # T1 answers with a part missing
    assert records[0]["parts_not_found"] == ["the other bit"]
    assert [r["action"] for r in records] == ["answer", "decline", "ask_clarification", "answer"]
    d, a, t = files(tmp_path)
    write = writer("The answer.", ABSTENTION)
    assert run_m7.run_answers(d, a, write, pacer(), lambda m: False)
    assert len(write.seen) == 2
    assert write.seen[0] == writer_messages("Question T1?", records[0]["writer_input"]["context"])
    assert run_m7.merge(d, a, t) == 4
    rows = run_m5.read_jsonl(t)
    assert [r["v1_action"] for r in rows] == ["answer", "decline", "clarify", "decline"]  # abstention = decline (D8)
    assert rows[0]["answer"] == "The answer." and rows[1]["answer"] is None


def test_answers_resume_after_a_limit(tmp_path):
    decide(tmp_path, [item(question("T1")), item(question("T2"))], ANSWER, ANSWER)
    d, a, t = files(tmp_path)
    assert not run_m7.run_answers(d, a, writer("One.", DailyLimitReached("tokens")), pacer(), lambda m: False)
    assert run_m7.merge(d, a, t) == 1  # the unwritten answer row is left out, not scored
    again = writer("Two.")
    assert run_m7.run_answers(d, a, again, pacer(), lambda m: False)
    assert len(again.seen) == 1 and run_m7.merge(d, a, t) == 2


def test_judge_reads_the_agents_rows_and_reuses_identical_inputs(tmp_path, monkeypatch):
    q = question("T1")
    out, prior, agent, b = (tmp_path / n for n in ("j.jsonl", "prior.jsonl", "agent.jsonl", "b.jsonl"))
    row = {"id": "T1", "turn": 1, "v1_action": "answer", "question_sent": "Question T1?", "context": "C",
           "answer": "The answer."}
    other = {**row, "answer": "Another answer."}
    for path, value in ((b, row), (agent, other)):
        path.write_text(json.dumps(value) + "\n", encoding="utf-8")
    msgs = run_m5.judge_v2.build_messages("Question T1?", "C", q.key_facts, "The answer.")
    prior.write_text(json.dumps({"system": "B", "id": "T1", "turn": 1, "judge_prompt_hash": prompt_hash(msgs),
                                 "status": "ok", "reused_from": None}) + "\n", encoding="utf-8")
    judged = []

    def judge_row(role, text, context, facts, answer):
        judged.append(answer)
        return SimpleNamespace(status="ok", scores={}, error=None, repaired=False, attempts=1, cache_hit=True,
                               usage={}, latency_s=0.1, model="m", provider="groq", serving_host={})

    monkeypatch.setattr(run_m5.judge_v2, "judge_row", judge_row)
    monkeypatch.setattr(run_m5, "cached", lambda *a, **k: True)
    run_m5.run_judge([q], systems=(("C2", b), ("D", agent)), out_path=out, prior=prior)
    recs = run_m5.read_jsonl(out)
    assert [(r["system"], r["reused_from"]) for r in recs] == [("C2", "B"), ("D", None)]
    assert judged == ["Another answer."]


def test_router_check(tmp_path):
    items = [item(question("T1"))]
    d, c, b = files(tmp_path)
    run_m5.append(d, {"id": "T1", "turn": 1, "action": "answer"})
    run_m5.append(b, {"id": "T1", "turn": 1, "answer": "x", "prompt_hash": "h"})
    run_m5.append(c, {"id": "T1", "turn": 1, "router_action": "answer", "answer": "x", "prompt_hash": "h"})
    assert run_m7.check_router(items, d, c, b) == []
    assert run_m7.check_router(items + [item(question("T2"))], d, c, b) == ["no decision for T2 t1", "no row for T2 t1"]
    c.write_text(c.read_text(encoding="utf-8").replace('"x"', '"y"'), encoding="utf-8")
    assert run_m7.check_router(items, d, c, b) == ["T1 t1: not System B's answer to the same input"]


@pytest.mark.parametrize("diff, untracked", [(" core/llm.py | 2 +-", ""), ("", "?? prompts/new.md")])
def test_the_freeze_check_stops_on_any_change(diff, untracked):
    with pytest.raises(SystemExit):
        run_m7.freeze_check(git=lambda *args: diff if args[0] == "diff" else untracked)


def test_the_freeze_check_passes_on_a_clean_tree():
    run_m7.freeze_check(git=lambda *args: "")


def test_report_decline_reasons_and_sign_test():
    from scripts.report_m7 import better_worse, decline_reason

    def rec(action="decline", fallback=False, label="not_found", left=0):
        return {"action": action, "fallback_form": fallback, "parts": [{"label": label}],
                "decisions": [{"searches_left": left}]}

    assert decline_reason(rec(action="answer")) == "writer abstention"
    assert decline_reason(rec(fallback=True, label="other_law")) == "fallback_form"
    assert decline_reason(rec(label="other_law", left=2)) == "another law"
    assert decline_reason(rec()) == "out of searches"
    assert decline_reason(rec(label="covered", left=1)) == "other"
    assert better_worse([2, 2, 2, 1], [1, 1, 1, 1]) == (3, 0, 0.25)
