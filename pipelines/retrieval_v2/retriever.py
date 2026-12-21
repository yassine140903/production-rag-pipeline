"""Retrieval v2 (M4b): v1's stages (dense + BM25 -> RRF -> cross-encoder) with tuning knobs, plus D40 context
assembly. Reads the `*_v2` index only; v1 code and the v1 index are not touched. Same embedding model and reranker.

Knobs (RetrievalConfig):
  rerank_pool  candidates kept after fusion and sent to the reranker; each retriever is asked for this many hits
               (v1: 20 + 20 -> fused top 20)
  rerank       False = skip the cross-encoder; the RRF order is used
  bm25_weight  weight of BM25 in the fusion (dense = 1; v1 = 1)
  rrf_k        k in 1/(k + rank) (v1 = 60)
  synonyms     expand the BM25 query with the synonym pairs
  expansions   include the document-expansion hits (step 6); they count as hits on their article, retrieval only
The ranked chunk list that follows (`final_n`, v1 = 10) feeds both Recall@5 and the D40 context assembly.
"""
from __future__ import annotations

from dataclasses import dataclass

from models.retrieval import RetrievalResult
from pipelines.query.query_preprocessor import preprocess_query
from pipelines.retrieval_v2.context import assemble, rank_parents
from pipelines.retrieval_v2.fusion import weighted_rrf
from pipelines.retrieval_v2.synonyms import Pairs, expand_query

INDEX_V2 = "gdpr_chunks_v2"
TOP5 = 5


@dataclass(frozen=True)
class RetrievalConfig:
    rerank_pool: int = 20
    rerank: bool = True
    bm25_weight: float = 1.0
    rrf_k: int = 60
    synonyms: bool = False
    expansions: bool = False
    final_n: int = 10
    max_parents: int = 5

    def label(self) -> str:
        return (f"pool={self.rerank_pool} rerank={'on' if self.rerank else 'off'} "
                f"bm25_w={self.bm25_weight:g} k={self.rrf_k} syn={'on' if self.synonyms else 'off'} "
                f"exp={'on' if self.expansions else 'off'}")


@dataclass
class RetrievalOutput:
    query: str
    fused: list[RetrievalResult]
    ranked: list[RetrievalResult]                 # final_n chunks, reranked (or RRF order)
    parents: list[tuple[str, float, RetrievalResult]]  # D40 order, capped

    def top5_articles(self) -> list[int]:
        """First 5 distinct article numbers of the ranked chunks (v1's Recall@5 definition)."""
        seen: list[int] = []
        for r in self.ranked:
            if r.article_number not in seen:
                seen.append(r.article_number)
        return seen[:TOP5]

    def context_articles(self) -> list[int]:
        return [r.article_number for _, _, r in self.parents]


class RetrievalV2:
    def __init__(self, dense, bm25, reranker, config: RetrievalConfig = RetrievalConfig(),
                 synonym_pairs: Pairs | None = None, es_client=None, index: str = INDEX_V2):
        """dense/bm25: v1 DenseRetriever / BM25Retriever pointed at the v2 index (their top_k is set per call).
        reranker: v1 CrossEncoderReranker (its model scores query/chunk pairs)."""
        self.dense, self.bm25, self.reranker = dense, bm25, reranker
        self.config, self.synonym_pairs = config, synonym_pairs or []
        self.es_client, self.index = es_client, index
        self._dense_cache: dict = {}
        self._bm25_cache: dict = {}
        self._score_cache: dict = {}

    def with_config(self, config: RetrievalConfig) -> "RetrievalV2":
        """Same retrievers and caches, other knobs (retrieval and reranker scores do not depend on the knobs)."""
        other = RetrievalV2(self.dense, self.bm25, self.reranker, config, self.synonym_pairs, self.es_client, self.index)
        other._dense_cache, other._bm25_cache, other._score_cache = self._dense_cache, self._bm25_cache, self._score_cache
        return other

    # -- stages ---------------------------------------------------------------------------------
    def _dense(self, query: str, depth: int) -> list[RetrievalResult]:
        key = (query, depth, self.config.expansions)
        if key not in self._dense_cache:
            self.dense.top_k = depth
            self.dense.include_expansions = self.config.expansions
            self._dense_cache[key] = self.dense.retrieve(query)
        return self._dense_cache[key]

    def _bm25(self, query: str, depth: int, article_filter) -> list[RetrievalResult]:
        key = (query, depth, article_filter, self.config.expansions)
        if key not in self._bm25_cache:
            self.bm25.top_k = depth
            self.bm25.include_expansions = self.config.expansions
            self._bm25_cache[key] = self.bm25.retrieve(query, article_filter=article_filter)
        return self._bm25_cache[key]

    def _rerank(self, query: str, candidates: list[RetrievalResult], top_n: int) -> list[RetrievalResult]:
        todo = [r for r in candidates if (query, r.chunk_id) not in self._score_cache]
        if todo:
            scores = self.reranker.model.predict([[query, r.text] for r in todo])
            for r, s in zip(todo, scores):
                self._score_cache[(query, r.chunk_id)] = float(s)
        scored = [r.model_copy(update={"score": self._score_cache[(query, r.chunk_id)]}) for r in candidates]
        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_n]

    def retrieve(self, query: str) -> RetrievalOutput:
        c = self.config
        article_filter = preprocess_query(query)["article_filter"]
        bm25_query = expand_query(query, self.synonym_pairs) if c.synonyms else query
        dense = self._dense(query, c.rerank_pool)
        bm25 = self._bm25(bm25_query, c.rerank_pool, article_filter)
        fused = weighted_rrf(dense, bm25, k=c.rrf_k, bm25_weight=c.bm25_weight, top_n=c.rerank_pool)
        ranked = self._rerank(query, fused, c.final_n) if c.rerank else fused[:c.final_n]
        return RetrievalOutput(query, fused, ranked, rank_parents(ranked, c.max_parents))

    def context(self, out: RetrievalOutput) -> str:
        return assemble(self.es_client, self.index, out.parents)
