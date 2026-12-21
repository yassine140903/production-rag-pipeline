"""BM25 query synonyms (lay term -> GDPR term). File format, one pair per line, '#' starts a comment:

    lay term = gdpr term [, more gdpr terms]

Only the BM25 query is expanded (the matched GDPR terms are appended); dense search and the reranker see the
original question. Matching is on whole words, case-insensitive."""
from __future__ import annotations

import re
from pathlib import Path

Pairs = list[tuple[str, str]]


def load_pairs(path: str | Path) -> Pairs:
    pairs: Pairs = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise ValueError(f"{path}: expected 'lay term = gdpr term', got {raw!r}")
        lay, gdpr = (x.strip() for x in line.split("=", 1))
        if not lay or not gdpr:
            raise ValueError(f"{path}: empty side in {raw!r}")
        pairs.append((lay.lower(), " ".join(gdpr.replace(",", " ").split())))
    return pairs


def expand_query(query: str, pairs: Pairs) -> str:
    lowered = query.lower()
    extra = [gdpr for lay, gdpr in pairs if re.search(rf"\b{re.escape(lay)}\b", lowered)]
    return query if not extra else f"{query} {' '.join(extra)}"
