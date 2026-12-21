import pytest

from pipelines.evaluation import v1_runner as v
from pipelines.query import generator


def test_writer_messages_are_v1s_prompt_byte_for_byte():
    m = v.writer_messages("Q?", "CTX")
    assert m[0] == {"role": "system", "content": generator.SYSTEM_PROMPT}
    assert m[1]["content"] == generator.USER_TEMPLATE.format(context="CTX", question="Q?")
    assert v.prompt_hash(m) == v.prompt_hash(v.writer_messages("Q?", "CTX"))
    assert v.prompt_hash(m) != v.prompt_hash(v.writer_messages("Q2?", "CTX"))


def test_v1_action_d8_mapping():
    assert v.v1_action("I cannot answer this based on the available context.") == "decline"
    assert v.v1_action("Text. I cannot answer this based on the available context") == "decline"
    assert v.v1_action("Art 15 gives access [Source: Article 15(1)]") == "answer"
    assert v.v1_action("Partly: ... limitations noted.") == "answer"


def test_turn2_question():
    assert v.turn2_question("Is it ok?", "I live in Germany.") == "Is it ok? I live in Germany."


def test_work_items_cover_test_rows_and_answer_turn2_only():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("run_v1_eval", pathlib.Path("scripts/run_v1_eval.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from core.dataset_schema import load_questions
    items = mod.work_items(load_questions("data/real_questions.json"))
    t1 = [i for i in items if i[1] == 1]
    t2 = [i for i in items if i[1] == 2]
    assert len(t1) == 55 and len(t2) == 7
    assert "Q043" not in {q.id for q, _, _ in t2}
    assert {q.id for q, _, _ in t2} == {"Q010", "Q057a", "Q071", "Q072", "Q073", "Q074", "Q075"}
    assert all(q.split == "test" for q, _, _ in items)


class Clock:
    def __init__(self): self.t = 0.0
    def now(self): return self.t
    def sleep(self, s): self.t += s


def test_pacer_keeps_window_under_budget_and_min_gap():
    c = Clock()
    p = v.Pacer(tpm=7000, min_gap_s=6.5, clock=c.now, sleep=c.sleep)
    p.wait(3000); p.record(3000)
    assert p.wait(3000) == pytest.approx(6.5)       # min gap only: 6000 <= 7000
    p.record(3000)
    waited = p.wait(3000)                            # 6000 in window + 3000 > 7000 -> wait for the oldest to leave
    assert c.t >= 60.5 and waited > 40
    assert sum(n for t, n in p.window if c.t - t < 60) + 3000 <= 7000


def _load_script():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("run_v1_eval", pathlib.Path("scripts/run_v1_eval.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_judge_relevant_records_come_first():
    from core.dataset_schema import load_questions
    items = _load_script().work_items(load_questions("data/real_questions.json"))
    assert len(items) == 62
    first, rest = items[:42], items[42:]
    assert {(q.expected_action, t) for q, t, _ in first} <= {("answer_single", 1), ("answer_multi", 1), ("clarify", 2)}
    assert sum(1 for _, t, _ in first if t == 2) == 7 and len(rest) == 20
    assert {(q.expected_action, t) for q, t, _ in rest} == {("decline", 1), ("clarify", 1)}


def test_token_tally_counts_only_live_calls_in_last_24h():
    m = _load_script()
    now = 1_000_000.0
    recs = [{"cache_hit": False, "ts": now - 100, "usage": {"total_tokens": 3000}},
            {"cache_hit": True, "ts": now - 100, "usage": {"total_tokens": 9000}},
            {"cache_hit": False, "ts": now - 90_000, "usage": {"total_tokens": 5000}},
            {"cache_hit": None, "ts": now, "usage": None},
            {"cache_hit": False, "ts": now - 5, "usage": {"prompt_tokens": 100, "completion_tokens": 50}}]
    assert m.tokens_today(recs, now) == 3150
    assert m.TOKEN_STOP == 190_000
