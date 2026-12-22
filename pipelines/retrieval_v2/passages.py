"""Passages shown to a decider (D50), for the agent and the router. Display only: retrieval v2's settings, ranking and
the writer's context are not touched.

Walk the reranked list until `k` paragraph chunks are collected:
  * a paragraph chunk is used as is (unless it was shown in an earlier search);
  * an expansion or whole-article hit is replaced by its article's best paragraph for this query (frozen reranker);
    if the article is already in this search's list the hit is skipped, and if that paragraph was shown earlier the
    article's next best unseen one is taken.
Expansion text is never shown.
"""
from __future__ import annotations

from typing import Any, Callable, Sequence

from pipelines.retrieval_v2.retrievers import is_expansion

K = 5


def is_paragraph(r: Any) -> bool:
    return bool(r.parent_id) and not is_expansion(r)


def map_to_paragraphs(ranked: Sequence[Any], paragraphs_of: Callable[[int], Sequence[Any]],
                      shown_ids: set[str] | frozenset = frozenset(), k: int = K) -> tuple[list, dict]:
    """`paragraphs_of(article)` = that article's paragraph chunks, best first for the query.
    Returns (chunks, how many came from an expansion / whole-article hit)."""
    picked: list = []
    mapped = {"expansion": 0, "parent": 0}
    taken = set(shown_ids)          # chunk ids already shown or picked
    articles: set[int] = set()      # articles already in this search's list
    for r in ranked:
        if len(picked) == k:
            break
        if is_paragraph(r):
            if r.chunk_id in taken:
                continue
            chunk = r
        else:
            if r.article_number in articles:
                continue
            chunk = next((p for p in paragraphs_of(r.article_number)
                          if is_paragraph(p) and p.chunk_id not in taken), None)
            if chunk is None:
                continue
            mapped["expansion" if is_expansion(r) else "parent"] += 1
        picked.append(chunk)
        taken.add(chunk.chunk_id)
        articles.add(chunk.article_number)
    return picked, mapped
