"""Tests for the pipeline adapter."""

from unittest.mock import MagicMock
from pipelines.evaluation.pipeline_adapter import make_pipeline_fn
from pipelines.evaluation.eval_harness import PipelineOutput


class TestPipelineAdapter:
    def _mock_pipeline(self, answer="Test answer.", context="Some context.",
                       sources=None):
        if sources is None:
            sources = [
                {"citation": "GDPR Article 17", "article": 17},
                {"citation": "GDPR Article 5", "article": 5},
            ]
        pipeline = MagicMock()
        pipeline.run.return_value = {
            "answer": answer,
            "context": context,
            "sources": sources,
        }
        return pipeline

    def test_returns_pipeline_output(self):
        pipeline = self._mock_pipeline()
        fn = make_pipeline_fn(pipeline)
        result = fn("What is Article 17?")
        assert isinstance(result, PipelineOutput)

    def test_maps_citations_to_retrieved_ids(self):
        pipeline = self._mock_pipeline()
        fn = make_pipeline_fn(pipeline)
        result = fn("test query")
        assert result.retrieved_ids == ["GDPR Article 17", "GDPR Article 5"]

    def test_maps_answer(self):
        pipeline = self._mock_pipeline(answer="The right to erasure.")
        fn = make_pipeline_fn(pipeline)
        result = fn("test")
        assert result.generated_answer == "The right to erasure."

    def test_maps_context(self):
        pipeline = self._mock_pipeline(context="Article 17 text here.")
        fn = make_pipeline_fn(pipeline)
        result = fn("test")
        assert result.context == "Article 17 text here."

    def test_passes_query_to_pipeline(self):
        pipeline = self._mock_pipeline()
        fn = make_pipeline_fn(pipeline)
        fn("What are DPO duties?")
        pipeline.run.assert_called_once_with("What are DPO duties?")

    def test_empty_sources(self):
        pipeline = self._mock_pipeline(sources=[])
        fn = make_pipeline_fn(pipeline)
        result = fn("test")
        assert result.retrieved_ids == []