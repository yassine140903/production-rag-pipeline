"""Offline eval runner — updates Prometheus Gauges for Pillar 3 drift tracking."""

from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from core.embedder import Embedder
from pipelines.evaluation.eval_harness import EvalHarness, PipelineOutput
from pipelines.evaluation.pipeline_adapter import make_pipeline_fn
from pipelines.evaluation.generation_metrics import hosted_judge
from pipelines.evaluation.dataset_loader import load_eval_dataset
from api.metrics import (
    EVAL_RECALL,
    EVAL_MRR,
    EVAL_NDCG,
    EVAL_FAITHFULNESS,
    EVAL_CORRECTNESS,
)


GOLD_DATASET_PATH = "data/gold_dataset.json"


def run_eval_and_update_metrics(pipeline):
    """Run eval on gold set and push results to Prometheus Gauges."""

    pipeline_fn = make_pipeline_fn(pipeline)

    dataset = load_eval_dataset(GOLD_DATASET_PATH)
    harness = EvalHarness(pipeline_fn=pipeline_fn, k=5, judge_client=hosted_judge)
    result = harness.run(dataset, tier="gold")

    # Update Pillar 3 Gauges
    EVAL_RECALL.set(result.aggregate_retrieval["recall_at_k"])
    EVAL_MRR.set(result.aggregate_retrieval["mrr"])
    EVAL_NDCG.set(result.aggregate_retrieval["ndcg_at_k"])

    if result.aggregate_generation:
        EVAL_FAITHFULNESS.set(result.aggregate_generation.get("faithfulness", 0))
        EVAL_CORRECTNESS.set(result.aggregate_generation.get("correctness", 0))

    return result