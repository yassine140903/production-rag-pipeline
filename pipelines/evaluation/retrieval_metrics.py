"""Retrieval quality metrics for the evaluation pipeline."""

import math
from typing import List, Set


def recall_at_k(retrieved: List[str], relevant: Set[str], k: int) -> float:
    """Fraction of relevant documents found in the top-k retrieved results.

    Args:
        retrieved: Ranked list of document IDs returned by the retriever.
        relevant: Set of ground-truth relevant document IDs.
        k: Cutoff rank.

    Returns:
        Recall score in [0.0, 1.0].
    """
    if not relevant:
        return 1.0  # nothing to find → perfect recall
    retrieved_at_k = set(retrieved[:k])
    return len(retrieved_at_k & relevant) / len(relevant)


def reciprocal_rank(retrieved: List[str], relevant: Set[str]) -> float:
    """Reciprocal of the rank of the first relevant document.

    Args:
        retrieved: Ranked list of document IDs.
        relevant: Set of ground-truth relevant document IDs.

    Returns:
        1/rank of first hit, or 0.0 if no relevant doc is found.
    """
    for i, doc_id in enumerate(retrieved):
        if doc_id in relevant:
            return 1.0 / (i + 1)
    return 0.0


def ndcg_at_k(retrieved: List[str], relevant: Set[str], k: int) -> float:
    """Normalized Discounted Cumulative Gain at k.

    Uses binary relevance: 1 if doc is in relevant set, 0 otherwise.

    Args:
        retrieved: Ranked list of document IDs.
        relevant: Set of ground-truth relevant document IDs.
        k: Cutoff rank.

    Returns:
        nDCG score in [0.0, 1.0].
    """
    if not relevant:
        return 1.0

    # DCG of the actual retrieval
    dcg = sum(
        1.0 / math.log2(i + 2)  # i+2 because i is 0-indexed, log2(1) = 0
        for i, doc_id in enumerate(retrieved[:k])
        if doc_id in relevant
    )

    # Ideal DCG: all relevant docs ranked first
    ideal_k = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_k))

    if idcg == 0:
        return 0.0

    return dcg / idcg


def compute_retrieval_metrics(
    retrieved: List[str], relevant: Set[str], k: int
) -> dict:
    """Compute all retrieval metrics for a single query.

    Returns:
        Dict with keys: recall_at_k, mrr, ndcg_at_k.
    """
    return {
        "recall_at_k": recall_at_k(retrieved, relevant, k),
        "mrr": reciprocal_rank(retrieved, relevant),
        "ndcg_at_k": ndcg_at_k(retrieved, relevant, k),
    }