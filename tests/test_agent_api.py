"""POST /agent/query (D55) with mocked LLMs and a fake search. No network, no models, no services."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.agent import MAX_CHARS, agent_router
from core import config
from core.llm import DailyLimitReached, TransportError
from pipelines.agent import serve
from tests.test_agent import POOL, Decider, Search, covered, missing, no_call, other, reply, writer

ANSWER_TEXT = "Yes [Source: Article 1(2)] and also [Source: Article 6(1)(a), Article 1]. See Article 99."


@pytest.fixture(autouse=True)
def form_v3(monkeypatch):
    """These tests describe form v3; the frozen default is v1 (D59, tests/test_agent_m6f.py)."""
    monkeypatch.setattr(config, "AGENT_FORM_VERSION", "v3")


def fallback_answer(question):
    fallback_answer.asked.append(question)
    return "v1 says so [Source: Article 5]."


def client(tmp_path, decider, w=None, fallback=fallback_answer, search=None, factory=None):
    fallback_answer.asked = []
    fake = search or Search(POOL)
    service = serve.AgentService(fallback=fallback, search_factory=factory or (lambda: fake), decide_llm=decider,
                                 write_llm=w or writer(ANSWER_TEXT), trace_dir=tmp_path)
    app = FastAPI()
    app.include_router(agent_router(service))
    return TestClient(app)


def post(c, body):
    return c.post("/agent/query", json=body)


def trace(tmp_path, trace_id):
    return json.loads((tmp_path / f"{trace_id}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,articles", [
    ("Article 34(1) and Art. 33 apply.", [34, 33]), ("Articles 5, 6 and 17(1)(a).", [5, 6, 17]),
    ("[Source: Article 7(3)] then Article\u202f21(2\u20113).", [7, 21]), ("In 2016, 4 rules applied.", [])])
def test_cited_articles(text, articles):
    assert serve.cited_articles(text) == articles
    assert serve.cited_articles(text, [articles[0]] if articles else []) == articles[:1]


def raises(error):
    def call(*args):
        raise error
    return call


def test_answer(tmp_path):
    r = post(client(tmp_path, Decider(reply("answer", parts=[covered()])), search=Search(POOL, b_articles=[6, 9])),
             {"question": "  May I?  "})
    body = r.json()
    assert r.status_code == 200
    assert {k: body[k] for k in body if k != "trace_id"} == {
        "type": "answer", "text": ANSWER_TEXT, "cited_articles": [1, 6], "parts_not_found": [],
        "models": {"decider": "m", "writer": "w", "fallback": None}, "searches": 1, "fallback": False,
        "search_queries": ["May I?"]}
    saved = trace(tmp_path, body["trace_id"])
    assert saved["request"]["question"] == "May I?" and saved["response"] == body
    assert saved["agent"]["decisions"][0]["replies"] and saved["agent"]["writer"]["context"]


def test_parts_not_found_are_reported_beside_the_answer(tmp_path):
    s = reply("search", parts=[covered(), missing("the fee")], query="fee")
    body = post(client(tmp_path, Decider(s, s, reply("answer", parts=[covered(), missing("the fee")]))),
                {"question": "q"}).json()
    assert (body["parts_not_found"], body["searches"], body["text"]) == (["the fee"], 3, ANSWER_TEXT)
    assert body["search_queries"] == ["q", "fee", "fee"]


def test_clarification_then_the_second_turn(tmp_path):
    ask = reply("ask_clarification", parts=[covered()], missing_fact="where you are", question="Where are you?")
    d, search, w = Decider(ask, reply("answer", parts=[covered()])), Search(POOL), writer(ANSWER_TEXT)
    c = client(tmp_path, d, w, search=search)
    first = post(c, {"question": "Can they?"}).json()
    assert (first["type"], first["text"], first["cited_articles"], first["models"]["writer"]) == \
        ("clarification", "Where are you?", [], None)
    second = post(c, {"question": "Can they?",
                      "clarification": {"question": first["text"], "reply": "In France."}}).json()
    assert second["type"] == "answer" and search.queries[1] == "Can they? Where are you? In France."
    assert "ask_clarification" not in d.calls[1][1] and "You asked the user: Where are you?" in d.calls[1][0][1]["content"]
    assert trace(tmp_path, second["trace_id"])["turn"] == 2


def test_decline_and_writer_abstention(tmp_path):
    body = post(client(tmp_path, Decider(reply("decline", parts=[other()], reason="National law."))), {"question": "q"}).json()
    assert (body["type"], body["text"], body["fallback"]) == ("decline", "National law.", False)
    w = writer("I cannot answer this based on the available context.")
    body = post(client(tmp_path, Decider(reply("answer", parts=[covered()])), w), {"question": "q"}).json()
    assert (body["type"], body["cited_articles"]) == ("decline", [])


@pytest.mark.parametrize("decider,w", [
    (Decider(no_call("?"), no_call("?")), None),
    (Decider(reply("answer", parts=[covered()])), writer("  "))])
def test_an_invalid_result_is_answered_by_v1(tmp_path, decider, w):
    body = post(client(tmp_path, decider, w), {"question": "May I?"}).json()
    assert (body["type"], body["fallback"], body["cited_articles"]) == ("answer", True, [5])
    assert body["models"]["fallback"] == serve.FALLBACK_MODEL and fallback_answer.asked == ["May I?"]


def test_the_fallback_gets_the_whole_second_turn(tmp_path):
    body = {"question": "Can they?", "clarification": {"question": "Where?", "reply": "France."}}
    post(client(tmp_path, Decider(no_call(), no_call())), body)
    assert fallback_answer.asked == ["Can they? Where? France."]


def test_a_failing_fallback_is_503(tmp_path):
    r = post(client(tmp_path, Decider(no_call(), no_call()), fallback=raises(RuntimeError("boom"))), {"question": "q"})
    assert r.status_code == 503 and "boom" not in r.text and "boom" in trace(tmp_path, r.json()["trace_id"])["fallback_error"]


@pytest.mark.parametrize("error,seconds", [
    (DailyLimitReached("Daily limit", reset="2m59.5s"), 180), (DailyLimitReached("Daily limit", reset="864"), 865),
    (DailyLimitReached("Daily limit"), None), (TransportError("429", status=429), None),
    (TransportError("timeout"), None)])
def test_limit_reached_is_503_and_nothing_falls_back(tmp_path, error, seconds):
    r = post(client(tmp_path, raises(error)), {"question": "q"})
    body = r.json()
    assert r.status_code == 503 and body["retry_after_seconds"] == seconds
    assert r.headers.get("retry-after") == (None if seconds is None else str(seconds))
    assert "Try again" in body["error"] and fallback_answer.asked == []
    assert trace(tmp_path, body["trace_id"])["error"].startswith(type(error).__name__)


def test_the_writers_limit_is_503_too(tmp_path):
    r = post(client(tmp_path, Decider(reply("answer", parts=[covered()])), raises(DailyLimitReached("d", reset="5"))),
             {"question": "q"})
    assert r.status_code == 503 and r.json()["retry_after_seconds"] == 6


def test_retrieval_unavailable_is_503(tmp_path):
    r = post(client(tmp_path, Decider(), factory=raises(ConnectionError("es down"))), {"question": "q"})
    assert r.status_code == 503 and "es down" not in r.text


def test_an_unexpected_error_is_500_without_details(tmp_path):
    r = post(client(tmp_path, raises(KeyError("secret detail"))), {"question": "q"})
    assert r.status_code == 500 and "secret" not in r.text


@pytest.mark.parametrize("body", [
    {}, {"question": ""}, {"question": "   "}, {"question": "x" * (MAX_CHARS + 1)}, {"question": 5},
    {"question": "q", "clarification": {"question": "a"}}, {"question": "q", "clarification": {"question": "a", "reply": " "}},
    {"question": "q", "clarification": {"question": "a", "reply": "x" * (MAX_CHARS + 1)}},
    {"question": "q", "clarifications": {"question": "a", "reply": "b"}}])
def test_bad_input_is_refused_before_any_call(tmp_path, body):
    d = Decider()
    assert post(client(tmp_path, d), body).status_code == 422
    assert d.calls == [] and list(tmp_path.iterdir()) == []
