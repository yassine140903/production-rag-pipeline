"""M6f: the article repair and the v1 form behind the version switch. No network."""
from types import SimpleNamespace

import pytest

from core.llm import LLMResult, ToolCall, Usage
from pipelines.agent import loop
from pipelines.agent.tools import tool_schemas
from pipelines.agent.validator import validate

SHOWN = [SimpleNamespace(article_number=n) for n in (3, 17, 37)]


def reply(tool, **args):
    return LLMResult(text=None, tool_calls=[ToolCall("1", tool, "{}", args)], raw={}, usage=Usage(), latency_s=0.0,
                     cache_hit=False, provider="x", model="x")


def covered(article):
    return reply("answer", missing_fact="none", parts=[{"need": "n", "label": "covered", "article": article}])


@pytest.mark.parametrize("text", [
    "Article 37 paragraph 1", "37.1", "37(1)", "Art. 37", "Art 37(1)(a)", "GDPR Article 37, Paragraph 1", "37.1.",
    "Article 37, Paragraph 1, Point (a)", "Article 37 paragraphs 1 and 4", "Article 37(1) and Article 37(4)",
    "Article 37 of the GDPR", "37", 37.1])
def test_one_article_is_read(text):
    check = validate(covered(text), 1, 2, SHOWN)
    assert check.ok and check.parts[0]["article"] == 37
    assert [r["after"] for r in check.repairs] == [37]  # every repair is logged


@pytest.mark.parametrize("text", ["Article 37 and Article 17", "37, 17", "Articles 3 and 17", "3(2)/17", "Recital 37",
                                  "Article 37 paragraph 1, 17", "Article 370", ""])
def test_two_articles_or_no_article_stay_an_error(text):
    check = validate(covered(text), 1, 2, SHOWN)
    assert not check.form_ok and not check.ok


def test_repaired_article_must_still_be_shown():
    check = validate(covered("Article 12 paragraph 3"), 1, 2, SHOWN)
    assert not check.ok and "was not shown" in check.errors[0]


def test_v1_schema_is_the_strict_pass_1_schema():
    tools = {t["function"]["name"]: t["function"]["parameters"] for t in tool_schemas(1, "v1")}
    assert list(tools) == ["search", "ask_clarification", "decline", "answer"]  # search offered at every step
    assert {n: p["required"] for n, p in tools.items()} == {
        "search": ["parts", "query"], "ask_clarification": ["parts", "question"], "decline": ["parts", "reason"],
        "answer": ["parts"]}
    parts = tools["answer"]["properties"]["parts"]
    assert parts["type"] == "array" and parts["items"]["required"] == ["need", "label"]
    assert parts["items"]["properties"]["label"]["enum"] == ["covered", "not_found", "user_must_say", "other_law"]
    assert "missing_fact" not in str(tools)
    assert "user_must_say" not in str(tool_schemas(1)) and "user_must_say" not in str(tool_schemas(2, "v1"))


def test_python_stays_lenient_for_v1():
    check = validate(reply("answer", parts=[{"need": "n", "label": "Covered", "article": "Art. 37"}]), 1, 2, SHOWN,
                     version="v1")
    assert check.ok and check.parts[0]["article"] == 37


def test_v1_user_must_say_asks():
    parts = [{"need": "where you live", "label": "user_must_say"}, {"need": "n", "label": "not_found"}]
    check = validate(reply("ask_clarification", parts=parts), 1, 2, SHOWN, version="v1")
    assert check.ok and check.implied == "ask_clarification" and check.missing_fact is None
    assert check.text == "Could you tell me this: where you live?"
    assert not validate(reply("ask_clarification", parts=parts), 1, 2, SHOWN).form_ok  # not a v3 label


def test_prompt_follows_version():
    system = loop.build_messages(1, "q", None, [], 2, version="v1")[0]["content"]
    assert "user_must_say" in system and "missing_fact" not in system
    assert loop.prompt_sha256(1, "v1") != loop.prompt_sha256(1) == loop.prompt_sha256(1, "v3")


def test_frozen_version_is_v1_in_the_loop_and_the_endpoint(tmp_path):
    from core import config
    from pipelines.agent import serve
    from tests.test_agent import POOL, Decider, Search, covered, raw_reply, writer
    import json

    assert config.AGENT_FORM_VERSION == "v1"
    args = {"parts": [covered(), {"need": "where you are", "label": "user_must_say"}], "question": "Where are you?"}
    decider = Decider(raw_reply("ask_clarification", json.dumps(args), args))
    service = serve.AgentService(fallback=lambda q: "", search_factory=lambda: Search(POOL), decide_llm=decider,
                                 write_llm=writer(), trace_dir=tmp_path)
    body = service.run("May I?")
    assert (body["type"], body["text"]) == ("clarification", "Where are you?")
    messages, _ = decider.calls[0]
    assert "user_must_say" in messages[0]["content"] and "missing_fact" not in messages[0]["content"]
    trace = json.loads((tmp_path / f"{body['trace_id']}.json").read_text(encoding="utf-8"))
    assert trace["form_version"] == "v1" and trace["prompt_sha256"] == loop.prompt_sha256(1, "v1")
