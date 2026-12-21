import hashlib
import json

import pytest

from core.llm import LLMResult, ToolCall, Usage
from pipelines.router import router as r
from pipelines.router.validator import ALLOWED_TURN1, ALLOWED_TURN2, validate_reply

# The prompt is frozen (D38): changing prompts/router_v1.md after any result exists must fail this test.
FROZEN_SHA256 = "0c5ccdd43dfa41e8cd14988b4a073225db29125970af70bcda401fa1fd10638b"


def tc(name, args):
    raw = args if isinstance(args, str) else json.dumps(args)
    parsed, err = None, None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        err = f"invalid JSON: {e.msg}"
    return ToolCall("id", name, raw, parsed if isinstance(parsed, dict) else None, err)


def res(calls=(), text=None, model_error=None):
    return LLMResult(text=text, tool_calls=list(calls), raw={}, usage=Usage(1, 1, None, 2), latency_s=0.1,
                     cache_hit=False, provider="groq", model="m", model_error=model_error)


GOOD = tc("answer", {"reason": "GDPR text decides it."})


# ---- frozen prompt
def test_prompt_file_is_frozen():
    assert r.prompt_sha256() == FROZEN_SHA256
    assert hashlib.sha256(open("prompts/router_v1.md", "rb").read()).hexdigest() == FROZEN_SHA256


def test_prompt_sections_and_placeholders():
    p = r.load_prompt()
    assert set(p) == set(r.SECTIONS)
    assert "{{question}}" in p["USER_TURN1"] and "{{passages}}" in p["USER_TURN1"] and "{{missing_info}}" not in p["USER_TURN1"]
    assert all(k in p["USER_TURN2"] for k in ("{{question}}", "{{missing_info}}", "{{passages}}"))
    assert "Choose `decline`" in p["SYSTEM"] and "Choose `clarify` only when BOTH" in p["SYSTEM"]
    assert "You cannot ask again" in p["USER_TURN2"]


def test_build_messages_turn1_and_turn2():
    m1 = r.build_messages(1, "Q one?", "PASSAGES")
    assert m1[0]["role"] == "system" and m1[1]["content"].startswith("Question:\nQ one?")
    assert "Retrieved GDPR passages:\nPASSAGES" in m1[1]["content"] and "{{" not in m1[1]["content"]
    m2 = r.build_messages(2, "Q one?", "PASSAGES", "I live in Germany.")
    assert "Their reply:\nI live in Germany." in m2[1]["content"] and m2[1]["content"].rstrip().endswith("`decline`.")
    with pytest.raises(ValueError):
        r.build_messages(2, "Q", "P")


def test_tools_per_turn_clarify_only_in_turn1():
    assert [t["function"]["name"] for t in r.tools_for_turn(1)] == ["answer", "clarify", "decline"]
    assert [t["function"]["name"] for t in r.tools_for_turn(2)] == ["answer", "decline"]
    assert r.TOOLS["clarify"]["function"]["parameters"]["required"] == ["reason", "question"]


def test_format_passages_keeps_article_numbers():
    out = r.format_passages([{"citation": "GDPR Article 15, Paragraph 1", "text": "t1"}, {"citation": "GDPR Article 12, Paragraph 3", "text": "t2"}])
    assert out == "[GDPR Article 15, Paragraph 1]\nt1\n\n[GDPR Article 12, Paragraph 3]\nt2"


# ---- validator
def test_valid_replies():
    v = validate_reply(res([GOOD]), ALLOWED_TURN1)
    assert v.valid and v.action == "answer" and v.reason == "GDPR text decides it." and v.repairs == []
    v = validate_reply(res([tc("clarify", {"reason": "r", "question": "Where?"})]), ALLOWED_TURN1)
    assert v.valid and v.clarify_question == "Where?"
    assert validate_reply(res([tc("decline", {"reason": "CCPA"})]), ALLOWED_TURN2).action == "decline"


def test_extra_args_are_ignored_but_noted():
    v = validate_reply(res([tc("answer", {"reason": "r", "confidence": 0.9})]), ALLOWED_TURN1)
    assert v.valid and "confidence" in v.notes[0] and "confidence" not in v.args


def test_repair_whitespace_and_case():
    v = validate_reply(res([tc(" Answer ", {"reason": "  padded reason \n"})]), ALLOWED_TURN1)
    assert v.valid and v.action == "answer" and v.reason == "padded reason"
    rules = {x["rule"]: x for x in v.repairs}
    assert rules["normalise_tool_name"]["before"] == " Answer " and rules["normalise_tool_name"]["after"] == "answer"
    assert rules["strip_whitespace"]["before"] == "  padded reason \n" and rules["strip_whitespace"]["after"] == "padded reason"


def test_repair_code_fence_around_arguments():
    v = validate_reply(res([tc("answer", '```json\n{"reason": "ok"}\n```')]), ALLOWED_TURN1)
    assert v.valid and v.reason == "ok" and v.repairs[0]["rule"] == "strip_code_fence_in_arguments"
    assert v.repairs[0]["before"].startswith("```json") and v.repairs[0]["after"] == '{"reason": "ok"}'


def test_repair_fenced_tool_call_in_text_only_when_no_tool_call():
    text = 'Sure:\n```json\n{"name": "decline", "arguments": {"reason": "UK law"}}\n```'
    v = validate_reply(res([], text=text), ALLOWED_TURN1)
    assert v.valid and v.action == "decline" and v.repairs[0]["rule"] == "tool_call_in_fenced_text"
    assert not validate_reply(res([], text="I would answer this."), ALLOWED_TURN1).valid
    # a structured call wins; text is not consulted
    assert validate_reply(res([GOOD], text=text), ALLOWED_TURN1).action == "answer"


@pytest.mark.parametrize("calls,text,needle", [
    ([], None, "no tool call"),
    ([GOOD, GOOD], None, "exactly one tool call"),
    ([tc("answer", {"reason": "a"}), tc("decline", {"reason": "b"})], None, "exactly one tool call"),
    ([tc("search", {"reason": "r"})], None, "unknown tool"),
    ([tc("answer", {})], None, "missing required argument 'reason'"),
    ([tc("answer", {"reason": "  "})], None, "must not be empty"),
    ([tc("answer", {"reason": 5})], None, "must be a string"),
    ([tc("clarify", {"reason": "r"})], None, "missing required argument 'question'"),
    ([tc("answer", "not json")], None, "not a valid JSON object"),
    ([tc("answer", "[1]")], None, "not a valid JSON object"),
])
def test_invalid_replies(calls, text, needle):
    v = validate_reply(res(calls, text=text), ALLOWED_TURN1)
    assert not v.valid and needle in v.error


def test_clarify_in_turn2_is_invalid():
    v = validate_reply(res([tc("clarify", {"reason": "r", "question": "q"})]), ALLOWED_TURN2)
    assert not v.valid and "not allowed in this turn" in v.error


def test_model_error_is_invalid():
    v = validate_reply(res([], model_error="provider rejected tool call: x"), ALLOWED_TURN1)
    assert not v.valid and "provider rejected" in v.error


# ---- decide: retry / fallback
def scripted(monkeypatch, replies):
    log, it = [], iter(replies)

    def fake(role, messages, tools=None, **kw):
        log.append({"role": role, "messages": messages, "tools": tools, "kw": kw})
        return next(it)
    monkeypatch.setattr(r, "call_llm", fake)
    return log


def test_decide_first_try(monkeypatch):
    log = scripted(monkeypatch, [res([GOOD])])
    d = r.decide("decider_local", 1, "Q?", "P")
    assert d.status == "first_try" and d.action == "answer" and len(d.attempts) == 1 and len(log) == 1
    assert [t["function"]["name"] for t in log[0]["tools"]] == ["answer", "clarify", "decline"]


def test_decide_repaired_is_one_call(monkeypatch):
    log = scripted(monkeypatch, [res([tc("ANSWER", {"reason": " r "})])])
    d = r.decide("decider_local", 1, "Q?", "P")
    assert d.status == "repaired" and d.action == "answer" and len(log) == 1 and len(d.repairs) == 2


def test_decide_invalid_then_valid_is_retried_with_error_message(monkeypatch):
    log = scripted(monkeypatch, [res([], text="I think so."), res([GOOD])])
    d = r.decide("decider_hosted", 1, "Q?", "P")
    assert d.status == "retried" and d.action == "answer" and len(d.attempts) == 2 and len(d.errors) == 1
    retry_msgs = log[1]["messages"]
    assert retry_msgs[-2] == {"role": "assistant", "content": "I think so."}
    assert "no tool call" in retry_msgs[-1]["content"] and "answer, clarify, decline" in retry_msgs[-1]["content"]


def test_decide_invalid_twice_is_fallback(monkeypatch):
    scripted(monkeypatch, [res([]), res([tc("search", {"reason": "x"})])])
    d = r.decide("decider_hosted", 1, "Q?", "P")
    assert d.status == "fallback" and d.action is None and len(d.errors) == 2 and len(d.attempts) == 2


def test_decide_clarify_in_turn2_retries_then_falls_back(monkeypatch):
    clar = tc("clarify", {"reason": "r", "question": "q"})
    log = scripted(monkeypatch, [res([clar]), res([clar])])
    d = r.decide("decider_local", 2, "Q?", "P", "reply")
    assert d.status == "fallback" and "not allowed in this turn" in d.errors[0]
    assert [t["function"]["name"] for t in log[0]["tools"]] == ["answer", "decline"]
    assert "You cannot ask again" in log[0]["messages"][1]["content"]
    log2 = scripted(monkeypatch, [res([clar]), res([tc("decline", {"reason": "r"})])])
    assert r.decide("decider_local", 2, "Q?", "P", "reply").status == "retried"


def test_infra_errors_propagate_and_are_not_scored(monkeypatch):
    from core.llm import TransportError

    def boom(*a, **k):
        raise TransportError("HTTP 503", 503)
    monkeypatch.setattr(r, "call_llm", boom)
    with pytest.raises(TransportError):
        r.decide("decider_hosted", 1, "Q?", "P")
