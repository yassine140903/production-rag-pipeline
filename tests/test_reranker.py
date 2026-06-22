from unittest.mock import MagicMock, patch
from pipelines.query.reranker import CrossEncoderReranker
from models.retrieval import RetrievalResult
import numpy as np


def _make_result(chunk_id, text="some text"):
    return RetrievalResult(
        chunk_id=chunk_id, parent_id="p1", article_number=1,
        chapter="Chapter I", citation="Article 1", text=text, score=0.5,
    )


@patch("pipelines.query.reranker.CrossEncoder")
def test_reranker_reorders_by_cross_encoder_score(mock_ce_cls):
    mock_model = MagicMock()
    mock_model.predict.return_value = np.array([0.2, 0.9, 0.5])
    mock_ce_cls.return_value = mock_model

    reranker = CrossEncoderReranker(top_n=2)
    results = [_make_result("a"), _make_result("b"), _make_result("c")]

    reranked = reranker.rerank("test query", results)

    assert len(reranked) == 2
    assert reranked[0].chunk_id == "b"
    assert reranked[1].chunk_id == "c"


@patch("pipelines.query.reranker.CrossEncoder")
def test_reranker_empty_input(mock_ce_cls):
    reranker = CrossEncoderReranker()
    assert reranker.rerank("query", []) == []