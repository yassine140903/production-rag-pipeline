from core.embedder import Embedder


def test_embedder_returns_correct_dimensions():
    embedder = Embedder()
    vectors = embedder.embed(["test sentence"])
    # all-MiniLM-L6-v2 produces 384-dimensional vectors
    assert len(vectors) == 1
    assert len(vectors[0]) == 384


def test_embedder_batch():
    embedder = Embedder()
    vectors = embedder.embed(["first", "second", "third"])
    assert len(vectors) == 3


def test_same_text_same_vector():
    embedder = Embedder()
    v1 = embedder.embed(["hello world"])
    v2 = embedder.embed(["hello world"])
    assert v1 == v2