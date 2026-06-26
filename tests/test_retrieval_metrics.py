"""Tests for retrieval quality metrics."""

import math
import pytest
from pipelines.evaluation.retrieval_metrics import (
    recall_at_k,
    reciprocal_rank,
    ndcg_at_k,
    compute_retrieval_metrics,
)


# --- Recall@k ---

class TestRecallAtK:
    def test_perfect_recall(self):
        retrieved = ["A", "B", "C"]
        relevant = {"A", "B", "C"}
        assert recall_at_k(retrieved, relevant, k=3) == 1.0

    def test_partial_recall(self):
        retrieved = ["D", "A", "E", "B", "F"]
        relevant = {"A", "B", "C"}
        assert recall_at_k(retrieved, relevant, k=5) == pytest.approx(2 / 3)

    def test_zero_recall(self):
        retrieved = ["X", "Y", "Z"]
        relevant = {"A", "B"}
        assert recall_at_k(retrieved, relevant, k=3) == 0.0

    def test_k_limits_results(self):
        retrieved = ["X", "A", "B", "C"]
        relevant = {"A", "B", "C"}
        assert recall_at_k(retrieved, relevant, k=2) == pytest.approx(1 / 3)

    def test_empty_relevant_returns_one(self):
        retrieved = ["A", "B"]
        assert recall_at_k(retrieved, set(), k=2) == 1.0

    def test_empty_retrieved(self):
        assert recall_at_k([], {"A", "B"}, k=5) == 0.0


# --- MRR ---

class TestReciprocalRank:
    def test_first_position(self):
        retrieved = ["A", "B", "C"]
        relevant = {"A"}
        assert reciprocal_rank(retrieved, relevant) == 1.0

    def test_second_position(self):
        retrieved = ["X", "A", "B"]
        relevant = {"A", "B"}
        assert reciprocal_rank(retrieved, relevant) == 0.5

    def test_no_relevant_found(self):
        retrieved = ["X", "Y", "Z"]
        relevant = {"A"}
        assert reciprocal_rank(retrieved, relevant) == 0.0

    def test_empty_retrieved(self):
        assert reciprocal_rank([], {"A"}) == 0.0


# --- nDCG@k ---

class TestNdcgAtK:
    def test_perfect_ranking(self):
        retrieved = ["A", "B", "C"]
        relevant = {"A", "B", "C"}
        assert ndcg_at_k(retrieved, relevant, k=3) == pytest.approx(1.0)

    def test_reversed_ranking(self):
        """Relevant docs at the bottom should score lower than perfect."""
        retrieved = ["X", "Y", "A"]
        relevant = {"A"}
        # DCG = 1/log2(4), IDCG = 1/log2(2)
        expected = (1 / math.log2(4)) / (1 / math.log2(2))
        assert ndcg_at_k(retrieved, relevant, k=3) == pytest.approx(expected)

    def test_zero_ndcg(self):
        retrieved = ["X", "Y", "Z"]
        relevant = {"A", "B"}
        assert ndcg_at_k(retrieved, relevant, k=3) == 0.0

    def test_empty_relevant_returns_one(self):
        assert ndcg_at_k(["A", "B"], set(), k=2) == 1.0

    def test_k_smaller_than_relevant(self):
        """When k < |relevant|, ideal DCG is based on k, not |relevant|."""
        retrieved = ["A", "B"]
        relevant = {"A", "B", "C", "D"}
        # Both retrieved are relevant → DCG == IDCG for k=2
        assert ndcg_at_k(retrieved, relevant, k=2) == pytest.approx(1.0)


# --- Aggregate ---

class TestComputeRetrievalMetrics:
    def test_returns_all_keys(self):
        result = compute_retrieval_metrics(["A"], {"A"}, k=1)
        assert set(result.keys()) == {"recall_at_k", "mrr", "ndcg_at_k"}

    def test_perfect_retrieval(self):
        result = compute_retrieval_metrics(["A", "B"], {"A", "B"}, k=2)
        assert result["recall_at_k"] == 1.0
        assert result["mrr"] == 1.0
        assert result["ndcg_at_k"] == pytest.approx(1.0)