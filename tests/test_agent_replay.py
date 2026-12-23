"""M6b: replay helpers and the answered-with-article metric."""
import json
from types import SimpleNamespace

import pytest

from scripts.replay_agent import clean, fill, merge_by_turns
from scripts.report_agent import answered_with_article


def chunks(*ids):
    return [SimpleNamespace(chunk_id=i) for i in ids]


def test_clean_removes_the_regulation_name():
    assert clean("GDPR consent under the General Data Protection Regulation") == "consent under the"
    assert clean("right to object gdpr") == "right to object"


def test_merge_by_turns_without_repeats():
    merged = merge_by_turns([chunks(1, 2, 3, 4), chunks(1, 5, 6)])
    assert [c.chunk_id for c in merged] == [1, 2, 5, 3, 6]
    assert merge_by_turns([]) == []


def test_fill_puts_covered_first():
    assert fill([9, 2], [1, 2, 3, 4, 5]) == [9, 2, 1, 3, 4]


def rec(action, relevant, *covered):
    return {"action": action, "relevant": relevant, "parts": [{"label": "covered", "article": a} for a in covered]}


def test_answered_with_article():
    assert answered_with_article(rec("answer", [21], 17, 21))
    assert not answered_with_article(rec("answer", [5, 13], 4, 6))  # right action, wrong basis
    assert not answered_with_article(rec("decline", [5], 5))


def test_format_check_stops_at_two_rejected_rows(tmp_path):
    from pipelines.agent import loop
    from scripts import run_agent

    def rec(i, bad, sha=loop.prompt_sha256(1), schema=run_agent.schema_sha256()):
        return {"id": i, "prompt_sha256": sha, "schema_sha256": schema,
                "decisions": [{"replies": [{"format_error": bad}]}]}

    path = tmp_path / "check.jsonl"
    with pytest.raises(SystemExit):
        run_agent.require_format_check(path)                       # not run
    for recs, ok in (([rec("Q026", True), rec("Q046b", False), rec("Q056", False)], True),
                     ([rec("Q026", True), rec("Q046b", True), rec("Q056", False)], False),
                     ([rec("Q026", False), rec("Q046b", False)], False),                   # unfinished
                     ([rec(i, False, "old") for i in run_agent.FORMAT_ROWS], False),        # another prompt
                     ([rec(i, False, schema="old") for i in run_agent.FORMAT_ROWS], False)):  # another schema
        path.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
        if ok:
            run_agent.require_format_check(path)
        else:
            with pytest.raises(SystemExit):
                run_agent.require_format_check(path)


def test_check_rows_count_in_the_pass_as_they_are(tmp_path):
    from scripts import run_agent

    rec = {"id": "Q026", "prompt_sha256": run_agent.version()[0], "schema_sha256": run_agent.version()[1], "x": 1}
    check, tune = tmp_path / "check.jsonl", tmp_path / "tune.jsonl"
    check.write_text(json.dumps(rec) + "\n" + json.dumps({**rec, "id": "Q056", "schema_sha256": "old"}) + "\n",
                     encoding="utf-8")
    run_agent.adopt_check_rows(check, tune)
    run_agent.adopt_check_rows(check, tune)
    assert run_agent.read_jsonl(tune) == [rec]


def test_d54_verdict_and_freeze_rule():
    from scripts.report_agent_v3 import freeze, verdict

    assert verdict(15, 1, True) == "PASS" and verdict(14, 0, True) == "FAIL" and verdict(20, 2, True) == "FAIL"
    assert verdict(20, 0, False).startswith("not decided")
    assert freeze((13, 9), (14, 2)).startswith("Freeze v3")
    assert freeze((13, 9), (13, 10)).startswith("Freeze v3")
    assert freeze((13, 9), (13, 8)).startswith("Freeze v1")
    assert "does not settle" in freeze((13, 9), (13, 9))
