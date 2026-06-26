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
        parsed = preprocess_query(question)

        dense_results = self.dense_retriever.retrieve(question)
        bm25_results = self.bm25_retriever.retrieve(
            question, article_filter=parsed["article_filter"]
        )

        fused = rrf_fuse(dense_results, bm25_results)

        reranked = self.reranker.rerank(question, fused)

        context = self.context_assembler.assemble(reranked)

        answer = self.generator.generate(question, context)

 # Replace the return statement in pipeline.py
        return {
            "answer": answer,
            "context": context,
            "sources": [
                {"citation": r.citation, "article": r.article_number}
                for r in reranked
            ],
        }