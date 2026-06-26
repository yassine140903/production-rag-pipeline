"""Evaluation harness — runs queries through the pipeline and scores results."""

import time
from typing import Callable, List, Optional
from dataclasses import dataclass, field
from openai import OpenAI
from models.eval_sample import EvalDataset, EvalSample
from pipelines.evaluation.retrieval_metrics import compute_retrieval_metrics
from pipelines.evaluation.generation_metrics import compute_generation_metrics


@dataclass
class PipelineOutput:
    """What the query pipeline returns for a single query."""
    retrieved_ids: List[str]
    generated_answer: str
    context: str = ""  # retrieved text concatenated, needed for faithfulness


@dataclass
class QueryResult:
    """Per-query evaluation result."""
    query: str
    tier: str
    retrieval_metrics: dict
    generation_metrics: Optional[dict] = None
    retrieved_ids: List[str] = field(default_factory=list)
    expected_sources: List[str] = field(default_factory=list)
    generated_answer: str = ""
    reference_answer: str = ""


@dataclass
class EvalRunResult:
    """Full evaluation run output."""
    version: str
    k: int
    num_samples: int
    duration_seconds: float
    aggregate_retrieval: dict
    per_query: List[QueryResult]
    aggregate_generation: Optional[dict] = None


class EvalHarness:
    """Orchestrates evaluation: dataset → pipeline → metrics → report.

    Args:
        pipeline_fn: Callable that takes a query string and returns PipelineOutput.
        k: Cutoff for retrieval metrics.
        judge_client: Optional OpenAI client for LLM-as-judge. If None, generation
                      metrics are skipped.
    """

    def __init__(
        self,
        pipeline_fn: Callable[[str], PipelineOutput],
        k: int = 5,
        judge_client: OpenAI = None,
    ):
        self.pipeline_fn = pipeline_fn
        self.k = k
        self.judge_client = judge_client

    def run(self, dataset: EvalDataset, tier: Optional[str] = None) -> EvalRunResult:
        if tier == "gold":
            samples = dataset.gold_samples()
        elif tier == "silver":
            samples = dataset.silver_samples()
        else:
            samples = dataset.samples

        start = time.time()
        per_query = [self._evaluate_sample(sample) for sample in samples]
        duration = time.time() - start

        aggregate_retrieval = self._aggregate_retrieval(per_query)
        aggregate_generation = self._aggregate_generation(per_query)

        return EvalRunResult(
            version=dataset.version,
            k=self.k,
            num_samples=len(per_query),
            duration_seconds=round(duration, 3),
            aggregate_retrieval=aggregate_retrieval,
            per_query=per_query,
            aggregate_generation=aggregate_generation,
        )

    def _evaluate_sample(self, sample: EvalSample) -> QueryResult:
        output = self.pipeline_fn(sample.query)

        relevant = set(sample.relevant_sources)
        retrieval = compute_retrieval_metrics(output.retrieved_ids, relevant, self.k)

        generation = None
        if self.judge_client is not None:
            generation = compute_generation_metrics(
                context=output.context,
                answer=output.generated_answer,
                reference=sample.reference_answer,
                client=self.judge_client,
            )

        return QueryResult(
            query=sample.query,
            tier=sample.tier,
            retrieval_metrics=retrieval,
            generation_metrics=generation,
            retrieved_ids=output.retrieved_ids,
            expected_sources=sample.relevant_sources,
            generated_answer=output.generated_answer,
            reference_answer=sample.reference_answer,
        )

    def _aggregate_retrieval(self, results: List[QueryResult]) -> dict:
        if not results:
            return {"recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0}

        keys = ["recall_at_k", "mrr", "ndcg_at_k"]
        return {
            key: round(
                sum(r.retrieval_metrics[key] for r in results) / len(results), 4
            )
            for key in keys
        }

    def _aggregate_generation(self, results: List[QueryResult]) -> Optional[dict]:
        scored = [r for r in results if r.generation_metrics is not None]
        if not scored:
            return None

        return {
            "faithfulness": round(
                sum(r.generation_metrics["faithfulness"]["score"] for r in scored)
                / len(scored),
                2,
            ),
            "correctness": round(
                sum(r.generation_metrics["correctness"]["score"] for r in scored)
                / len(scored),
                2,
            ),
        }