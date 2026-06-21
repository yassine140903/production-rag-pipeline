from pipelines.ingestion.parser import parse_gdpr_html
from pipelines.ingestion.chunker import chunk_articles
from core.embedder import Embedder
from core.qdrant_store import QdrantStore
from core.es_store import ESStore


def run_ingestion(filepath: str):
    # Step 1: Parse
    print("Parsing HTML...")
    articles = parse_gdpr_html(filepath)
    print(f"  Parsed {len(articles)} articles")

    # Step 2: Chunk
    print("Chunking articles...")
    chunks = chunk_articles(articles)
    parents = [c for c in chunks if c.parent_id is None]
    children = [c for c in chunks if c.parent_id is not None]
    print(f"  Created {len(parents)} parent chunks, {len(children)} paragraph chunks")

    # Step 3: Embed (only paragraph chunks — "match small")
    print("Generating embeddings for paragraph chunks...")
    embedder = Embedder()
    vectors = embedder.embed([c.text for c in children])
    print(f"  Generated {len(vectors)} embeddings")

    # Step 4: Index into Qdrant (paragraph chunks with vectors)
    print("Indexing into Qdrant...")
    qdrant = QdrantStore()
    qdrant.create_collection()
    qdrant.upsert_chunks(children, vectors)
    print(f"  Qdrant count: {qdrant.count()}")

    # Step 5: Index into Elasticsearch (all chunks for BM25)
    print("Indexing into Elasticsearch...")
    es = ESStore()
    es.create_index()
    es.index_chunks(chunks)
    print(f"  Elasticsearch count: {es.count()}")

    print("Ingestion complete!")


if __name__ == "__main__":
    run_ingestion("data/Official_Journal_L_119_2016.html")