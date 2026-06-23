from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from core.embedder import Embedder
from pipelines.query.pipeline import QueryPipeline


def main():
    pipeline = QueryPipeline(
        qdrant_client=QdrantClient(host="localhost", port=6333),
        es_client=Elasticsearch("http://localhost:9201"),
        embedder=Embedder(),
    )

    questions = [
        "What is the right to erasure?",
        "What are the conditions for consent under GDPR?",
        "What is Article 17?",
    ]

    for q in questions:
        print(f"\n{'='*60}")
        print(f"Q: {q}")
        print(f"{'='*60}")
        result = pipeline.run(q)
        print(f"\nAnswer:\n{result['answer']}")
        print(f"\nSources: {result['sources']}")


if __name__ == "__main__":
    main()