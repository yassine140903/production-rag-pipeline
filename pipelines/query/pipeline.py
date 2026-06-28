import time
from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from core.embedder import Embedder
from pipelines.query.query_preprocessor import preprocess_query
from pipelines.query.dense_retriever import DenseRetriever
from pipelines.query.bm25_retriever import BM25Retriever
from pipelines.query.rrf_fusion import rrf_fuse
from pipelines.query.reranker import CrossEncoderReranker
from pipelines.query.context_assembly import ContextAssembler
from pipelines.query.generator import GDPRGenerator


class QueryPipeline:
    def __init__(
        self,
        qdrant_client: QdrantClient,
        es_client: Elasticsearch,
        embedder: Embedder,
    ):
        self.dense_retriever = DenseRetriever(client=qdrant_client, embedder=embedder)
        self.bm25_retriever = BM25Retriever(client=es_client)
        self.reranker = CrossEncoderReranker()
        self.context_assembler = ContextAssembler(es_client=es_client)
        self.generator = GDPRGenerator()

    def run(self, question: str) -> dict:
        timings = {}

        t0 = time.perf_counter()
        parsed = preprocess_query(question)
        timings["preprocessing"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        dense_results = self.dense_retriever.retrieve(question)
        timings["dense_retrieval"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        bm25_results = self.bm25_retriever.retrieve(
            question, article_filter=parsed["article_filter"]
        )
        timings["bm25_retrieval"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        fused = rrf_fuse(dense_results, bm25_results)
        timings["fusion"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        reranked = self.reranker.rerank(question, fused)
        timings["reranking"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        context = self.context_assembler.assemble(reranked)
        timings["context_assembly"] = time.perf_counter() - t0

        t0 = time.perf_counter()
        answer = self.generator.generate(question, context)
        timings["generation"] = time.perf_counter() - t0

        return {
            "answer": answer,
            "context": context,
            "sources": [
                {"citation": r.citation, "article": r.article_number}
                for r in reranked
            ],
            "timings": timings,
            "top_fusion_score": fused[0].score if fused else 0.0,
            "top_reranker_score": reranked[0].score if reranked else 0.0,
        }