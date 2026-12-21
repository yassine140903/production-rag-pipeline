"""D42 chunk rule: a paragraph chunk longer than the embedding model's token limit is split at natural boundaries.

* Art. 4 (numbered definitions "(1) 'x' means ...; (2) ..."): one chunk per definition.
* Other articles (points "(a) ...; (b) ..."): one chunk per point, prefixed with the paragraph's lead-in when
  lead-in + point still fits the limit (the lead-in carries the meaning: "Processing shall be lawful only if: ...").
* A piece that is still too long (long point, trailing sentences) is split at sentence ends, then at words.
Chunks that fit are kept exactly as v1 made them (same text, same id). Parent documents are unchanged.
GDPR-only cut (D21) is not touched: this module only receives the parsed GDPR articles.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from typing import Callable

from models.chunk import Chunk
from models.parsed_article import ParsedArticle
from pipelines.ingestion.chunker import SOURCE_DOCUMENT, SOURCE_VERSION, _generate_chunk_id

TokenCounter = Callable[[str], int]

_MARK_PREFIX = r"(?:(?<=[:;.])|(?<=; and)|(?<=; or)|(?<=, and)|(?<=, or))\s+"
_POINT_RE = re.compile(_MARK_PREFIX + r"\(([a-z])\)\s")
_DEFINITION_RE = re.compile(r"(?<=[:;.])\s+\((\d{1,2})\)\s(?=[‘'])")
_SENTENCE_END_RE = re.compile(r"(?<=[.;])\s+")


@dataclass
class SplitReport:
    over_limit: list[tuple[int, int, int]] = field(default_factory=list)  # (article, paragraph, tokens)
    still_over_after_split: list[tuple[int, int, int, int]] = field(default_factory=list)  # + part index
    fallback_pieces: int = 0
    total_children: int = 0

    @property
    def articles(self) -> list[int]:
        return sorted({a for a, _, _ in self.over_limit})


def _sequential_markers(text: str, regex: re.Pattern, expected: Callable[[int], str]) -> list[re.Match]:
    """Matches of `regex` taken in order: the n-th accepted marker must be expected(n). Ignores look-alikes such as
    nested '(i)' or a reference '(b)' that are out of sequence."""
    out: list[re.Match] = []
    pos = 0
    while True:
        for m in regex.finditer(text, pos):
            if m.group(1) == expected(len(out)):
                out.append(m)
                pos = m.end()
                break
        else:
            return out


def _letter(n: int) -> str:
    return chr(ord("a") + n)


def _number(n: int) -> str:
    return str(n + 1)


def _pack_sentences(text: str, limit: int, count: TokenCounter) -> list[str]:
    units: list[str] = []
    for sentence in _SENTENCE_END_RE.split(text):
        if count(sentence) <= limit:
            units.append(sentence)
            continue
        words, cur = sentence.split(), []
        for w in words:  # last resort: a sentence longer than the limit is cut at words
            if cur and count(" ".join(cur + [w])) > limit:
                units.append(" ".join(cur))
                cur = []
            cur.append(w)
        if cur:
            units.append(" ".join(cur))
    chunks: list[str] = []
    for u in units:
        if chunks and count(chunks[-1] + " " + u) <= limit:
            chunks[-1] += " " + u
        else:
            chunks.append(u)
    return chunks


def split_text(text: str, limit: int, count: TokenCounter) -> tuple[list[tuple[str, str]], int]:
    """(label, piece) pairs for one over-limit paragraph text, and the number of pieces made by the sentence
    fallback. Labels: 'Definition (n)', 'Point (x)', 'Part k'."""
    defs = _sequential_markers(text, _DEFINITION_RE, _number)
    if len(defs) >= 2:
        pieces = []
        for i, m in enumerate(defs):
            body = text[m.end():(defs[i + 1].start() if i + 1 < len(defs) else len(text))].strip()
            pieces.append((f"Definition ({m.group(1)})", f"({m.group(1)}) {body}"))
        label_pieces = pieces
        lead = ""
    else:
        pts = _sequential_markers(text, _POINT_RE, _letter)
        if len(pts) >= 2:
            lead = text[:pts[0].start()].strip()
            label_pieces = []
            for i, m in enumerate(pts):
                end = pts[i + 1].start() if i + 1 < len(pts) else len(text)
                label_pieces.append((f"Point ({m.group(1)})", f"({m.group(1)}) {text[m.end():end].strip()}"))
        else:
            lead, label_pieces = "", []

    out: list[tuple[str, str]] = []
    fallback = 0
    if not label_pieces:  # no structure to follow: sentences
        for i, piece in enumerate(_pack_sentences(text, limit, count), 1):
            out.append((f"Part {i}", piece))
            fallback += 1
        return out, fallback
    for label, piece in label_pieces:
        with_lead = f"{lead} {piece}" if lead else piece
        if count(with_lead) <= limit:
            out.append((label, with_lead))
        elif count(piece) <= limit:
            out.append((label, piece))
        else:
            for j, sub in enumerate(_pack_sentences(piece, limit, count), 1):
                out.append((f"{label}, part {j}", sub))
                fallback += 1
    return out, fallback


def _split_chunk_id(article: int, paragraph: int, label: str, text: str) -> str:
    digest = hashlib.sha256(f"v2|{article}|{paragraph}|{label}|{text}".encode("utf-8")).hexdigest()
    return str(uuid.UUID(digest[:32]))


def chunk_articles_v2(articles: list[ParsedArticle], limit: int, count: TokenCounter) -> tuple[list[Chunk], SplitReport]:
    """Same parents as v1; paragraph chunks over `limit` tokens are split (D42), the others are v1's, unchanged."""
    chunks: list[Chunk] = []
    report = SplitReport()
    for article in articles:
        parent_text = f"Article {article.article_number}: {article.article_title}\n\n" + "\n\n".join(article.paragraphs)
        parent_id = _generate_chunk_id(parent_text)
        citation = f"GDPR Article {article.article_number}"
        chunks.append(Chunk(chunk_id=parent_id, text=parent_text, article=article.article_number, paragraph=None,
                            chapter=article.chapter, citation=citation, source_document=SOURCE_DOCUMENT,
                            source_version=SOURCE_VERSION, parent_id=None))
        for idx, para in enumerate(article.paragraphs, start=1):
            report.total_children += 1
            n_tokens = count(para)
            if n_tokens <= limit:
                chunks.append(Chunk(chunk_id=_generate_chunk_id(para), text=para, article=article.article_number,
                                    paragraph=idx, chapter=article.chapter, citation=f"{citation}, Paragraph {idx}",
                                    source_document=SOURCE_DOCUMENT, source_version=SOURCE_VERSION, parent_id=parent_id))
                continue
            report.over_limit.append((article.article_number, idx, n_tokens))
            pieces, fallback = split_text(para, limit, count)
            report.fallback_pieces += fallback
            for part, (label, piece) in enumerate(pieces, 1):
                if count(piece) > limit:
                    report.still_over_after_split.append((article.article_number, idx, part, count(piece)))
                chunks.append(Chunk(chunk_id=_split_chunk_id(article.article_number, idx, label, piece), text=piece,
                                    article=article.article_number, paragraph=idx, chapter=article.chapter,
                                    citation=f"{citation}, Paragraph {idx}, {label}", source_document=SOURCE_DOCUMENT,
                                    source_version=SOURCE_VERSION, parent_id=parent_id))
    return chunks, report
