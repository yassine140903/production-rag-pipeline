from elasticsearch import Elasticsearch
import os

INDEX_NAME = "gdpr_chunks"


class ESStore:
    def __init__(self, url: str = None):
        self.client = Elasticsearch(
            url or os.getenv("ES_URL", "http://localhost:9200")
        )

    def create_index(self):
        if not self.client.indices.exists(index=INDEX_NAME):
            self.client.indices.create(
                index=INDEX_NAME,
                body={
                    "mappings": {
                        "properties": {
                            "chunk_id": {"type": "keyword"},
                            "text": {"type": "text", "analyzer": "english"},
                            "article": {"type": "integer"},
                            "paragraph": {"type": "integer"},
                            "chapter": {"type": "keyword"},
                            "citation": {"type": "keyword"},
                            "source_document": {"type": "keyword"},
                            "source_version": {"type": "keyword"},
                            "parent_id": {"type": "keyword"},
                        }
                    }
                },
            )

    def index_chunks(self, chunks):
        for chunk in chunks:
            self.client.index(
                index=INDEX_NAME,
                id=chunk.chunk_id,
                document={
                    "chunk_id": chunk.chunk_id,
                    "text": chunk.text,
                    "article": chunk.article,
                    "paragraph": chunk.paragraph,
                    "chapter": chunk.chapter,
                    "citation": chunk.citation,
                    "source_document": chunk.source_document,
                    "source_version": chunk.source_version,
                    "parent_id": chunk.parent_id,
                },
            )
        # Force refresh so documents are immediately searchable
        self.client.indices.refresh(index=INDEX_NAME)

    def search_bm25(self, query: str, top_k: int = 10):
        result = self.client.search(
            index=INDEX_NAME,
            body={
                "query": {"match": {"text": query}},
                "size": top_k,
            },
        )
        return result["hits"]["hits"]

    def count(self) -> int:
        return self.client.count(index=INDEX_NAME)["count"]