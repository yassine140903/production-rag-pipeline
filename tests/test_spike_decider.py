"""Validation logic of the decider spike (no network)."""
import importlib.util
from pathlib import Path

from core.llm import ToolCall

spec = importlib.util.spec_from_file_location("spike_decider", Path(__file__).resolve().parent.parent / "scripts" / "spike_decider.py")
spike = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spike)


def tc(name, args):
    return ToolCall("1", name, "", args, None)


def test_valid_calls():
    assert spike.validate_call([tc("search", {"query": "x"})], None)[0]
    assert spike.validate_call([tc("search", {"query": "x", "article_filter": None})], None)[0]
    assert spike.validate_call([tc("search", {"query": "x", "article_filter": ["15"]})], None)[0]
    assert spike.validate_call([tc("answer", {"citations": []})], None)[0]
    assert spike.validate_call([tc("decline", {"reason": "r"})], None)[0]
    assert spike.validate_call([tc("ask_clarification", {"question": "q"})], None)[0]


def test_invalid_reasons():
    v = spike.validate_call
    assert "plain text" in v([], "hello")[1]
    assert "2 tool calls" in v([tc("answer", {"citations": []})] * 2, None)[1]
    assert "unknown tool" in v([tc("get_article", {})], None)[1]
    assert "bad JSON" in v([ToolCall("1", "search", "{x", None, "invalid JSON: x")], None)[1]
    assert "missing required" in v([tc("search", {})], None)[1]
    assert "unexpected" in v([tc("decline", {"reason": "r", "extra": 1})], None)[1]
    assert "wrong type" in v([tc("answer", {"citations": "15"})], None)[1]
    assert "wrong type" in v([tc("search", {"query": 3})], None)[1]
    assert "wrong type" in v([tc("search", {"query": "x", "article_filter": [1]})], None)[1]


def test_pacing_fallback_and_header():
    assert spike.interval_from_headers({})[0] == 7.0
    assert spike.interval_from_headers({"x-ratelimit-limit-requests": "1000"})[0] == 7.0
    assert spike.interval_from_headers({"x-ratelimit-limit-requests-minute": "30"})[0] == 2.5


def test_model_error_counts_as_invalid():
    ok, reason, _ = spike.validate_call([], None, "provider rejected tool call: Parsing failed")
    assert not ok and "Parsing failed" in reason


def test_projection_requests_per_day_binding_tokens_per_minute():
    h = {"x-ratelimit-limit-requests": "100", "x-ratelimit-remaining-requests": "80",
         "x-ratelimit-reset-requests": "4h48m0s", "x-ratelimit-limit-tokens": "8000",
         "x-ratelimit-remaining-tokens": "7455", "x-ratelimit-reset-tokens": "4.087s"}
    text = "\n".join(spike.projection_lines(h, 713))
    assert "requests/day (binding): 80 of 100" in text and "4h48m0s" in text
    assert "tokens/minute (pacing only)" in text and "~11 calls/minute" in text
    assert "more calls today" in text
    assert "10 calls" not in text  # the old misreading of the per-minute counter


def test_projection_without_headers():
    text = "\n".join(spike.projection_lines({}, None))
    assert "not in headers" in text


def test_summary_excludes_transport_failures(capsys):
    row = lambda qid, valid, transport=None: dict(  # noqa: E731
        model="m", model_name="m", effort="none", question_id=qid, valid=valid, invalid_reason=None if valid else "plain text, no tool call",
        transport_failure=transport, tool="search", finish_reason="stop", capped_without_tool=False, latency_s=1.0,
        prompt_tokens=10, completion_tokens=5, reasoning_tokens=2, total_tokens=15)
    res = {"label": "local:x", "model_name": "x", "effort": "none", "hosted": False, "http_requests": 3, "aborted": None,
           "rows": [row("A", True), row("B", False), row("C", False, "timeout")], "env": {}, "warmup": None,
           "first_headers": {}, "last_headers": {}, "pacing": None}
    spike.summarise(res, 3)
    out = capsys.readouterr().out
    assert "valid: 1/3   invalid: 1   transport failures: 1" in out
    assert "FLAG: 1 prompt(s) ended as transport failures" in out and "C" in out


def test_reasoning_estimate_splits_by_characters():
    est = spike.estimate_reasoning_tokens
    assert est(100, 300, 100) == 75
    assert est(100, 0, 50) == 0
    assert est(None, 10, 10) is None and est(100, None, 10) is None
    assert est(100, 0, 0) == 0


def test_summary_prints_serving_host_and_processor_split(capsys):
    ps = [{"name": "m", "processor": "68%/32% CPU/GPU"}]
    row = dict(model="m", model_name="m", effort="high", question_id="A", valid=True, invalid_reason=None,
               transport_failure=None, tool="search", finish_reason="stop", capped_without_tool=False, latency_s=1.0,
               prompt_tokens=10, completion_tokens=100, reasoning_tokens=None, total_tokens=110,
               serving_host={"url_host": "localhost", "machine": "BOX", "base_url": "http://localhost:11434/v1"},
               ollama_ps=ps, reasoning_chars=300, reasoning_tokens_est=75)
    res = {"label": "local:x", "model_name": "x", "effort": "high", "hosted": False, "http_requests": 1, "aborted": None,
           "rows": [row], "env": {}, "warmup": None, "first_headers": {}, "last_headers": {}, "pacing": None,
           "serving_host": row["serving_host"], "ollama_ps_start": ps, "ollama_ps_end": ps}
    spike.summarise(res, 1)
    out = capsys.readouterr().out
    assert "serving_host: BOX (http://localhost:11434/v1)" in out
    assert "PROCESSOR split seen across the 1 calls: 68%/32% CPU/GPU" in out
    assert "reasoning tokens ESTIMATED" in out and "mean=75" in out
