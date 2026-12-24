"""Better retrieval (system B) as a served pipeline: retrieval v2, then one writer call with v1's prompt, as
measured in M5 and M7 (D62). Same `run` result shape as QueryPipeline's."""
from __future__ import annotations

import threading
import time
from typing import Callable

from core.llm import call_llm
from pipelines.evaluation.v1_runner import ABSTENTION, writer_messages
from pipelines.retrieval_v2.assembly import build_v2, retrieve_b
from pipelines.retrieval_v2.retriever import RetrievalV2
from pipelines.retrieval_v2.retrievers import is_expansion


def hosted_writer(messages: list[dict]):
    return call_llm("writer", messages)


class BetterRetrievalPipeline:
    """The models are loaded on first use, or by `load()` at startup."""

    def __init__(self, factory: Callable = build_v2, write_llm: Callable = hosted_writer):
        self.factory, self.write_llm = factory, write_llm
        self._base = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._base is None:
                self._base = self.factory()
            return self._base

    def retrieval(self) -> RetrievalV2:
        """The shared models and clients with empty result caches, so a server does not keep every query."""
        b = self.load()
        return RetrievalV2(b.dense, b.bm25, b.reranker, b.config, b.synonym_pairs, b.es_client, b.index)

    def writer_input(self, question: str) -> tuple[dict, list[dict]]:
        ret = retrieve_b(self.retrieval(), question)
        return ret, writer_messages(question, ret["context"])

    def run(self, question: str) -> dict:
        t0 = time.perf_counter()
        ret, messages = self.writer_input(question)
        t1 = time.perf_counter()
        if not ret["context"].strip():
            answer = ABSTENTION
        else:
            res = self.write_llm(messages)
            if res.text is None or not res.text.strip():
                raise RuntimeError(f"The writer returned no text ({res.model_error or res.finish_reason}).")
            answer = res.text
        out = ret["out"]
        return {
            "answer": answer,
            "context": ret["context"],
            # An expansion hit is a hit on its article (retrieval only), so it is reported as the article.
            "sources": [{"citation": f"GDPR Article {r.article_number}" if is_expansion(r) else r.citation,
                         "article": r.article_number} for r in out.ranked],
            "timings": {"retrieval": t1 - t0, "generation": time.perf_counter() - t1},
            "top_fusion_score": out.fused[0].score if out.fused else 0.0,
            "top_reranker_score": out.ranked[0].score if out.ranked else 0.0,
        }
