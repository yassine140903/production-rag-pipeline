"""v2 dense and BM25 retrievers over the `*_v2` indexes. Like v1's, plus: expansion documents (doc_type
"expansion", step 6) are excluded unless `include_expansions` is set. An expansion hit is a hit on its article:
`article_number` and `parent_id` are the article's. Expansion text is retrieval-only; the writer never gets it."""
from __future__ import annotations

from models.retrieval import RetrievalResult

EXPANSION = "expansion"
EXPANSION_CITATION_MARK = ", Expansion"


def is_expansion(r: RetrievalResult) -> bool:
    return EXPANSION_CITATION_MARK in r.citation


class DenseRetrieverV2:
    def __init__(self, client, embedder, collection: str, top_k: int = 20, include_expansions: bool = False):
        self.client, self.embedder, self.collection = client, embedder, collection
        self.top_k, self.include_expansions = top_k, include_expansions

    def retrieve(self, query: str) -> list[RetrievalResult]:
        from qdrant_client.models import FieldCondition, Filter, MatchValue
        flt = None if self.include_expansions else Filter(
            must_not=[FieldCondition(key="doc_type", match=MatchValue(value=EXPANSION))])
        response = self.client.query_points(collection_name=self.collection, query=self.embedder.embed_query(query),
                                            limit=self.top_k, query_filter=flt)
        return [RetrievalResult(chunk_id=str(p.id), parent_id=p.payload.get("parent_id"), article_number=p.payload["article"],
                                chapter=p.payload["chapter"], citation=p.payload["citation"], text=p.payload["text"],
                                score=p.score) for p in response.points]


class BM25RetrieverV2:
    def __init__(self, client, index: str, top_k: int = 20, include_expansions: bool = False):
        self.client, self.index, self.top_k = client, index, top_k
        self.include_expansions = include_expansions

    def retrieve(self, query: str, article_filter: int | None = None) -> list[RetrievalResult]:
        bool_query: dict = {"must": {"match": {"text": query}}}
        if article_filter is not None:
            bool_query["filter"] = {"term": {"article": article_filter}}
        if not self.include_expansions:
            bool_query["must_not"] = {"term": {"doc_type": EXPANSION}}
        resp = self.client.search(index=self.index, query={"bool": bool_query}, size=self.top_k)
        return [RetrievalResult(chunk_id=h["_id"], parent_id=h["_source"].get("parent_id"), article_number=h["_source"]["article"],
                                chapter=h["_source"]["chapter"], citation=h["_source"]["citation"], text=h["_source"]["text"],
                                score=h["_score"]) for h in resp["hits"]["hits"]]
