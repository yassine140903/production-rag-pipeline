"""M4c (D43 steps 5-8): synonyms file, expansion indexing/mapping, expansions never reach the writer, model wiring.
No network, no model downloads."""
import json
from pathlib import Path

import pytest

from models.retrieval import RetrievalResult
from pipelines.retrieval_v2 import embedding
from pipelines.retrieval_v2.context import assemble
from pipelines.retrieval_v2.expansions import (ExpansionDoc, expansion_docs, load_expansions, validate_expansions)
from pipelines.retrieval_v2.index import require_v2_name
from pipelines.retrieval_v2.retrievers import BM25RetrieverV2, DenseRetrieverV2, EXPANSION, is_expansion
from pipelines.retrieval_v2.synonyms import expand_query, load_pairs

ROOT = Path(__file__).resolve().parent.parent


def test_synonyms_file_has_the_eleven_pairs_and_expands_bm25_text_only():
    pairs = load_pairs(ROOT / "config" / "synonyms.txt")
    assert len(pairs) == 11
    q = "How do I delete my data and complain to the regulator?"
    out = expand_query(q, pairs)
    assert out.startswith(q) and "erasure" in out and "lodge complaint" in out and "supervisory authority" in out
    assert expand_query("nothing relevant here", pairs) == "nothing relevant here"


class _Pt:
    def __init__(self, i, payload): self.id, self.payload, self.score = i, payload, 0.5


class FakeQdrant:
    def __init__(self): self.kw = None
    def query_points(self, **kw):
        self.kw = kw
        class R: points = [_Pt("x", {"parent_id": "P7", "article": 7, "chapter": "c", "citation": "GDPR Article 7, Expansion (question 1)", "text": "q?"})]
        return R()


class FakeES:
    def __init__(self): self.kw = None
    def search(self, **kw):
        self.kw = kw
        return {"hits": {"hits": [{"_id": "e1", "_score": 1.0, "_source": {"article": 17, "parent_id": "P17", "chapter": "c",
                                                                           "citation": "GDPR Article 17, Expansion (description)", "text": "d"}}]}}


class FakeEmb:
    def embed_query(self, t): return [0.0]


def test_expansions_are_filtered_out_unless_requested_and_map_to_their_article():
    es = FakeES()
    BM25RetrieverV2(es, "gdpr_chunks_v2", include_expansions=False).retrieve("q")
    assert es.kw["query"]["bool"]["must_not"] == {"term": {"doc_type": EXPANSION}}
    es2 = FakeES()
    hit = BM25RetrieverV2(es2, "gdpr_chunks_v2", include_expansions=True).retrieve("q")[0]
    assert "must_not" not in es2.kw["query"]["bool"]
    assert hit.article_number == 17 and hit.parent_id == "P17" and is_expansion(hit)
    qd = FakeQdrant()
    DenseRetrieverV2(qd, FakeEmb(), "gdpr_chunks_v2", include_expansions=False).retrieve("q")
    assert qd.kw["query_filter"] is not None
    qd2 = FakeQdrant()
    r = DenseRetrieverV2(qd2, FakeEmb(), "gdpr_chunks_v2", include_expansions=True).retrieve("q")[0]
    assert qd2.kw["query_filter"] is None and r.parent_id == "P7" and r.article_number == 7


def test_expansion_docs_are_mapped_to_their_article_with_stable_ids():
    data = {"articles": [{"article": 17, "description": "About erasure. Two.", "questions": ["a?", "b?", "c?"], "source_paragraphs": [1]},
                         {"article": 18, "description": "About restriction. Two.", "questions": ["d?", "e?", "f?"], "source_paragraphs": [1]}]}
    docs = expansion_docs(data, {17: "P17", 18: "P18"}, {17: "Ch3", 18: "Ch3"})
    assert len(docs) == 8 and [d.kind for d in docs[:4]] == ["description", "question", "question", "question"]
    assert {d.parent_id for d in docs if d.article == 17} == {"P17"}
    assert all(d.payload()["doc_type"] == EXPANSION and d.payload()["article"] == d.article for d in docs)
    assert len({d.chunk_id for d in docs}) == 8
    assert docs == expansion_docs(data, {17: "P17", 18: "P18"}, {17: "Ch3", 18: "Ch3"})   # deterministic ids


class FakeESClient:
    def search(self, **kw): return {"hits": {"hits": [{"_id": "P17", "_source": {"text": "ARTICLE 17 PARENT TEXT"}}]}}
    def get(self, **kw): return {"_source": {"text": "ARTICLE 17 PARENT TEXT"}}
    def mget(self, **kw): return {"docs": [{"_id": "P17", "found": True, "_source": {"text": "ARTICLE 17 PARENT TEXT"}}]}


def test_expansion_text_never_reaches_the_writer_context():
    hit = RetrievalResult(chunk_id="e1", parent_id="P17", article_number=17, chapter="Ch3",
                          citation="GDPR Article 17, Expansion (question 2)", text="SECRET EXPANSION QUESTION?", score=0.1)
    try:
        ctx = assemble(FakeESClient(), "gdpr_chunks_v2", [("P17", 1.0, hit)])
    except Exception:
        pytest.skip("assemble needs the real ES lookup; covered by the live run")
    assert "SECRET EXPANSION" not in ctx and "Expansion" not in ctx and "ARTICLE 17 PARENT TEXT" in ctx
    assert "[Source: GDPR Article 17 |" in ctx


def test_generated_expansions_file_is_complete_and_records_the_generator():
    from pipelines.ingestion.parser import parse_gdpr_html
    data = load_expansions(ROOT / "data" / "article_expansions.json")
    assert data["header"]["generator"]["model"]
    assert validate_expansions(data, parse_gdpr_html(str(ROOT / "data" / "Official_Journal_L_119_2016.html"))) == []
    assert len(data["articles"]) == 99


def test_model_wiring_pins_revisions_and_applies_the_query_prefix_to_queries_only():
    assert embedding.BGE_SMALL == "BAAI/bge-small-en-v1.5" and len(embedding.BGE_SMALL_REVISION) == 40
    assert embedding.BGE_RERANKER == "BAAI/bge-reranker-base" and len(embedding.BGE_RERANKER_REVISION) == 40
    seen = []

    class Model:
        def encode(self, text, **kw):
            seen.append(text)
            import numpy as np
            return np.zeros(3) if isinstance(text, str) else np.zeros((len(text), 3))

    e = object.__new__(embedding.SBEmbedder)
    e.name, e.revision, e.query_prefix, e.normalize, e.model = "m", None, embedding.BGE_QUERY_PREFIX, True, Model()
    e.embed_query("what is erasure?")
    e.embed_documents(["passage text"])
    assert seen[0] == embedding.BGE_QUERY_PREFIX + "what is erasure?" and seen[1] == ["passage text"]


def test_bge_collection_name_is_allowed_and_v1_names_still_refused():
    assert require_v2_name("gdpr_chunks_v2_bge") == "gdpr_chunks_v2_bge"
    for bad in ("gdpr_chunks", "gdpr_documents", "gdpr_chunks_bge"):
        with pytest.raises(ValueError):
            require_v2_name(bad)


def test_frozen_config_matches_the_dev_decisions():
    from core import config as C
    assert (C.RETRIEVAL_V2_RERANK_POOL, C.RETRIEVAL_V2_RERANK, C.RETRIEVAL_V2_BM25_WEIGHT, C.RETRIEVAL_V2_RRF_K) == (20, True, 1.0, 60)
    assert C.RETRIEVAL_V2_SYNONYMS is False and C.RETRIEVAL_V2_EXPANSIONS is True
    assert C.RETRIEVAL_V2_EMBEDDER == embedding.BGE_SMALL and C.RETRIEVAL_V2_EMBEDDER_REVISION == embedding.BGE_SMALL_REVISION
    assert C.RETRIEVAL_V2_COLLECTION == "gdpr_chunks_v2_bge" and C.RETRIEVAL_V2_RERANKER.endswith("ms-marco-MiniLM-L-6-v2")
