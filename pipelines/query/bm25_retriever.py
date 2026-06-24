from elasticsearch import Elasticsearch
from models.retrieval import RetrievalResult


class BM25Retriever:
    def __init__(self, client: Elasticsearch,
                 index: str = "gdpr_chunks", top_k: int = 20):
        self.client = client
        self.index = index
        self.top_k = top_k

    def retrieve(self, query: str, article_filter: int = None) -> list[RetrievalResult]:
        es_query = {"match": {"text": query}}

        if article_filter is not None:
            es_query = {
                "bool": {
                    "must": {"match": {"text": query}},
                    "filter": {"term": {"article": article_filter}},
                }
            }

        resp = self.client.search(
            index=self.index,
            query=es_query,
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