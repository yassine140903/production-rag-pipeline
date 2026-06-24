from unittest.mock import MagicMock
from pipelines.query.dense_retriever import DenseRetriever


def test_dense_retriever_returns_ordered_results():
    mock_client = MagicMock()
    mock_embedder = MagicMock()
    mock_embedder.embed.return_value = [0.1] * 384

    mock_client.query_points.return_value = MagicMock(points=[
        MagicMock(
            id="chunk_1", score=0.95,
            payload={"parent_id": "parent_1", "article": 17, "chapter": "Chapter III",
                     "citation": "Article 17(1)", "text": "The data subject shall have the right..."}
        ),
        MagicMock(
            id="chunk_2", score=0.80,
            payload={"parent_id": "parent_2", "article": 5, "chapter": "Chapter II",
                     "citation": "Article 5(1)", "text": "Personal data shall be..."}
        ),
    ])

    retriever = DenseRetriever(client=mock_client, embedder=mock_embedder, top_k=10)
    results = retriever.retrieve("right to erasure")

    mock_embedder.embed.assert_called_once_with("right to erasure")
    assert len(results) == 2
    assert results[0].chunk_id == "chunk_1"
    assert results[0].score > results[1].score
    assert results[0].article_number == 17


def test_dense_retriever_empty_results():
    mock_client = MagicMock()
    mock_embedder = MagicMock()
    mock_embedder.embed.return_value = [0.1] * 384
    mock_client.query_points.return_value = MagicMock(points=[])

    retriever = DenseRetriever(client=mock_client, embedder=mock_embedder)
    results = retriever.retrieve("something irrelevant")

    assert results == []