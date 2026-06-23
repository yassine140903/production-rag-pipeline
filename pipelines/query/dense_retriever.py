from qdrant_client import QdrantClient
from core.embedder import Embedder
from models.retrieval import RetrievalResult


class DenseRetriever:
    def __init__(self, client: QdrantClient, embedder: Embedder,
                 collection: str = "gdpr_chunks", top_k: int = 20):
        self.client = client
        self.embedder = embedder
        self.collection = collection
        self.top_k = top_k

    def retrieve(self, query: str) -> list[RetrievalResult]:
        vector = self.embedder.embed(query)
        response = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            limit=self.top_k,
        )
        return [
            RetrievalResult(
                chunk_id=point.id,
                parent_id=point.payload.get("parent_id"),
                article_number=point.payload["article"],
                chapter=point.payload["chapter"],
                citation=point.payload["citation"],
                text=point.payload["text"],
                score=point.score,
            )
            for point in response.points
        ]