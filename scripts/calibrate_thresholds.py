import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from core.embedder import Embedder
from pipelines.query.pipeline import QueryPipeline
from pipelines.evaluation.generation_metrics import score_correctness


def main():
    pipeline = QueryPipeline(
        qdrant_client=QdrantClient(host="localhost", port=6333),
        es_client=Elasticsearch("http://localhost:9201"),
        embedder=Embedder(),
    )

    with open("data/gold_dataset.json") as f:
        gold_data = json.load(f)
        gold_samples = gold_data["samples"]

    print(f"{'Query':<50} {'Fusion':>8} {'Reranker':>10} {'Correct':>9}")
    print("-" * 80)

    for i, sample in enumerate(gold_samples):
        result = pipeline.run(sample["query"])

        correctness_result = score_correctness(
            reference=sample["reference_answer"],
            answer=result["answer"],
        )

        fusion = result.get("top_fusion_score", 0) or 0
        reranker = result.get("top_reranker_score", 0) or 0
        correctness = correctness_result["score"]

        query_short = sample["query"][:48]
        print(f"{query_short:<50} {fusion:>8.4f} {reranker:>10.4f} {correctness:>9.1f}")

        if i < len(gold_samples) - 1:
            time.sleep(31)

    print("-" * 80)


if __name__ == "__main__":
    main()