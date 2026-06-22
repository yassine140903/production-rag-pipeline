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
        hits = self.client.search(
            collection_name=self.collection,
            query_vector=vector,
            limit=self.top_k,
        )
        return [
            RetrievalResult(
                chunk_id=hit.id,
                parent_id=hit.payload.get("parent_id"),
                article_number=hit.payload["article"],
                chapter=hit.payload["chapter"],
                citation=hit.payload["citation"],
                text=hit.payload["text"],
                score=hit.score,
            )
            for hit in hits
        ]