"""D62: serving Better retrieval, the v2 index setup, and the agent without its index. LLMs, models and stores are
mocked; no network, no services."""
import importlib
from types import SimpleNamespace

import elasticsearch
import json
import re
import shutil
import subprocess

import pytest
from elastic_transport import ApiResponseMeta, HttpHeaders
from fastapi import FastAPI
from fastapi.testclient import TestClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from api.agent import agent_router
from core.llm import DailyLimitReached
from models.retrieval import RetrievalResult
from pipelines.agent import serve
from pipelines.evaluation.v1_runner import ABSTENTION, writer_messages
from pipelines.query.better_retrieval import BetterRetrievalPipeline
from pipelines.query.serving import served_system
from pipelines.retrieval_v2 import setup
from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2


def hit(chunk_id, article, citation, text="text"):
    return RetrievalResult(chunk_id=chunk_id, parent_id=f"P{article}", article_number=article, chapter="C",
                           citation=citation, text=text, score=0.0)


HITS = [hit("a", 17, "GDPR Article 17, Paragraph 1"), hit("b", 84, "GDPR Article 84, Expansion (question 1)")]


class Retriever:
    def __init__(self, hits):
        self.hits, self.calls, self.top_k, self.include_expansions = hits, 0, 0, False

    def retrieve(self, query, article_filter=None):
        self.calls += 1
        return list(self.hits)


class ES:
    def mget(self, index, ids):
        return {"docs": [{"_id": i, "found": True, "_source": {"text": f"article {i}"}} for i in ids]}


def fake_v2(hits=HITS):
    reranker = SimpleNamespace(model=SimpleNamespace(predict=lambda pairs: [1.0 - i for i in range(len(pairs))]))
    return RetrievalV2(Retriever(hits), Retriever(hits), reranker, RetrievalConfig(expansions=True),
                       es_client=ES(), index="x_v2")


def llm_reply(text):
    return SimpleNamespace(text=text, model_error=None, finish_reason="stop")


def better(write, hits=HITS):
    base = fake_v2(hits)
    return BetterRetrievalPipeline(factory=lambda: base, write_llm=write), base


# ---------------------------------------------------------------------------------------- the setting

@pytest.mark.parametrize("value,system", [(None, "better_retrieval"), ("", "better_retrieval"),
                                          ("better_retrieval", "better_retrieval"), (" baseline ", "baseline")])
def test_served_system(value, system):
    assert served_system(value) == system


def test_an_unknown_system_is_refused_with_the_known_values():
    with pytest.raises(ValueError, match="QUERY_SYSTEM='b2'.*better_retrieval, baseline"):
        served_system("b2")


# ---------------------------------------------------------------------------------------- Better retrieval

def test_run_writes_from_the_v2_context_with_v1s_prompt():
    seen = []
    pipe, _ = better(lambda messages: seen.append(messages) or llm_reply("Yes."))
    out = pipe.run("May I?")
    assert seen == [writer_messages("May I?", out["context"])] and out["answer"] == "Yes."
    assert "[Source: GDPR Article 17, Paragraph 1 | Chapter: C]" in out["context"]
    # an expansion hit is reported as its article
    assert out["sources"] == [{"citation": "GDPR Article 17, Paragraph 1", "article": 17},
                              {"citation": "GDPR Article 84", "article": 84}]
    assert set(out["timings"]) == {"retrieval", "generation"} and out["top_reranker_score"] == 1.0


def test_no_results_means_abstention_without_a_writer_call():
    pipe, _ = better(lambda messages: pytest.fail("writer called"), hits=[])
    assert pipe.run("q")["answer"] == ABSTENTION


def test_an_empty_writer_reply_is_an_error():
    pipe, _ = better(lambda messages: llm_reply("  "))
    with pytest.raises(RuntimeError, match="no text"):
        pipe.run("q")


def test_every_request_searches_again():
    pipe, base = better(lambda messages: llm_reply("ok"))
    pipe.run("q"), pipe.run("q")
    assert base.dense.calls == 2 and base.bm25.calls == 2


# ---------------------------------------------------------------------------------------- the API

@pytest.fixture
def app_module(monkeypatch):
    monkeypatch.delenv("QUERY_SYSTEM", raising=False)
    import api.app
    return importlib.reload(api.app)


def stub(answer, name):
    return SimpleNamespace(run=lambda q: {"answer": answer, "sources": [], "timings": {}, "context": "c",
                                          "top_fusion_score": 0.1, "top_reranker_score": 1.0}, name=name)


def test_query_serves_better_retrieval_by_default(app_module, monkeypatch):
    monkeypatch.setattr(app_module, "better_retrieval", stub("B", "b"))
    body = TestClient(app_module.app).post("/query", json={"question": "q"}).json()
    assert body == {"answer": "B", "sources": [], "system": "better_retrieval",
                    "type": "answer", "cited_articles": []}


def test_query_can_serve_the_baseline(app_module, monkeypatch):
    monkeypatch.setattr(app_module, "SYSTEM", "baseline")
    monkeypatch.setattr(app_module, "baseline_pipeline", lambda: stub("A", "a"))
    body = TestClient(app_module.app).post("/query", json={"question": "q"}).json()
    assert body == {"answer": "A", "sources": [], "system": "baseline", "type": "answer", "cited_articles": []}


def test_eval_run_evaluates_and_names_the_served_system(app_module, monkeypatch):
    served, seen = stub("B", "b"), []
    result = SimpleNamespace(num_samples=1, aggregate_retrieval={}, aggregate_generation={}, duration_seconds=0)
    monkeypatch.setattr(app_module, "better_retrieval", served)
    monkeypatch.setattr(app_module, "run_eval_and_update_metrics", lambda p: seen.append(p) or result)
    body = TestClient(app_module.app).post("/eval/run").json()
    assert body["system"] == "better_retrieval" and seen == [served]


def test_the_eval_runner_reads_the_gold_set(monkeypatch):
    from api import eval_runner
    seen = []

    class Harness:
        def __init__(self, **kwargs):
            pass

        def run(self, dataset, tier):
            seen.append((len(dataset.gold_samples()), tier))
            return SimpleNamespace(aggregate_retrieval={"recall_at_k": 0, "mrr": 0, "ndcg_at_k": 0},
                                   aggregate_generation=None)

    monkeypatch.setattr(eval_runner, "EvalHarness", Harness)
    eval_runner.run_eval_and_update_metrics(stub("B", "b"))
    assert seen == [(35, "gold")]


def test_an_unknown_system_stops_startup(monkeypatch):
    import api.app
    monkeypatch.setenv("QUERY_SYSTEM", "nope")
    with pytest.raises(ValueError, match="not a known system"):
        importlib.reload(api.app)
    monkeypatch.delenv("QUERY_SYSTEM")
    importlib.reload(api.app)


def test_the_agents_fallback_is_better_retrieval_even_when_the_baseline_is_served(app_module, monkeypatch):
    monkeypatch.setattr(app_module, "SYSTEM", "baseline")
    monkeypatch.setattr(app_module, "better_retrieval", stub("from B", "b"))
    assert app_module.agent_service.fallback("q") == "from B"


# ---------------------------------------------------------------------------------------- the agent without an index

def api_error(cls):
    meta = ApiResponseMeta(status=404, http_version="1.1", headers=HttpHeaders(), duration=0, node=None)
    return cls("index_not_found_exception", meta=meta, body={})


@pytest.mark.parametrize("error", [
    UnexpectedResponse(404, "Not Found", b"Collection doesn't exist", None),
    ResponseHandlingException(OSError("refused")),
    api_error(elasticsearch.NotFoundError),
    elasticsearch.ConnectionError("refused"),
])
def test_agent_without_a_search_index_is_503(tmp_path, error):
    def ranked(query):
        raise error

    service = serve.AgentService(fallback=lambda q: pytest.fail("fallback called"),
                                 search_factory=lambda: SimpleNamespace(ranked=ranked),
                                 decide_llm=lambda *a: pytest.fail("decider called"),
                                 write_llm=lambda *a: pytest.fail("writer called"), trace_dir=tmp_path)
    app = FastAPI()
    app.include_router(agent_router(service))
    r = TestClient(app).post("/agent/query", json={"question": "q"})
    assert r.status_code == 503
    assert r.json()["error"] == "The search index is not available. Try again later." and r.json()["trace_id"]


# ---------------------------------------------------------------------------------------- the setup function

class Indices:
    def __init__(self, es):
        self.es = es

    def exists(self, index):
        return self.es.docs is not None

    def delete(self, index):
        self.es.log.append(("es delete", index))
        self.es.docs = None


class FakeES:
    def __init__(self, docs, log):
        self.docs, self.log, self.indices = docs, log, Indices(self)

    def mget(self, index, ids, source):
        return {"docs": [{"found": i in self.docs} for i in ids]}


class FakeQdrant:
    def __init__(self, points):
        self.points = points

    def collection_exists(self, name):
        return self.points is not None

    def retrieve(self, collection_name, ids, **kwargs):
        return [i for i in ids if i in self.points]


def run_setup(monkeypatch, es_docs, points):
    log = []
    es, qdrant = FakeES(es_docs, log), FakeQdrant(points)
    docs = SimpleNamespace(es_ids=["p", "c", "x"], qdrant_ids=["c", "x"], chunks=["p", "c"], expansions=["x"])
    store = SimpleNamespace(client=es, count=lambda: 3, create_index=lambda: log.append(("es create",)),
                            index_chunks=lambda chunks: log.append(("es chunks", chunks)))
    monkeypatch.setattr(setup, "ESStore", lambda **kwargs: store)
    monkeypatch.setattr(setup, "QdrantStore", lambda **kwargs: SimpleNamespace(client=qdrant, count=lambda: 2))
    monkeypatch.setattr(setup, "wait_for_stores", lambda *a: None)
    monkeypatch.setattr(setup, "load_documents", lambda count: docs)
    monkeypatch.setattr(setup.embedding, "minilm_embedder", lambda: SimpleNamespace(count_tokens=len))
    bge = SimpleNamespace(name=setup.C.RETRIEVAL_V2_EMBEDDER, revision=setup.C.RETRIEVAL_V2_EMBEDDER_REVISION)
    monkeypatch.setattr(setup.embedding, "bge_small_embedder", lambda: bge)
    monkeypatch.setattr(setup, "index_expansions_es", lambda d, *a, **k: log.append(("es expansions", d)))
    monkeypatch.setattr(setup, "build_dense_collection", lambda *a: log.append(("qdrant build", a[1])))
    return setup.ensure_v2_index()["built"], log


def test_a_complete_index_is_left_alone(monkeypatch):
    assert run_setup(monkeypatch, {"p", "c", "x", "extra"}, {"c", "x"}) == ([], [])


def test_a_missing_index_is_built(monkeypatch):
    built, log = run_setup(monkeypatch, None, None)
    assert built == ["elasticsearch", "qdrant"]
    assert log == [("es create",), ("es chunks", ["p", "c"]), ("es expansions", ["x"]),
                   ("qdrant build", "gdpr_chunks_v2_bge")]


@pytest.mark.parametrize("es_docs,points,built", [({"p", "c"}, {"c", "x"}, ["elasticsearch"]),
                                                  ({"p", "c", "x"}, {"c"}, ["qdrant"])])
def test_only_the_incomplete_store_is_rebuilt(monkeypatch, es_docs, points, built):
    assert run_setup(monkeypatch, es_docs, points)[0] == built


def test_setup_refuses_v1_names():
    with pytest.raises(ValueError, match="refusing"):
        setup.ensure_v2_index("gdpr_chunks", "gdpr_chunks")


def test_the_documents_are_chunks_and_expansions_with_stable_ids():
    count = lambda text: len(text.split())
    a, b = setup.load_documents(count), setup.load_documents(count)
    assert a.es_ids == b.es_ids and len(a.expansions) == 512
    assert set(a.qdrant_ids) < set(a.es_ids) and len(a.es_ids) - len(a.qdrant_ids) == 99  # the parents


def test_waiting_for_the_stores_gives_up():
    def down():
        raise OSError("refused")

    ticks = iter([0, 1, 200])
    with pytest.raises(RuntimeError, match="did not answer within 120 s"):
        setup.wait_for_stores(SimpleNamespace(get_collections=down), None, sleep=lambda s: None,
                              clock=lambda: next(ticks))


# ---------------------------------------------------------------------------------------- /query when unavailable

def failing(error):
    def run(question):
        raise error

    return SimpleNamespace(run=run)


@pytest.mark.parametrize("system", ["better_retrieval", "baseline"])
@pytest.mark.parametrize("error", [ResponseHandlingException(OSError("refused")), elasticsearch.ConnectionError("x"),
                                   api_error(elasticsearch.NotFoundError)])
def test_query_without_the_search_stores_is_503(app_module, monkeypatch, system, error):
    monkeypatch.setattr(app_module, "SYSTEM", system)
    monkeypatch.setattr(app_module, "better_retrieval", failing(error))
    monkeypatch.setattr(app_module, "baseline_pipeline", lambda: failing(error))
    r = TestClient(app_module.app).post("/query", json={"question": "q"})
    assert r.status_code == 503
    assert r.json() == {"error": "The search index is not available. Try again later.", "retry_after_seconds": None}


def test_query_at_the_daily_limit_is_503_with_the_wait(app_module, monkeypatch):
    monkeypatch.setattr(app_module, "better_retrieval", failing(DailyLimitReached("limit", reset="1m30s")))
    r = TestClient(app_module.app).post("/query", json={"question": "q"})
    assert r.status_code == 503 and r.headers["Retry-After"] == "91"
    assert r.json()["error"] == "The model provider's daily limit is reached. Try again in 91 seconds."


def test_any_other_query_error_stays_500(app_module, monkeypatch):
    monkeypatch.setattr(app_module, "better_retrieval", failing(ValueError("boom")))
    assert TestClient(app_module.app).post("/query", json={"question": "q"}).status_code == 500


# ---------------------------------------------------------------------------------------- the test page (D64)

def answering(text, sources=()):
    return SimpleNamespace(run=lambda question: {
        "answer": text, "context": "c", "sources": list(sources), "timings": {}, "top_fusion_score": 0.0,
        "top_reranker_score": 1.0})


def test_the_page_is_served_at_the_root(app_module):
    r = TestClient(app_module.app).get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "Student project, not legal advice." in r.text
    assert not re.search(r"https?://|innerHTML|insertAdjacentHTML|document\.write", r.text)


@pytest.mark.parametrize("text,kind,cited", [
    ("Yes [Source: Article 15(3)]. See Article 99.", "answer", [15]),
    (ABSTENTION + " Article 15 is about access.", "decline", [])])
def test_query_reports_answer_or_refusal_and_cited_articles(app_module, monkeypatch, text, kind, cited):
    sources = [{"citation": "GDPR Article 15", "article": 15}]
    monkeypatch.setattr(app_module, "better_retrieval", answering(text, sources))
    body = TestClient(app_module.app).post("/query", json={"question": "q"}).json()
    assert (body["type"], body["cited_articles"], body["answer"]) == (kind, cited, text)


def test_health_names_the_query_system(app_module):
    assert TestClient(app_module.app).get("/health").json()["query_system"] == app_module.SYSTEM


def test_an_error_response_never_holds_a_key(app_module, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_made_up_for_this_test")
    monkeypatch.setattr(app_module, "better_retrieval", failing(ValueError("bad gsk_made_up_for_this_test")))
    r = TestClient(app_module.app).post("/query", json={"question": "q"})
    assert r.status_code == 500 and r.json() == {"error": "bad <hidden>"}


RENDER_JS = """
const document = {
  createTextNode: (text) => ({ tag: "#text", text }),
  createElement: (tag) => ({ tag, set textContent(t) { this.text = t; } }),
};
let out; const box = { replaceChildren: (...nodes) => { out = nodes.map((n) => [n.tag, n.text]); } };
%s
render(box, JSON.parse(process.argv[1]));
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the page's script")
@pytest.mark.parametrize("text,nodes", [
    ("<img src=x onerror=alert(1)> <b>x</b>", [["#text", "<img src=x onerror=alert(1)> <b>x</b>"]]),
    ("A **bold <i>part</i>** and 【Source: Article 5】.",
     [["#text", "A "], ["strong", "bold <i>part</i>"], ["#text", " and [Source: Article 5]."]]),
    ("2 ** 3 and a lone **", [["#text", "2 ** 3 and a lone **"]])])
def test_the_page_renders_model_text_as_text(app_module, text, nodes):
    function = re.search(r"^function render\(.*?^}$", app_module.PAGE_PATH.read_text(encoding="utf-8"), re.M | re.S)[0]
    out = subprocess.run(["node", "-e", RENDER_JS % function, json.dumps(text)], capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout
    assert json.loads(out) == nodes


SHOW_JS = """
const elements = {};
const element = (tag) => ({ tag, hidden: false, children: [], addEventListener() {}, focus() {},
  set textContent(t) { this.text = t; this.children = []; }, get textContent() { return this.text; },
  replaceChildren(...nodes) { this.children = nodes; this.text = undefined; } });
const document = {
  getElementById: (id) => (elements[id] ||= element(id)),
  createElement: element,
  createTextNode: (text) => ({ tag: "#text", text }),
  querySelectorAll: () => [],
};
const fetch = () => new Promise(() => {});
%s
show(JSON.parse(process.argv[1]), 1, process.argv[2]);
const read = (e) => e.children?.length ? e.children.map(read).join("") : e.text || "";
console.log(JSON.stringify({ text: read(elements.text), reason: read(elements.reason),
  reasonShown: !elements["refusal-block"].hidden,
  missing: elements["missing-block"].hidden ? [] : elements.missing.children.map(read) }));
"""
REFUSAL = ("I couldn't find a GDPR rule that answers this. Another law may apply, or the question may need more "
           "detail.")


def shown(app_module, body, system):
    page = app_module.PAGE_PATH.read_text(encoding="utf-8")
    script = re.search(r"<script>(.*)</script>", page, re.S)[1]
    out = subprocess.run(["node", "-e", SHOW_JS % script, json.dumps(body), system], capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout
    return json.loads(out)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the page's script")
@pytest.mark.parametrize("parts,listed", [
    (["rules on parking fines"], []),
    (["Rules on parking fines.", "how to appeal"], ["how to appeal"]),
    (["how to appeal"], ["how to appeal"])])
def test_the_page_shows_an_agent_refusal(app_module, parts, listed):
    body = {"type": "decline", "text": "rules on parking fines", "parts_not_found": parts, "cited_articles": []}
    assert shown(app_module, body, "agent") == {
        "text": REFUSAL, "reason": "rules on parking fines", "reasonShown": True, "missing": listed}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the page's script")
@pytest.mark.parametrize("body,system", [
    ({"type": "answer", "text": "Yes.", "parts_not_found": ["yes"]}, "agent"),
    ({"type": "decline", "answer": "Yes.", "parts_not_found": ["yes"], "system": "better_retrieval"}, "query")])
def test_the_page_leaves_other_replies_as_they_are(app_module, body, system):
    out = shown(app_module, body, system)
    assert out == {"text": "Yes.", "reason": "", "reasonShown": False, "missing": ["yes"]}
