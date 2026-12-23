"""The frozen retrieval v2 as the loop's `search` object. Nothing about retrieval changes here."""
from __future__ import annotations

from typing import Any

from models.retrieval import RetrievalResult
from pipelines.retrieval_v2.retrievers import EXPANSION


class V2Search:
    def __init__(self, v2: Any):
        self.v2 = v2

    def ranked(self, query: str) -> list:
        """The whole fused pool in reranked order, so that already-shown hits can be replaced by the next ones."""
        out = self.v2.retrieve(query)
        return self.v2._rerank(query, out.fused, len(out.fused))

    def paragraphs(self, query: str, article: int) -> list:
        """Every paragraph chunk of one article in the v2 index, best first for this query (frozen reranker)."""
        hits = self.v2.es_client.search(index=self.v2.index, size=500, query={"bool": {
            "filter": [{"term": {"article": article}}, {"exists": {"field": "parent_id"}}],
            "must_not": {"term": {"doc_type": EXPANSION}}}})["hits"]["hits"]
        chunks = [RetrievalResult(chunk_id=h["_id"], parent_id=h["_source"]["parent_id"], article_number=article,
                                  chapter=h["_source"]["chapter"], citation=h["_source"]["citation"],
                                  text=h["_source"]["text"], score=0.0)
                  for h in sorted(hits, key=lambda h: h["_id"])]  # fixed order, so ties are reproducible
        return self.v2._rerank(query, chunks, len(chunks))

    def system_b(self, query: str) -> list:
        """System B's ranked parents for this input (D51 writer context)."""
        return self.v2.retrieve(query).parents

    def context(self, parents: list) -> str:
        from pipelines.retrieval_v2.context import assemble
        return assemble(self.v2.es_client, self.v2.index, parents)
