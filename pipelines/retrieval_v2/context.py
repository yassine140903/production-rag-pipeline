"""D40: parents are ranked by the sum of 1/rank of their reranked chunks (plain 1/rank, rank starts at 1, no +k),
cap 5 parents. v1 summed cross-encoder scores, which are mostly negative, so more matching chunks lowered an
article's total."""
from __future__ import annotations

from elasticsearch import Elasticsearch

from models.retrieval import RetrievalResult
from pipelines.retrieval_v2.retrievers import is_expansion

SEPARATOR = "\n\n---\n\n"


def rank_parents(ranked: list[RetrievalResult], max_parents: int = 5) -> list[tuple[str, float, RetrievalResult]]:
    """(parent_id, score, best chunk) for the top parents. Ties go to the parent whose best chunk ranks higher."""
    score: dict[str, float] = {}
    best: dict[str, tuple[int, RetrievalResult]] = {}
    for rank, r in enumerate(ranked, start=1):
        pid = r.parent_id or r.chunk_id
        score[pid] = score.get(pid, 0.0) + 1.0 / rank
        best.setdefault(pid, (rank, r))
    order = sorted(score, key=lambda p: (-score[p], best[p][0]))[:max_parents]
    return [(pid, score[pid], best[pid][1]) for pid in order]


def assemble(es: Elasticsearch, index: str, parents: list[tuple[str, float, RetrievalResult]]) -> str:
    """Same text layout as v1's ContextAssembler: header, then the full parent article."""
    if not parents:
        return ""
    docs = es.mget(index=index, ids=[pid for pid, _, _ in parents])["docs"]
    texts = {d["_id"]: d["_source"]["text"] for d in docs if d.get("found")}
    # An expansion hit only maps to its article: the header names the article and the text is the parent article's.
    # Expansion text never goes into the context (if the parent were missing, it is skipped, not replaced).
    sections = []
    for pid, _, r in parents:
        if is_expansion(r) and pid not in texts:
            continue
        citation = f"GDPR Article {r.article_number}" if is_expansion(r) else r.citation
        sections.append(f"[Source: {citation} | Chapter: {r.chapter}]\n{texts.get(pid, r.text)}")
    return SEPARATOR.join(sections)
