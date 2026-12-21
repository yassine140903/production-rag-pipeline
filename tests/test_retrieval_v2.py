"""Retrieval v2 (M4b): chunk splitting (D42), D40 ordering, weighted RRF, knob wiring. No network, no models."""
import pytest

from models.parsed_article import ParsedArticle
from models.retrieval import RetrievalResult
from pipelines.ingestion.chunker import chunk_articles
from pipelines.query.rrf_fusion import rrf_fuse
from pipelines.retrieval_v2.chunking import chunk_articles_v2, split_text
from pipelines.retrieval_v2.context import rank_parents
from pipelines.retrieval_v2.fusion import weighted_rrf
from pipelines.retrieval_v2.index import require_v2_name
from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2
from pipelines.retrieval_v2.synonyms import expand_query, load_pairs

count = lambda t: len(t.split())  # one word = one token in these tests


def res(cid, article=1, parent="p1", score=0.0, text="t"):
    return RetrievalResult(chunk_id=cid, parent_id=parent, article_number=article, chapter="c",
                           citation=f"GDPR Article {article}", text=text, score=score)


# ---- D42 chunking -------------------------------------------------------------------------------
DEFS = ("For the purposes of this Regulation: (1) ‘alpha’ means one two three; (2) ‘beta’ means four five six; "
        "(3) ‘gamma’ means seven eight nine. (4) ‘delta’ means ten eleven twelve")
POINTS = ("2.   Processing is lawful if: (a) the subject agreed to it; (b) it is needed for a contract, "
          "see point (b) of Article 6(1); (c) the law requires it. (d) a task in the public interest is carried out")


def test_definitions_split_one_per_definition_even_after_a_full_stop():
    pieces, fallback = split_text(DEFS, 8, count)
    assert [l for l, _ in pieces] == ["Definition (1)", "Definition (2)", "Definition (3)", "Definition (4)"]
    assert pieces[0][1].startswith("(1) ‘alpha’") and pieces[3][1].endswith("twelve") and fallback == 0


def test_points_get_the_lead_in_and_ignore_references_that_look_like_points():
    pieces, _ = split_text(POINTS, 14, count)
    assert [l for l, _ in pieces] == ["Point (a)", "Point (b)", "Point (c)", "Point (d)"]
    assert pieces[0][1].startswith("2.   Processing is lawful if: (a) the subject agreed")
    assert "point (b) of Article 6(1)" in pieces[1][1]          # the reference stays inside point (b)


def test_lead_in_dropped_when_it_does_not_fit_and_long_points_fall_back_to_sentences():
    pieces, _ = split_text(POINTS, 6, count)
    assert pieces[0][1].startswith("(a) the subject")           # lead-in + point too long -> point alone
    long = "Lead: (a) " + "one two three four five. six seven eight nine ten. " + "x y z; (b) short"
    pieces, fallback = split_text(long, 7, count)
    assert fallback >= 1 and all(count(p) <= 7 for _, p in pieces)
    text = "word " * 30
    pieces, fallback = split_text(text.strip(), 10, count)      # no structure: sentences, then words
    assert fallback == len(pieces) and all(count(p) <= 10 for _, p in pieces)


def test_chunks_that_fit_are_v1s_unchanged_and_parents_are_identical():
    arts = [ParsedArticle(chapter="C1", article_number=4, article_title="Definitions", paragraphs=[DEFS]),
            ParsedArticle(chapter="C1", article_number=5, article_title="Short", paragraphs=["1.   Short text.", "2.   More."])]
    v1 = chunk_articles(arts)
    v2, report = chunk_articles_v2(arts, 20, count)
    assert [c.chunk_id for c in v2 if c.parent_id is None] == [c.chunk_id for c in v1 if c.parent_id is None]
    short_v1 = {c.chunk_id for c in v1 if c.article == 5 and c.parent_id}
    assert short_v1 == {c.chunk_id for c in v2 if c.article == 5 and c.parent_id}
    split = [c for c in v2 if c.article == 4 and c.parent_id]
    assert len(split) == 4 and all(c.paragraph == 1 and c.parent_id for c in split)
    assert report.over_limit == [(4, 1, count(DEFS))] and report.articles == [4] and report.total_children == 3
    assert len({c.chunk_id for c in v2}) == len(v2)


# ---- D40 ------------------------------------------------------------------------------------------
def test_d40_three_chunks_at_ranks_2_3_4_beat_one_chunk_at_rank_1():
    ranked = [res("a1", 10, "A"), res("b1", 20, "B"), res("b2", 20, "B"), res("b3", 20, "B")]
    order = [pid for pid, _, _ in rank_parents(ranked)]
    assert order == ["B", "A"]                                   # 1/2 + 1/3 + 1/4 = 1.083 > 1
    assert rank_parents(ranked)[0][1] == pytest.approx(1 / 2 + 1 / 3 + 1 / 4)


def test_d40_cap_ties_and_parent_documents():
    ranked = [res(f"c{i}", i, f"P{i}") for i in range(1, 8)]
    assert [p for p, _, _ in rank_parents(ranked)] == ["P1", "P2", "P3", "P4", "P5"]
    assert len(rank_parents(ranked, max_parents=3)) == 3
    parent_doc = res("PARENT", 9, parent=None)                   # a parent hit counts for itself and its children
    child = res("kid", 9, parent="PARENT")
    assert rank_parents([parent_doc, child])[0][1] == pytest.approx(1.5)


# ---- weighted RRF -----------------------------------------------------------------------------------
def test_weight_one_equals_v1_rrf_and_weight_moves_bm25_up():
    dense = [res("a"), res("b"), res("c")]
    bm25 = [res("c"), res("d"), res("a")]
    v1 = rrf_fuse(dense, bm25, k=60, top_n=20)
    mine = weighted_rrf(dense, bm25, k=60, bm25_weight=1.0, top_n=20)
    assert [(r.chunk_id, round(r.score, 12)) for r in mine] == [(r.chunk_id, round(r.score, 12)) for r in v1]
    heavy = weighted_rrf(dense, bm25, k=60, bm25_weight=3.0, top_n=20)
    assert heavy[0].chunk_id == "c"
    assert heavy[0].score == pytest.approx(3 / 61 + 1 / 63)
    assert len(weighted_rrf(dense, bm25, top_n=2)) == 2


def test_k_changes_the_scores():
    dense, bm25 = [res("a")], [res("a")]
    assert weighted_rrf(dense, bm25, k=10)[0].score == pytest.approx(2 / 11)


# ---- knob wiring ---------------------------------------------------------------------------------------
class FakeRetriever:
    def __init__(self, hits):
        self.hits, self.top_k, self.queries = hits, None, []

    def retrieve(self, query, article_filter=None):
        self.queries.append((query, self.top_k, article_filter))
        return self.hits[: self.top_k]


class FakeModel:
    def __init__(self, scores):
        self.scores, self.calls = scores, 0

    def predict(self, pairs):
        self.calls += 1
        return [self.scores[text] for _, text in pairs]


class FakeReranker:
    def __init__(self, scores):
        self.model = FakeModel(scores)


def make(config=RetrievalConfig(), pairs=None):
    dense = FakeRetriever([res(f"d{i}", 1, f"P{i}", text=f"d{i}") for i in range(1, 9)])
    bm25 = FakeRetriever([res(f"b{i}", 2, f"Q{i}", text=f"b{i}") for i in range(1, 9)])
    scores = {f"d{i}": -float(i) for i in range(1, 9)} | {f"b{i}": 10.0 - i for i in range(1, 9)}
    return RetrievalV2(dense, bm25, FakeReranker(scores), config, pairs), dense, bm25


def test_pool_sets_retriever_depth_and_candidate_count():
    r, dense, bm25 = make(RetrievalConfig(rerank_pool=4, final_n=3))
    out = r.retrieve("question")
    assert dense.queries[0][1] == 4 and bm25.queries[0][1] == 4
    assert len(out.fused) == 4 and len(out.ranked) == 3


def test_rerank_off_keeps_rrf_order_and_never_calls_the_model():
    r, _, _ = make(RetrievalConfig(rerank_pool=6, rerank=False, final_n=3))
    out = r.retrieve("question")
    assert [c.chunk_id for c in out.ranked] == [c.chunk_id for c in out.fused[:3]]
    assert r.reranker.model.calls == 0
    on, _, _ = make(RetrievalConfig(rerank_pool=6, rerank=True, final_n=3))
    assert [c.chunk_id for c in on.retrieve("question").ranked] == ["b1", "b2", "b3"]   # reranker scores reorder


def test_bm25_weight_and_k_reach_the_fusion():
    low, _, _ = make(RetrievalConfig(rerank_pool=4, rerank=False, bm25_weight=1.0))
    high, _, _ = make(RetrievalConfig(rerank_pool=4, rerank=False, bm25_weight=5.0))
    assert low.retrieve("q").fused[0].chunk_id == "d1"                  # tie on score, dense listed first
    assert high.retrieve("q").fused[0].chunk_id == "b1"
    k10, _, _ = make(RetrievalConfig(rerank_pool=4, rerank=False, rrf_k=10))
    assert k10.retrieve("q").fused[0].score == pytest.approx(1 / 11)


def test_synonyms_expand_only_the_bm25_query_and_only_when_on(tmp_path):
    f = tmp_path / "syn.txt"
    f.write_text("# comment\nsacked = dismissal, termination  # inline\nboss = employer\n", encoding="utf-8")
    pairs = load_pairs(f)
    assert pairs == [("sacked", "dismissal termination"), ("boss", "employer")]
    assert expand_query("My boss sacked me", pairs) == "My boss sacked me dismissal termination employer"
    assert expand_query("nothing here", pairs) == "nothing here"
    r, dense, bm25 = make(RetrievalConfig(synonyms=True), pairs)
    r.retrieve("boss problem")
    assert dense.queries[0][0] == "boss problem" and bm25.queries[0][0] == "boss problem employer"
    r, dense, bm25 = make(RetrievalConfig(synonyms=False), pairs)
    r.retrieve("boss problem")
    assert bm25.queries[0][0] == "boss problem"


def test_article_filter_and_caches_are_shared_across_configs():
    r, dense, bm25 = make(RetrievalConfig(rerank_pool=4))
    r.retrieve("What does Article 15 say?")
    assert bm25.queries[0][2] == 15
    r2 = r.with_config(RetrievalConfig(rerank_pool=4, max_parents=2))
    out = r2.retrieve("What does Article 15 say?")
    assert len(dense.queries) == 1 and len(bm25.queries) == 1 and r.reranker.model.calls == 1   # all reused
    assert len(out.parents) == 2


def test_top5_articles_and_context_articles():
    r, _, _ = make(RetrievalConfig(rerank_pool=8, final_n=8))
    out = r.retrieve("q")
    assert out.top5_articles() == [2, 1]
    assert out.context_articles()[0] == 2 and len(out.context_articles()) == 5


def test_v2_names_only():
    assert require_v2_name("gdpr_chunks_v2") == "gdpr_chunks_v2"
    with pytest.raises(ValueError, match="v1 index stays untouched"):
        require_v2_name("gdpr_chunks")


def test_synonym_draft_file_loads():
    from pathlib import Path
    pairs = load_pairs(Path("config/synonyms_draft.txt"))
    assert 20 <= len(pairs) <= 30 and all(lay and gdpr for lay, gdpr in pairs)


def test_keep_rule_needs_two_more_articles():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("tune", pathlib.Path("scripts/tune_retrieval_v2.py"))
    tune = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tune)
    cur = {"found_context": 10, "recall5": 0.4}
    one_more = ("a", {}, {"found_context": 11, "recall5": 0.9})
    two_more = ("b", {}, {"found_context": 12, "recall5": 0.4})
    three_more = ("c", {}, {"found_context": 13, "recall5": 0.4})
    assert tune.choose(cur, [one_more])[0] is None
    assert tune.choose(cur, [one_more, two_more])[0] == "b"
    assert tune.choose(cur, [two_more, three_more])[0] == "c"
