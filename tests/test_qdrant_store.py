from core.qdrant_store import QdrantStore
from models.chunk import Chunk


def get_test_store():
    store = QdrantStore()
    store.client.delete_collection("gdpr_chunks")  # clean slate
    store.create_collection()
    return store


def make_chunk(chunk_id, text, parent_id=None):
    return Chunk(
        chunk_id=chunk_id,
        text=text,
        article=1,
        paragraph=1 if parent_id else None,
        chapter="CHAPTER I — General provisions",
        citation="GDPR Article 1",
        source_document="GDPR_EU_2016_679",
        source_version="2016-04-27",
        parent_id=parent_id,
    )


def test_create_collection():
    store = get_test_store()
    assert store.client.collection_exists("gdpr_chunks")


def test_upsert_and_count():
    store = get_test_store()
    chunk = make_chunk("00000000-0000-0000-0000-000000000001", "test text")
    store.upsert_chunks([chunk], [[0.1] * 384])
    assert store.count() == 1


def test_get_by_id():
    store = get_test_store()
    chunk = make_chunk("00000000-0000-0000-0000-000000000002", "hello world")
    store.upsert_chunks([chunk], [[0.2] * 384])
    result = store.get_by_id("00000000-0000-0000-0000-000000000002")
    assert result is not None
    assert result.payload["text"] == "hello world"


def test_upsert_is_idempotent():
    store = get_test_store()
    chunk = make_chunk("00000000-0000-0000-0000-000000000003", "same text")
    store.upsert_chunks([chunk], [[0.3] * 384])
    store.upsert_chunks([chunk], [[0.3] * 384])
    assert store.count() == 1