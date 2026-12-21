"""Build the v2 index: Qdrant collection + ES index named `*_v2` (D41: v1's `gdpr_chunks` is never touched).
Same layout as v1: Qdrant holds the paragraph chunks (with vectors); ES holds the parent articles and the
paragraph chunks (BM25 searches both, as in v1)."""
from __future__ import annotations

from core.es_store import ESStore
from core.qdrant_store import QdrantStore
from pipelines.ingestion.parser import parse_gdpr_html
from pipelines.retrieval_v2.chunking import SplitReport, chunk_articles_v2

COLLECTION_V2 = "gdpr_chunks_v2"
INDEX_V2 = "gdpr_chunks_v2"
HTML_PATH = "data/Official_Journal_L_119_2016.html"


def require_v2_name(name: str) -> str:
    if not (name.endswith("_v2") or name.endswith("_v2_bge")):
        raise ValueError(f"refusing to touch {name!r}: v2 indexes must end in _v2 or _v2_bge (the v1 index stays untouched)")
    return name


def build_index_v2(embedder, rebuild: bool = False, html_path: str = HTML_PATH,
                   collection: str = COLLECTION_V2, index: str = INDEX_V2) -> dict:
    require_v2_name(collection), require_v2_name(index)
    limit = embedder.model.max_seq_length
    tokenizer = embedder.model.tokenizer

    def count(text: str) -> int:
        return len(tokenizer(text, add_special_tokens=True)["input_ids"])

    chunks, report = chunk_articles_v2(parse_gdpr_html(html_path), limit, count)
    children = [c for c in chunks if c.parent_id is not None]
    qdrant, es = QdrantStore(collection_name=collection), ESStore(index_name=index)
    if rebuild:
        if qdrant.client.collection_exists(collection):
            qdrant.client.delete_collection(collection)
        if es.client.indices.exists(index=index):
            es.client.indices.delete(index=index)
    elif qdrant.client.collection_exists(collection) or es.client.indices.exists(index=index):
        raise RuntimeError(f"{collection} / {index} already exist; pass rebuild=True to recreate them")
    qdrant.create_collection()
    es.create_index()
    qdrant.upsert_chunks(children, embedder.embed([c.text for c in children]))
    es.index_chunks(chunks)
    return {"max_seq_length": limit, "qdrant_points": qdrant.count(), "es_docs": es.count(),
            "parents": len(chunks) - len(children), "paragraph_chunks": len(children),
            "over_limit_chunks": len(report.over_limit), "over_limit_articles": report.articles,
            "over_limit_detail": [{"article": a, "paragraph": p, "tokens": t} for a, p, t in report.over_limit],
            "split_into_chunks": sum(1 for c in children if c.citation.count(",") > 1),
            "sentence_fallback_pieces": report.fallback_pieces, "still_over_limit": report.still_over_after_split,
            "v1_paragraph_chunks": report.total_children}


def load_v2_chunks(count_tokens, limit: int = 256, html_path: str = HTML_PATH):
    """The v2 chunk set (parents + paragraph chunks), identical to what `build_index_v2` indexes (D42 limit 256 with
    MiniLM's tokenizer). Other embedding models index the SAME chunk set so Qdrant and ES ids stay aligned."""
    return chunk_articles_v2(parse_gdpr_html(html_path), limit, count_tokens)


def build_dense_collection(embedder, collection: str, chunks, expansion_docs=None) -> dict:
    """(Re)create a `*_v2*` Qdrant collection with `embedder`'s vectors for the paragraph chunks (+ expansion docs)."""
    from pipelines.retrieval_v2.expansions import index_expansions
    require_v2_name(collection)
    children = [c for c in chunks if c.parent_id is not None]
    qdrant = QdrantStore(collection_name=collection)
    if qdrant.client.collection_exists(collection):
        qdrant.client.delete_collection(collection)
    qdrant.create_collection()
    qdrant.upsert_chunks(children, embedder.embed_documents([c.text for c in children]))
    out = {"collection": collection, "paragraph_points": len(children), "model": getattr(embedder, "name", "?"),
           "max_chunk_tokens": max(embedder.count_tokens(c.text) for c in children),
           "model_max_seq_length": embedder.max_seq_length}
    if expansion_docs:
        out.update(index_expansions(expansion_docs, embedder, qdrant.client, collection, None, INDEX_V2, replace=False))
    out["points_total"] = qdrant.count()
    return out
