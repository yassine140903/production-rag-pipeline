from unittest.mock import MagicMock
from pipelines.query.bm25_retriever import BM25Retriever


def test_bm25_retriever_returns_ordered_results():
    mock_client = MagicMock()
    mock_client.search.return_value = {
        "hits": {"hits": [
            {"_id": "chunk_1", "_score": 12.5, "_source": {
                "parent_id": "parent_1", "article": 17, "chapter": "Chapter III",
                "citation": "Article 17(1)", "text": "The data subject shall have the right..."}},
            {"_id": "chunk_2", "_score": 8.3, "_source": {
                "parent_id": "parent_2", "article": 5, "chapter": "Chapter II",
                "citation": "Article 5(1)", "text": "Personal data shall be..."}},
        ]}
    }

    retriever = BM25Retriever(client=mock_client, top_k=10)
    results = retriever.retrieve("Article 17 erasure")

    assert len(results) == 2
    assert results[0].chunk_id == "chunk_1"
    assert results[0].score == 12.5


def test_bm25_retriever_empty_results():
    mock_client = MagicMock()
    mock_client.search.return_value = {"hits": {"hits": []}}

    retriever = BM25Retriever(client=mock_client)
    results = retriever.retrieve("nonexistent query")

    assert results == []