"""Build the complete v2 index that serving needs, with the frozen M4 settings (D62).

  python -m pipelines.retrieval_v2.setup

ES index: parents, paragraph chunks (D42 split) and expansion documents. Qdrant collection: bge vectors of the
paragraph chunks and expansion documents. A store that already holds every expected document is left alone; a missing
or incomplete one is recreated. Nothing is compared, tuned or written to disk. Startup calls `ensure_v2_index`.
"""
from __future__ import annotations

import argparse
import logging
import os
import time
from dataclasses import dataclass

from core import config as C
from core.es_store import ESStore
from core.qdrant_store import QdrantStore
from pipelines.ingestion.parser import parse_gdpr_html
from pipelines.retrieval_v2 import embedding
from pipelines.retrieval_v2.expansions import (ExpansionDoc, expansion_docs, index_expansions_es, load_expansions,
                                               validate_expansions)
from pipelines.retrieval_v2.index import HTML_PATH, build_dense_collection, load_v2_chunks, require_v2_name

logger = logging.getLogger(__name__)


@dataclass
class V2Documents:
    chunks: list               # parents + paragraph chunks
    expansions: list[ExpansionDoc]

    @property
    def es_ids(self) -> list[str]:
        return list(dict.fromkeys([c.chunk_id for c in self.chunks] + [d.chunk_id for d in self.expansions]))

    @property
    def qdrant_ids(self) -> list[str]:
        return list(dict.fromkeys([c.chunk_id for c in self.chunks if c.parent_id is not None]
                                  + [d.chunk_id for d in self.expansions]))


def load_documents(count_tokens) -> V2Documents:
    """The documents of the frozen index. `count_tokens` is MiniLM's: D42 split the chunks with its tokenizer."""
    articles = parse_gdpr_html(HTML_PATH)
    data = load_expansions()
    if problems := validate_expansions(data, articles):
        raise ValueError("data/article_expansions.json is invalid:\n" + "\n".join(problems))
    chunks, _ = load_v2_chunks(count_tokens)
    parent_ids = {c.article: c.chunk_id for c in chunks if c.parent_id is None}
    chapters = {a.article_number: a.chapter for a in articles}
    return V2Documents(chunks, expansion_docs(data, parent_ids, chapters))


def es_complete(es, index: str, ids: list[str]) -> bool:
    if not es.indices.exists(index=index):
        return False
    return all(d.get("found") for d in es.mget(index=index, ids=ids, source=False)["docs"])


def qdrant_complete(qdrant, collection: str, ids: list[str]) -> bool:
    if not qdrant.collection_exists(collection):
        return False
    return len(qdrant.retrieve(collection_name=collection, ids=ids, with_payload=False, with_vectors=False)) == len(ids)


def wait_for_stores(qdrant, es, timeout_s: float = 120, sleep=time.sleep, clock=time.monotonic) -> None:
    """On a first `docker-compose up`, Elasticsearch answers some seconds after the API starts."""
    deadline = clock() + timeout_s
    while True:
        try:
            qdrant.get_collections()
            es.cluster.health(wait_for_status="yellow", timeout="5s")
            return
        except Exception as e:
            if clock() >= deadline:
                raise RuntimeError(f"Qdrant or Elasticsearch did not answer within {timeout_s:.0f} s: {e}") from e
            logger.info("waiting for Qdrant and Elasticsearch: %s", type(e).__name__)
            sleep(2)


def ensure_v2_index(collection: str = C.RETRIEVAL_V2_COLLECTION, index: str = C.RETRIEVAL_V2_INDEX) -> dict:
    """Make `index` (ES) and `collection` (Qdrant) complete. Returns which of them were built, and the counts."""
    require_v2_name(collection), require_v2_name(index)
    start = time.perf_counter()
    es_store, qdrant_store = ESStore(index_name=index), QdrantStore(collection_name=collection)
    es, qdrant = es_store.client, qdrant_store.client
    wait_for_stores(qdrant, es)
    docs = load_documents(embedding.minilm_embedder().count_tokens)
    built = []
    if not es_complete(es, index, docs.es_ids):
        logger.warning("building the Elasticsearch index %s (%d documents)", index, len(docs.es_ids))
        if es.indices.exists(index=index):
            es.indices.delete(index=index)
        es_store.create_index()
        es_store.index_chunks(docs.chunks)
        index_expansions_es(docs.expansions, es, index, replace=False)
        built.append("elasticsearch")
    if not qdrant_complete(qdrant, collection, docs.qdrant_ids):
        logger.warning("building the Qdrant collection %s (%d points)", collection, len(docs.qdrant_ids))
        bge = embedding.bge_small_embedder()
        assert (C.RETRIEVAL_V2_EMBEDDER, C.RETRIEVAL_V2_EMBEDDER_REVISION) == (bge.name, bge.revision)
        build_dense_collection(bge, collection, docs.chunks, docs.expansions)  # recreates the collection
        built.append("qdrant")
    return {"built": built, "es_docs": es_store.count(), "qdrant_points": qdrant_store.count(),
            "seconds": round(time.perf_counter() - start, 1)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--collection", default=C.RETRIEVAL_V2_COLLECTION, help="Qdrant collection, must end in _v2[_bge]")
    ap.add_argument("--index", default=C.RETRIEVAL_V2_INDEX, help="Elasticsearch index, must end in _v2")
    args = ap.parse_args()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "WARNING"))
    print(ensure_v2_index(args.collection, args.index))


if __name__ == "__main__":
    main()
