from unittest.mock import MagicMock
from pipelines.query.context_assembly import ContextAssembler
from models.retrieval import RetrievalResult


def _make_result(chunk_id, parent_id, article, score):
    return RetrievalResult(
        chunk_id=chunk_id, parent_id=parent_id,
        article_number=article, chapter=f"Chapter {article}",
        citation=f"Article {article}", text=f"Paragraph text {chunk_id}",
        score=score,
    )


def test_aggregation_scoring_groups_by_parent():
    mock_es = MagicMock()
    mock_es.mget.return_value = {
        "docs": [
            {"_id": "p1", "found": True, "_source": {"text": "Full article 17 text"}},
            {"_id": "p2", "found": True, "_source": {"text": "Full article 5 text"}},
        ]
    }

    results = [
        _make_result("c1", "p1", 17, 0.8),
        _make_result("c2", "p1", 17, 0.7),
        _make_result("c3", "p2", 5, 0.9),
    ]

    assembler = ContextAssembler(es_client=mock_es, max_parents=5)
    context = assembler.assemble(results)

    # p1 aggregate = 0.8 + 0.7 = 1.5 > p2 = 0.9, so p1 comes first
    assert context.index("Article 17") < context.index("Article 5")


def test_max_parents_cap():
    mock_es = MagicMock()
    mock_es.mget.return_value = {
        "docs": [{"_id": f"p{i}", "found": True,
                  "_source": {"text": f"Text {i}"}} for i in range(5)]
    }

    results = [_make_result(f"c{i}", f"p{i}", i, 0.5) for i in range(5)]

    assembler = ContextAssembler(es_client=mock_es, max_parents=3)
    context = assembler.assemble(results)

    assert context.count("[Source:") == 3


def test_empty_results():
    mock_es = MagicMock()
    assembler = ContextAssembler(es_client=mock_es)
    assert assembler.assemble([]) == ""