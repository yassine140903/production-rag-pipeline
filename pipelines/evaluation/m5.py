"""M5 baselines: pure rules shared by the runners and the report (no I/O, no LLM).

Systems: A = v1 as shipped, B = v1 writer prompt on retrieval v2, C = router on retrieval v2 (reuses B's answers).
"""
from __future__ import annotations

from typing import Any, Sequence

ROUTER_CHUNKS = 5


def decider_chunks(reranked: Sequence[Any], k: int = ROUTER_CHUNKS) -> tuple[list[Any], dict]:
    """The router's passages: the first `k` paragraph chunks of the full reranked list. Expansion hits (never shown
    to the decider) and whole-article parent documents (not paragraph chunks) are skipped and the next chunk is taken.
    Also returns how many of each were skipped before the k-th chunk was found."""
    from pipelines.retrieval_v2.retrievers import is_expansion

    picked: list[Any] = []
    skipped = {"expansion": 0, "parent": 0}
    for r in reranked:
        if len(picked) == k:
            break
        if is_expansion(r):
            skipped["expansion"] += 1
        elif not r.parent_id:
            skipped["parent"] += 1
        else:
            picked.append(r)
    return picked, skipped


class PromptMismatch(RuntimeError):
    """The writer prompt C would send is not the one B sent: B's answer cannot be reused."""


def reuse_answer(b_record: dict, prompt_hash: str) -> dict:
    """B's writer record for a row the router answers. No new writer call: a different prompt stops the run."""
    if b_record["prompt_hash"] != prompt_hash:
        raise PromptMismatch(f"{b_record['id']} turn {b_record['turn']}: writer prompt hash {prompt_hash} differs "
                             f"from System B's {b_record['prompt_hash']}")
    return b_record


def final_action(router_action: str, writer_record: dict | None) -> str:
    """C's action: the router's clarify / decline / invalid; on 'answer', what the writer did (D8 mapping)."""
    if router_action in ("fallback", "invalid"):
        return "invalid"
    if router_action != "answer":
        return router_action
    if writer_record is None:
        raise ValueError("router answered but there is no writer record")
    return writer_record["v1_action"]


def score_correctness(action: str, verdicts: list[str] | None, n_facts: int) -> dict:
    """D46: an answerable row without an answer (declined, invalid, or anything else than 'answer') counts as
    0 key facts present. An answered row is scored from the judge's verdicts (D9c derivation).
    `answered` marks the rows that enter the answered-only figure."""
    from pipelines.evaluation.judge_v2 import derive_correctness

    if n_facts < 1:
        raise ValueError("no key facts")
    if action != "answer":
        return {**derive_correctness(["missing_or_wrong"] * n_facts), "answered": False}
    if verdicts is None or len(verdicts) != n_facts:
        raise ValueError(f"answered row needs {n_facts} judge verdicts, got {verdicts}")
    return {**derive_correctness(verdicts), "answered": True}


def summarise_correctness(rows: list[dict]) -> dict:
    """rows: outputs of score_correctness. Headline = all rows (D46); answered = answered rows only, with its n."""
    def agg(sub: list[dict]) -> dict:
        facts = sum(r["total"] for r in sub)
        present = sum(r["present"] for r in sub)
        return {"n": len(sub), "mean_score": sum(r["score"] for r in sub) / len(sub) if sub else None,
                "facts_present": present, "facts_total": facts, "fact_share": present / facts if facts else None}

    return {"headline": agg(rows), "answered_only": agg([r for r in rows if r["answered"]])}
