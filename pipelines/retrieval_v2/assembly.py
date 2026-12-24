"""Better retrieval's assembly (system B): the frozen retrieval v2 (core.config RETRIEVAL_V2_*) and its writer
context. The one copy: scripts/run_m5.py, `POST /query` and the agent's search all build from here."""
from __future__ import annotations

import os

from core import config as C
from pipelines.evaluation.v1_runner import _HEADER_RE


def build_v2(collection: str = C.RETRIEVAL_V2_COLLECTION, index: str = C.RETRIEVAL_V2_INDEX):
    """Hosts come from the same variables as v1's."""
    from elasticsearch import Elasticsearch
    from qdrant_client import QdrantClient

    from pipelines.query.reranker import CrossEncoderReranker
    from pipelines.retrieval_v2 import embedding
    from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2
    from pipelines.retrieval_v2.retrievers import BM25RetrieverV2, DenseRetrieverV2

    qdrant = QdrantClient(host=os.getenv("QDRANT_HOST", "localhost"), port=int(os.getenv("QDRANT_PORT", "6333")))
    es = Elasticsearch(os.getenv("ES_URL", "http://localhost:9201"))
    bge = embedding.bge_small_embedder()
    assert (C.RETRIEVAL_V2_EMBEDDER, C.RETRIEVAL_V2_EMBEDDER_REVISION) == (bge.name, bge.revision)
    cfg = RetrievalConfig(rerank_pool=C.RETRIEVAL_V2_RERANK_POOL, rerank=C.RETRIEVAL_V2_RERANK,
                          bm25_weight=C.RETRIEVAL_V2_BM25_WEIGHT, rrf_k=C.RETRIEVAL_V2_RRF_K,
                          synonyms=C.RETRIEVAL_V2_SYNONYMS, expansions=C.RETRIEVAL_V2_EXPANSIONS)
    reranker = CrossEncoderReranker()
    assert C.RETRIEVAL_V2_RERANKER.endswith("ms-marco-MiniLM-L-6-v2")
    return RetrievalV2(DenseRetrieverV2(qdrant, bge, collection), BM25RetrieverV2(es, index), reranker, cfg,
                       es_client=es, index=index)


def retrieve_b(v2, text: str) -> dict:
    out = v2.retrieve(text)
    context = v2.context(out)
    return {"out": out, "context": context, "parent_citations": _HEADER_RE.findall(context)}
