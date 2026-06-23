from elasticsearch import Elasticsearch
from models.retrieval import RetrievalResult


class BM25Retriever:
    def __init__(self, client: Elasticsearch,
                 index: str = "gdpr_chunks", top_k: int = 20):
        self.client = client
        self.index = index
        self.top_k = top_k

    def retrieve(self, query: str) -> list[RetrievalResult]:
        resp = self.client.search(
            index=self.index,
            query={"multi_match": {"query": query, "fields": ["text", "citation"]}},
            size=self.top_k,
        )
        return [
            RetrievalResult(
                chunk_id=hit["_id"],
                parent_id=hit["_source"].get("parent_id"),
                article_number=hit["_source"]["article"],
                chapter=hit["_source"]["chapter"],
                citation=hit["_source"]["citation"],
                text=hit["_source"]["text"],
                score=hit["_score"],
            )
            for hit in resp["hits"]["hits"]
        ]