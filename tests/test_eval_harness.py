"""Tests for the evaluation harness."""

import pytest
from models.eval_sample import EvalSample, EvalDataset
from pipelines.evaluation.eval_harness import (
    PipelineOutput,
    EvalHarness,
)
from unittest.mock import MagicMock


def _make_dataset(samples_data):
    """Helper to build an EvalDataset from simple tuples."""
    samples = [
        EvalSample(
            query=q,
            relevant_sources=rel,
            reference_answer=ref,
            tier=tier,
        )
        for q, rel, ref, tier in samples_data
    ]
    return EvalDataset(version="1.0.0", samples=samples)


class TestEvalHarness:

    def test_perfect_retrieval(self):
        """Pipeline returns exactly the relevant docs → all metrics 1.0."""
        dataset = _make_dataset([
            ("What is Article 17?", ["Article 17"], "The right to erasure.", "gold"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(
                retrieved_ids=["Article 17"],
                generated_answer="Article 17 covers the right to erasure.",
            )

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset)

        assert result.num_samples == 1
        assert result.aggregate_retrieval["recall_at_k"] == 1.0
        assert result.aggregate_retrieval["mrr"] == 1.0
        assert result.aggregate_retrieval["ndcg_at_k"] == 1.0

    def test_partial_retrieval(self):
        """Pipeline finds 1 of 2 relevant docs."""
        dataset = _make_dataset([
            ("DPO duties?", ["Article 37", "Article 38"], "The DPO must...", "silver"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(
                retrieved_ids=["Article 37", "Article 5"],
                generated_answer="Some answer.",
            )

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset)

        assert result.aggregate_retrieval["recall_at_k"] == pytest.approx(0.5)
        assert result.aggregate_retrieval["mrr"] == 1.0  # first doc is relevant

    def test_zero_retrieval(self):
        """Pipeline returns no relevant docs."""
        dataset = _make_dataset([
            ("What is consent?", ["Article 7"], "Consent means...", "gold"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(retrieved_ids=["Article 99"], generated_answer="Dunno.")

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset)

        assert result.aggregate_retrieval["recall_at_k"] == 0.0
        assert result.aggregate_retrieval["mrr"] == 0.0

    def test_aggregation_averages_across_queries(self):
        """Two queries: one perfect, one zero → averages to 0.5."""
        dataset = _make_dataset([
            ("Q1", ["Article 1"], "A1", "gold"),
            ("Q2", ["Article 2"], "A2", "gold"),
        ])

        def mock_pipeline(query):
            if query == "Q1":
                return PipelineOutput(retrieved_ids=["Article 1"], generated_answer="A1")
            return PipelineOutput(retrieved_ids=["Article 99"], generated_answer="A2")

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset)

        assert result.aggregate_retrieval["recall_at_k"] == pytest.approx(0.5)

    def test_tier_filter_gold_only(self):
        """When tier='gold', silver samples are skipped."""
        dataset = _make_dataset([
            ("Gold Q", ["Article 1"], "Gold A", "gold"),
            ("Silver Q", ["Article 2"], "Silver A", "silver"),
        ])

        calls = []
        def mock_pipeline(query):
            calls.append(query)
            return PipelineOutput(retrieved_ids=["Article 1"], generated_answer="A")

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset, tier="gold")

        assert result.num_samples == 1
        assert calls == ["Gold Q"]

    def test_tier_filter_silver_only(self):
        dataset = _make_dataset([
            ("Gold Q", ["Article 1"], "Gold A", "gold"),
            ("Silver Q", ["Article 2"], "Silver A", "silver"),
        ])

        calls = []
        def mock_pipeline(query):
            calls.append(query)
            return PipelineOutput(retrieved_ids=["Article 2"], generated_answer="A")

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset, tier="silver")

        assert result.num_samples == 1
        assert calls == ["Silver Q"]

    def test_per_query_captures_details(self):
        """Each QueryResult stores the query, retrieved IDs, and expected sources."""
        dataset = _make_dataset([
            ("What is Article 5?", ["Article 5"], "Principles.", "gold"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(
                retrieved_ids=["Article 5", "Article 6"],
                generated_answer="Processing principles.",
            )

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5)
        result = harness.run(dataset)

        qr = result.per_query[0]
        assert qr.query == "What is Article 5?"
        assert qr.retrieved_ids == ["Article 5", "Article 6"]
        assert qr.expected_sources == ["Article 5"]
        assert qr.generated_answer == "Processing principles."
        assert qr.reference_answer == "Principles."

    def test_run_metadata(self):
        """Result includes version, k, and duration."""
        dataset = _make_dataset([
            ("Q", ["Article 1"], "A", "gold"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(retrieved_ids=["Article 1"], generated_answer="A")

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=10)
        result = harness.run(dataset)

        assert result.version == "1.0.0"
        assert result.k == 10
        assert result.duration_seconds >= 0

  




    def test_no_judge_skips_generation_metrics(self):
        """When no judge_client is provided, generation_metrics stays None."""
        dataset = _make_dataset([
            ("Q", ["Article 1"], "A", "gold"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(
                retrieved_ids=["Article 1"],
                generated_answer="A",
                context="Some context.",
            )

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5, judge_client=None)
        result = harness.run(dataset)

        assert result.per_query[0].generation_metrics is None
        assert result.aggregate_generation is None

    def test_with_judge_computes_generation_metrics(self):
        """When judge_client is provided, generation metrics are computed."""
        dataset = _make_dataset([
            ("Q", ["Article 1"], "Reference answer.", "gold"),
        ])

        def mock_pipeline(query):
            return PipelineOutput(
                retrieved_ids=["Article 1"],
                generated_answer="Generated answer.",
                context="Article 1 text here.",
            )

        # Mock the judge client
        mock_client = MagicMock()
        mock_choice = MagicMock()
        mock_choice.message.content = '{"score": 4, "reason": "Good."}'
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]
        mock_client.chat.completions.create.return_value = mock_response

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5, judge_client=mock_client)
        result = harness.run(dataset)

        gen = result.per_query[0].generation_metrics
        assert gen is not None
        assert gen["faithfulness"]["score"] == 4
        assert gen["correctness"]["score"] == 4
        assert result.aggregate_generation["faithfulness"] == 4.0
        assert result.aggregate_generation["correctness"] == 4.0

    def test_aggregate_generation_averages(self):
        """Generation scores averaged across queries."""
        dataset = _make_dataset([
            ("Q1", ["Article 1"], "A1", "gold"),
            ("Q2", ["Article 2"], "A2", "gold"),
        ])

        scores = iter([
            '{"score": 5, "reason": "Perfect."}',
            '{"score": 5, "reason": "Perfect."}',
            '{"score": 3, "reason": "Okay."}',
            '{"score": 3, "reason": "Okay."}',
        ])

        def mock_pipeline(query):
            return PipelineOutput(
                retrieved_ids=["Article 1"], generated_answer="A", context="C"
            )

        mock_client = MagicMock()
        def side_effect(**kwargs):
            mock_choice = MagicMock()
            mock_choice.message.content = next(scores)
            mock_resp = MagicMock()
            mock_resp.choices = [mock_choice]
            return mock_resp

        mock_client.chat.completions.create.side_effect = side_effect

        harness = EvalHarness(pipeline_fn=mock_pipeline, k=5, judge_client=mock_client)
        result = harness.run(dataset)

        assert result.aggregate_generation["faithfulness"] == 4.0  # (5+3)/2
        assert result.aggregate_generation["correctness"] == 4.0   # (5+3)/2