"""M6b: replay helpers and the answered-with-article metric."""
from types import SimpleNamespace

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
