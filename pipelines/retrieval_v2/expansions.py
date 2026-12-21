"""Document expansion (D43 step 6, doc2query style). `data/article_expansions.json` holds, per GDPR article, a plain
description and 3-5 likely user questions, generated once by an LLM from the article text only and checked against
the text by a separate pass. They are indexed as extra documents (doc_type "expansion") mapped to their article, in
both `*_v2` indexes, and used for retrieval only: the writer still receives parent article text."""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from pipelines.retrieval_v2.retrievers import EXPANSION, EXPANSION_CITATION_MARK

EXPANSIONS_PATH = Path("data/article_expansions.json")
_NAMESPACE = uuid.UUID("5d6c2b3e-0000-4000-8000-000000000042")
_SENTENCE_END = re.compile(r"[.!?](?:\s|$)")


@dataclass
class ExpansionDoc:
    chunk_id: str
    article: int
    kind: str          # "description" | "question"
    n: int             # 0 for the description, 1.. for questions
    text: str
    parent_id: str
    chapter: str

    @property
    def citation(self) -> str:
        label = "description" if self.kind == "description" else f"question {self.n}"
        return f"GDPR Article {self.article}{EXPANSION_CITATION_MARK} ({label})"

    def payload(self) -> dict:
        return {"text": self.text, "article": self.article, "paragraph": None, "chapter": self.chapter,
                "citation": self.citation, "source_document": "GDPR_EU_2016_679", "source_version": "2016-04-27",
                "parent_id": self.parent_id, "doc_type": EXPANSION, "kind": self.kind, "chunk_id": self.chunk_id}


def load_expansions(path: str | Path = EXPANSIONS_PATH) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_expansions(data: dict, articles) -> list[str]:
    """Problems as `article N: message` lines (empty = fine). `articles` = parsed GDPR articles."""
    problems: list[str] = []
    header = data.get("header", {})
    if not (header.get("generator") or {}).get("model"):
        problems.append("header: generator.model missing")
    by_no = {a.article_number: a for a in articles}
    seen: set[int] = set()
    for item in data.get("articles", []):
        n = item.get("article")
        label = f"article {n}"
        if n not in by_no:
            problems.append(f"{label}: not a GDPR article of the corpus")
            continue
        if n in seen:
            problems.append(f"{label}: duplicate")
        seen.add(n)
        desc = (item.get("description") or "").strip()
        sentences = len(_SENTENCE_END.findall(desc))
        if not 2 <= sentences <= 4:
            problems.append(f"{label}: description has {sentences} sentences (need 2-4)")
        qs = item.get("questions") or []
        if not 3 <= len(qs) <= 5 or any(not isinstance(q, str) or not q.strip().endswith("?") for q in qs):
            problems.append(f"{label}: need 3-5 questions ending in '?', got {len(qs)}")
        if len({q.strip().lower() for q in qs}) != len(qs):
            problems.append(f"{label}: duplicate questions")
        sp = item.get("source_paragraphs") or []
        n_par = len(by_no[n].paragraphs)
        if not sp or any(not isinstance(p, int) or not 1 <= p <= n_par for p in sp):
            problems.append(f"{label}: source_paragraphs {sp} not within 1..{n_par}")
    missing = sorted(set(by_no) - seen)
    if missing:
        problems.append(f"missing articles: {missing}")
    return problems


def expansion_docs(data: dict, parent_ids: dict[int, str], chapters: dict[int, str]) -> list[ExpansionDoc]:
    docs: list[ExpansionDoc] = []
    for item in data["articles"]:
        n = item["article"]
        texts = [("description", 0, item["description"].strip())] + [("question", i, q.strip())
                                                                   for i, q in enumerate(item["questions"], 1)]
        for kind, i, text in texts:
            cid = str(uuid.uuid5(_NAMESPACE, f"exp|{n}|{kind}|{i}"))
            docs.append(ExpansionDoc(cid, n, kind, i, text, parent_ids[n], chapters[n]))
    return docs


def index_expansions(docs: list[ExpansionDoc], embedder, qdrant_client, collection: str, es_client, index: str,
                     replace: bool = True) -> dict:
    """Add the expansion docs to a *_v2 Qdrant collection and (once per index) to the *_v2 ES index."""
    from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct
    from pipelines.retrieval_v2.index import require_v2_name
    require_v2_name(collection), require_v2_name(index)
    flt = Filter(must=[FieldCondition(key="doc_type", match=MatchValue(value=EXPANSION))])
    if replace:
        qdrant_client.delete(collection_name=collection, points_selector=flt)
    vectors = embedder.embed_documents([d.text for d in docs])
    qdrant_client.upsert(collection_name=collection, points=[
        PointStruct(id=d.chunk_id, vector=v, payload=d.payload()) for d, v in zip(docs, vectors)])
    return {"collection": collection, "qdrant_expansion_points": len(docs)}


def index_expansions_es(docs: list[ExpansionDoc], es_client, index: str, replace: bool = True) -> dict:
    from pipelines.retrieval_v2.index import require_v2_name
    require_v2_name(index)
    es_client.indices.put_mapping(index=index, properties={"doc_type": {"type": "keyword"}, "kind": {"type": "keyword"}})
    if replace:
        es_client.delete_by_query(index=index, query={"term": {"doc_type": EXPANSION}}, refresh=True)
    for d in docs:
        es_client.index(index=index, id=d.chunk_id, document=d.payload())
    es_client.indices.refresh(index=index)
    return {"index": index, "es_expansion_docs": len(docs)}
