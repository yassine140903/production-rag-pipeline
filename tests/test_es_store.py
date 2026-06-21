from core.es_store import ESStore

INDEX = "gdpr_chunks"


def get_test_store():
    store = ESStore()
    if store.client.indices.exists(index=INDEX):
        store.client.indices.delete(index=INDEX)
    store.create_index()
    return store


def make_chunk():
    from models.chunk import Chunk
    return Chunk(
        chunk_id="00000000-0000-0000-0000-000000000001",
        text="Personal data shall be processed lawfully",
        article=5,
        paragraph=1,
        chapter="CHAPTER II — Principles",
        citation="GDPR Article 5, Paragraph 1",
        source_document="GDPR_EU_2016_679",
        source_version="2016-04-27",
        parent_id="00000000-0000-0000-0000-000000000099",
    )


def test_create_index():
    store = get_test_store()
    assert store.client.indices.exists(index=INDEX)


def test_index_and_count():
    store = get_test_store()
    store.index_chunks([make_chunk()])
    assert store.count() == 1


def test_bm25_search():
    store = get_test_store()
    store.index_chunks([make_chunk()])
    results = store.search_bm25("personal data lawfully")
    assert len(results) > 0
    assert results[0]["_source"]["article"] == 5


def test_index_is_idempotent():
    store = get_test_store()
    chunk = make_chunk()
    store.index_chunks([chunk])
    store.index_chunks([chunk])
    assert store.count() == 1