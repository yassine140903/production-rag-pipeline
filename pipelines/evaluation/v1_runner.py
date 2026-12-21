"""v1 pipeline run with the D12 writer (M3a).

Retrieval, reranking, context assembly and the writer prompt are v1's, unchanged: the components
come from `QueryPipeline`, the prompt text from `pipelines.query.generator` (SYSTEM_PROMPT,
USER_TEMPLATE). The only difference is the transport: the writer call goes through
`core.llm.call_llm("writer", ...)` (Groq gpt-oss-120b, reasoning effort low, cached) instead of
v1's Mistral client (D13). Router (M5) must call `retrieve` and `writer_messages` from here so its
writer prompts are byte-identical to v1's and hit the cache (D37).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from pipelines.query.generator import SYSTEM_PROMPT, USER_TEMPLATE
from pipelines.query.pipeline import QueryPipeline

ABSTENTION = "I cannot answer this based on the available context."
ABSTENTION_MARK = "I cannot answer this based on the available context"  # same test as api/app.py
_HEADER_RE = re.compile(r"^\[Source: (.*?) \| Chapter:", re.M)
TOP_K = 5  # Recall@5 cutoff (D7)


def turn2_question(question: str, missing_info: str) -> str:
    """D2/D5b: the full question for turn 2 = original question + the user's reply."""
    return f"{question} {missing_info}"


def build_pipeline() -> QueryPipeline:
    from elasticsearch import Elasticsearch
    from qdrant_client import QdrantClient

    from core.embedder import Embedder
    return QueryPipeline(qdrant_client=QdrantClient(host="localhost", port=6333),
                         es_client=Elasticsearch("http://localhost:9201"), embedder=Embedder())


@dataclass
class Retrieval:
    question: str
    reranked: list[Any]                 # RetrievalResult, top 10 after rerank (v1's top_n)
    context: str                        # parent articles passed to the writer (v1: max 5 parents)
    parent_citations: list[str] = field(default_factory=list)

    @property
    def top5(self) -> list[dict]:
        return [{"chunk_id": r.chunk_id, "article": r.article_number, "citation": r.citation,
                 "score": round(r.score, 4)} for r in self.reranked[:TOP_K]]

    @property
    def top_score(self) -> float:
        return self.reranked[0].score if self.reranked else 0.0

    def retrieved_articles(self) -> list[int]:
        """Distinct article numbers in rank order over all reranked results (as the v1 adapter does)."""
        seen: list[int] = []
        for r in self.reranked:
            if r.article_number not in seen:
                seen.append(r.article_number)
        return seen


def retrieve(pipeline: QueryPipeline, question: str) -> Retrieval:
    """Exactly the retrieval half of QueryPipeline.run (no timings)."""
    from pipelines.query.query_preprocessor import preprocess_query
    parsed = preprocess_query(question)
    dense = pipeline.dense_retriever.retrieve(question)
    bm25 = pipeline.bm25_retriever.retrieve(question, article_filter=parsed["article_filter"])
    from pipelines.query.rrf_fusion import rrf_fuse
    fused = rrf_fuse(dense, bm25)
    reranked = pipeline.reranker.rerank(question, fused)
    context = pipeline.context_assembler.assemble(reranked)
    return Retrieval(question, reranked, context, _HEADER_RE.findall(context))


def writer_messages(question: str, context: str) -> list[dict]:
    """v1's writer messages, byte for byte (generator.py)."""
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_TEMPLATE.format(context=context, question=question)}]


def prompt_hash(messages: list[dict]) -> str:
    return hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def v1_action(answer: str) -> str:
    """D8: an answer -> 'answer'; an abstention -> 'decline' (v1 can never clarify)."""
    return "decline" if ABSTENTION_MARK in answer else "answer"


class Pacer:
    """Keeps a rolling 60 s window under a tokens-per-minute budget (and a minimum gap per call).
    Uses real usage of finished calls and the prompt estimate + expected output for the next one."""

    def __init__(self, tpm: int = 7000, min_gap_s: float = 6.5, clock=time.monotonic, sleep=time.sleep):
        self.tpm, self.min_gap_s, self.clock, self.sleep = tpm, min_gap_s, clock, sleep
        self.window: list[tuple[float, int]] = []
        self.last = -1e9

    def wait(self, expected_tokens: int) -> float:
        waited = 0.0
        while True:
            now = self.clock()
            self.window = [(t, n) for t, n in self.window if now - t < 60]
            used = sum(n for _, n in self.window)
            gap = self.min_gap_s - (now - self.last)
            need = 0.0
            if used + expected_tokens > self.tpm and self.window:
                need = max(need, 60 - (now - self.window[0][0]) + 0.5)
            need = max(need, gap)
            if need <= 0:
                return waited
            self.sleep(need)
            waited += need

    def record(self, tokens: int) -> None:
        now = self.clock()
        self.window.append((now, tokens))
        self.last = now
