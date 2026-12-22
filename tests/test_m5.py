"""M5 rules: D46 scoring, router passage selection (expansion skipping), writer-answer reuse."""
from types import SimpleNamespace

import pytest

from pipelines.evaluation import m5


def chunk(cid, expansion=False, parent="p"):
    citation = f"GDPR Article 5, Expansion (question {cid})" if expansion else f"GDPR Article 5, Paragraph {cid}"
    return SimpleNamespace(chunk_id=cid, citation=citation, parent_id=parent)


# D46 ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["decline", "invalid", "clarify"])
def test_unanswered_row_counts_zero_facts(action):
    s = m5.score_correctness(action, None, 3)
    assert (s["present"], s["total"], s["score"], s["answered"]) == (0, 3, 1, False)


def test_answered_row_uses_judge_verdicts():
    s = m5.score_correctness("answer", ["present", "present", "missing_or_wrong", "missing_or_wrong"], 4)
    assert (s["present"], s["score"], s["answered"]) == (2, 3, True)


def test_answered_row_without_verdicts_is_an_error():
    with pytest.raises(ValueError):
        m5.score_correctness("answer", None, 2)


def test_headline_includes_unanswered_and_answered_only_does_not():
    rows = [m5.score_correctness("answer", ["present", "present"], 2), m5.score_correctness("decline", None, 2)]
    s = m5.summarise_correctness(rows)
    assert s["headline"] == {"n": 2, "mean_score": 3.0, "facts_present": 2, "facts_total": 4, "fact_share": 0.5}
    assert s["answered_only"]["n"] == 1 and s["answered_only"]["mean_score"] == 5


# expansion skipping -------------------------------------------------------------------------------

def test_expansions_are_skipped_and_next_real_chunks_taken():
    ranked = [chunk(1), chunk(2, expansion=True), chunk(3), chunk(4, expansion=True), chunk(5), chunk(6), chunk(7), chunk(8)]
    picked, skipped = m5.decider_chunks(ranked)
    assert [c.chunk_id for c in picked] == [1, 3, 5, 6, 7]
    assert skipped == {"expansion": 2, "parent": 0}


def test_parent_documents_are_not_paragraph_chunks():
    ranked = [chunk(1, parent=None)] + [chunk(i) for i in range(2, 8)]
    picked, skipped = m5.decider_chunks(ranked)
    assert [c.chunk_id for c in picked] == [2, 3, 4, 5, 6]
    assert skipped == {"expansion": 0, "parent": 1}


def test_hits_below_the_fifth_chunk_are_not_counted_as_skipped():
    ranked = [chunk(i) for i in range(5)] + [chunk(9, expansion=True)]
    assert m5.decider_chunks(ranked)[1] == {"expansion": 0, "parent": 0}


# answer reuse -------------------------------------------------------------------------------------

B = {"id": "Q001", "turn": 1, "prompt_hash": "abc", "answer": "text", "v1_action": "answer"}


def test_same_prompt_reuses_b_answer():
    assert m5.reuse_answer(B, "abc") is B


def test_different_prompt_stops():
    with pytest.raises(m5.PromptMismatch):
        m5.reuse_answer(B, "other")


def test_final_action():
    assert m5.final_action("answer", B) == "answer"
    assert m5.final_action("answer", {**B, "v1_action": "decline"}) == "decline"  # writer abstained (D8)
    assert m5.final_action("decline", None) == "decline"
    assert m5.final_action("clarify", None) == "clarify"
    assert m5.final_action("fallback", None) == "invalid"
    with pytest.raises(ValueError):
        m5.final_action("answer", None)
