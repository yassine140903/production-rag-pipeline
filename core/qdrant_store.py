from qdrant_client import QdrantClient
import os
from qdrant_client.models import (
    VectorParams, Distance, PointStruct, Filter, FieldCondition, MatchValue
)

COLLECTION_NAME = "gdpr_chunks"
VECTOR_SIZE = 384  # all-MiniLM-L6-v2 output dimension


class QdrantStore:

    def __init__(self, host: str = None, port: int = None, collection_name: str = COLLECTION_NAME):
        self.collection_name = collection_name
        self.client = QdrantClient(
            host=host or os.getenv("QDRANT_HOST", "localhost"),
            port=port or int(os.getenv("QDRANT_PORT", "6333")),
        )

    def create_collection(self):
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=VECTOR_SIZE,
                    distance=Distance.COSINE,
                ),
            )

    def upsert_chunks(self, chunks, vectors):
        points = []
        for chunk, vector in zip(chunks, vectors):
            points.append(PointStruct(
                id=chunk.chunk_id,
                vector=vector,
                payload={
                    "text": chunk.text,
                    "article": chunk.article,
                    "paragraph": chunk.paragraph,
                    "chapter": chunk.chapter,
                    "citation": chunk.citation,
                    "source_document": chunk.source_document,
                    "source_version": chunk.source_version,
                    "parent_id": chunk.parent_id,
                },
            ))
        # Batch upsert in groups of 100
        batch_size = 100
        for i in range(0, len(points), batch_size):
            self.client.upsert(
                collection_name=self.collection_name,
                points=points[i:i + batch_size],
            )

    def get_by_id(self, chunk_id: str):
        results = self.client.retrieve(
            collection_name=self.collection_name,
            ids=[chunk_id],
        )
        return results[0] if results else None

    def count(self) -> int:
        info = self.client.get_collection(self.collection_name)
        return info.points_count