"""Weighted reciprocal rank fusion. score = w_bm25 / (k + rank_bm25) + 1 / (k + rank_dense), ranks 1-based.
With bm25_weight = 1 this is exactly v1's `rrf_fuse` (the test checks it)."""
from __future__ import annotations

from models.retrieval import RetrievalResult


def weighted_rrf(dense: list[RetrievalResult], bm25: list[RetrievalResult], k: int = 60,
                 bm25_weight: float = 1.0, top_n: int = 20) -> list[RetrievalResult]:
    scores: dict[str, float] = {}
    by_id: dict[str, RetrievalResult] = {}
    for rank, r in enumerate(dense, start=1):
        scores[r.chunk_id] = scores.get(r.chunk_id, 0.0) + 1 / (k + rank)
        by_id[r.chunk_id] = r
    for rank, r in enumerate(bm25, start=1):
        scores[r.chunk_id] = scores.get(r.chunk_id, 0.0) + bm25_weight / (k + rank)
        by_id.setdefault(r.chunk_id, r)
    ranked = sorted(scores, key=scores.get, reverse=True)[:top_n]
    return [by_id[cid].model_copy(update={"score": scores[cid]}) for cid in ranked]
