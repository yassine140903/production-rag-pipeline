from pipelines.ingestion.parser import parse_gdpr_html
from pipelines.ingestion.chunker import chunk_articles

FILEPATH = "data/Official_Journal_L_119_2016.html"


def test_chunks_created_for_all_articles():
    articles = parse_gdpr_html(FILEPATH)
    chunks = chunk_articles(articles)
    # 99 parent chunks + at least 99 paragraph chunks
    assert len(chunks) > 99


def test_parent_chunks_have_no_parent_id():
    articles = parse_gdpr_html(FILEPATH)
    chunks = chunk_articles(articles)
    parents = [c for c in chunks if c.parent_id is None]
    assert len(parents) == 99


def test_paragraph_chunks_point_to_valid_parent():
    articles = parse_gdpr_html(FILEPATH)
    chunks = chunk_articles(articles)
    parent_ids = {c.chunk_id for c in chunks if c.parent_id is None}
    children = [c for c in chunks if c.parent_id is not None]
    for child in children:
        assert child.parent_id in parent_ids, f"Orphan chunk: {child.citation}"


def test_idempotent_chunk_ids():
    articles = parse_gdpr_html(FILEPATH)
    chunks_first = chunk_articles(articles)
    chunks_second = chunk_articles(articles)
    ids_first = [c.chunk_id for c in chunks_first]
    ids_second = [c.chunk_id for c in chunks_second]
    assert ids_first == ids_second