from pipelines.query.rrf_fusion import rrf_fuse
from models.retrieval import RetrievalResult


def _make_result(chunk_id, score=0.5, article=1):
    return RetrievalResult(
        chunk_id=chunk_id, parent_id=f"parent_{chunk_id}",
        article_number=article, chapter="Chapter I",
        citation=f"Article {article}", text=f"Text for {chunk_id}",
        score=score,
    )


def test_rrf_shared_doc_ranks_higher():
    dense = [_make_result("shared"), _make_result("dense_only")]
    bm25 = [_make_result("shared"), _make_result("bm25_only")]

    fused = rrf_fuse(dense, bm25)

    assert fused[0].chunk_id == "shared"


def test_rrf_respects_top_n():
    dense = [_make_result(f"d{i}") for i in range(10)]
    bm25 = [_make_result(f"b{i}") for i in range(10)]

    fused = rrf_fuse(dense, bm25, top_n=5)

    assert len(fused) == 5


def test_rrf_empty_inputs():
    assert rrf_fuse([], []) == []
    