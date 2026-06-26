"""Adapter that bridges the query pipeline to the eval harness contract."""

from pipelines.query.pipeline import QueryPipeline
from pipelines.evaluation.eval_harness import PipelineOutput


def make_pipeline_fn(pipeline: QueryPipeline):
    """Create a harness-compatible function from a QueryPipeline instance.

    Args:
        pipeline: An initialized QueryPipeline.

    Returns:
        A callable that takes a query string and returns PipelineOutput.
    """
    def pipeline_fn(query: str) -> PipelineOutput:
        result = pipeline.run(query)

        retrieved_ids = [s["citation"] for s in result["sources"]]

        return PipelineOutput(
            retrieved_ids=retrieved_ids,
            generated_answer=result["answer"],
            context=result["context"],
        )

    return pipeline_fn