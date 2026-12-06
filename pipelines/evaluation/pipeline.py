"""Run end-to-end evaluation against live infrastructure."""

import json
import os
from dataclasses import asdict
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from openai import OpenAI

from core.embedder import Embedder
from pipelines.query.pipeline import QueryPipeline
from pipelines.evaluation.pipeline_adapter import make_pipeline_fn
from pipelines.evaluation.eval_harness import EvalHarness
from pipelines.evaluation.dataset_loader import load_eval_dataset

load_dotenv()


def main():
    # 1. Load dataset
    dataset = load_eval_dataset("data/gold_dataset.json")
    print(f"Loaded {len(dataset.gold_samples())} gold samples")

    # 2. Initialize infrastructure clients
    qdrant = QdrantClient(host="localhost", port=6333)
    es = Elasticsearch("http://localhost:9201")
    embedder = Embedder()

    # 3. Build query pipeline + adapter
    pipeline = QueryPipeline(qdrant_client=qdrant, es_client=es, embedder=embedder)
    pipeline_fn = make_pipeline_fn(pipeline)

    # 4. Judge client (Mistral)
    judge_client = OpenAI(
        base_url="https://api.mistral.ai/v1",
        api_key=os.environ["MISTRAL_API_KEY"],
    )

    # 5. Run evaluation
    harness = EvalHarness(pipeline_fn=pipeline_fn, k=5, judge_client=judge_client)
    result = harness.run(dataset, tier="gold")

    # 6. Print results
    print(f"\n{'='*50}")
    print(f"Eval complete — {result.num_samples} samples in {result.duration_seconds}s")
    print(f"\nRetrieval (k={result.k}):")
    for k, v in result.aggregate_retrieval.items():
        print(f"  {k}: {v}")

    if result.aggregate_generation:
        print(f"\nGeneration:")
        for k, v in result.aggregate_generation.items():
            print(f"  {k}: {v}")

    # 7. Save full results
    with open("data/eval_results.json", "w") as f:
        json.dump(asdict(result), f, indent=2)
    print(f"\nFull results saved to data/eval_results.json")


if __name__ == "__main__":
    main()