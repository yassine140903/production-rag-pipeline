"""Tests for core.config and core.llm. No network: the OpenAI client is faked."""
import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from core import config, llm


# ------------------------------------------------------------------ fakes

def _completion(text="OK", tool_calls=None, usage=None):
    message = SimpleNamespace(content=text, tool_calls=tool_calls)
    payload = {"id": "x", "choices": [{"message": {"content": text}}], "usage": usage}
    comp = SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=usage,
        model_dump=lambda: payload,
    )
    return comp


class _Usage(dict):
    def model_dump(self):
        return dict(self)


def _raw(comp, headers=None):
    return SimpleNamespace(parse=lambda: comp, headers=headers or {})


def _status_error(status, message="boom", headers=None):
    req = httpx.Request("POST", "https://x/v1/chat/completions")
    resp = httpx.Response(status, headers=headers or {}, request=req)
    cls = {429: openai.RateLimitError, 400: openai.BadRequestError}.get(status, openai.InternalServerError)
    return cls(message, response=resp, body={"error": {"message": message}})


class FakeClient:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(
            with_raw_response=SimpleNamespace(create=self._create)))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        out = self.outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_CACHE_PATH", str(tmp_path / "cache.sqlite"))
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-token")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "test-account")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("DECIDER_LOCAL_MODEL", "local-decider")
    monkeypatch.setenv("JUDGE_GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("JUDGE_LOCAL_MODEL", "local-judge")
    monkeypatch.setattr(llm, "_clients", {})
    sleeps = []
    monkeypatch.setattr(llm, "_sleep", sleeps.append)
    return sleeps


@pytest.fixture(autouse=True)
def server(monkeypatch):
    """Fake local server info: tests never reach a real Ollama. Mutate the returned dict to change it."""
    info = {"digest": "digest-1", "num_ctx": None}
    monkeypatch.setattr(llm.serving, "ollama_model_info", lambda base_url, model, timeout=5.0: info)
    monkeypatch.setattr(llm, "_ctx_verified", set())
    return info


def install(monkeypatch, outcomes):
    client = FakeClient(outcomes)
    monkeypatch.setattr(llm, "_clients", {})
    monkeypatch.setattr(llm, "_make_client", lambda *a, **k: client)
    return client


MSGS = [{"role": "user", "content": "hi"}]


# ------------------------------------------------------------------ config

def test_role_defaults():
    w = config.get_role("writer")
    assert (w.provider, w.resolved_model(), w.params) == ("groq", "openai/gpt-oss-120b", {"reasoning_effort": "low"})
    assert config.get_role("decider_hosted").resolved_model() == "@cf/openai/gpt-oss-20b"
    assert config.get_role("judge_groq").resolved_model() == "qwen/qwen3.8-27b"
    assert config.get_role("judge_gemini").resolved_base_url().startswith("https://generativelanguage")


def test_env_model_unset_names_variable(monkeypatch):
    monkeypatch.delenv("JUDGE_LOCAL_MODEL")
    with pytest.raises(config.ConfigError, match="JUDGE_LOCAL_MODEL"):
        config.get_role("judge_local").resolved_model()


def test_local_base_url_unset_names_variable(monkeypatch):
    monkeypatch.delenv("LOCAL_LLM_BASE_URL")
    with pytest.raises(config.ConfigError, match="LOCAL_LLM_BASE_URL"):
        config.get_role("decider_local").resolved_base_url()


def test_missing_api_key_names_variable(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(config.ConfigError, match="GROQ_API_KEY"):
        config.get_role("writer").resolved_api_key()


def test_local_needs_no_key(monkeypatch):
    assert config.get_role("decider_local").resolved_api_key()


def test_decider_local_models_list(monkeypatch):
    monkeypatch.setenv("DECIDER_LOCAL_MODELS", " a:1b, b:2b ,a:1b")
    assert config.decider_local_models() == ["a:1b", "b:2b"]


# ------------------------------------------------------------------ cache

def test_cache_miss_then_hit(monkeypatch):
    client = install(monkeypatch, [_raw(_completion("one", usage=_Usage(prompt_tokens=5, completion_tokens=2, total_tokens=7)))])
    first = llm.call_llm("writer", MSGS)
    second = llm.call_llm("writer", MSGS)
    assert not first.cache_hit and second.cache_hit
    assert len(client.calls) == 1
    assert second.text == "one"
    assert second.usage.prompt_tokens == 5
    assert second.latency_s == first.latency_s


def test_key_changes_with_every_input():
    base = dict(provider="groq", base_url="u", model="m", messages=MSGS, tools=None, params={"temperature": 0})
    k = llm.make_cache_key(**base)
    assert k == llm.make_cache_key(**base)
    for change in [{"provider": "gemini"}, {"base_url": "u2"}, {"model": "m2"},
                   {"messages": [{"role": "user", "content": "other"}]},
                   {"tools": [{"type": "function"}]}, {"params": {"temperature": 0.5}},
                   {"params": {"temperature": 0, "reasoning_effort": "high"}}]:
        assert llm.make_cache_key(**{**base, **change}) != k


def test_param_override_changes_cache_entry(monkeypatch):
    client = install(monkeypatch, [_raw(_completion("a")), _raw(_completion("b"))])
    llm.call_llm("writer", MSGS)
    r = llm.call_llm("writer", MSGS, reasoning_effort="high")
    assert not r.cache_hit and len(client.calls) == 2


def test_base_url_change_misses(monkeypatch):
    client = install(monkeypatch, [_raw(_completion("a")), _raw(_completion("b"))])
    llm.call_llm("decider_local", MSGS)
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "http://other:1234/v1")
    r = llm.call_llm("decider_local", MSGS)
    assert not r.cache_hit and len(client.calls) == 2


def test_bypass_cache_neither_reads_nor_writes(monkeypatch):
    client = install(monkeypatch, [_raw(_completion("a")), _raw(_completion("b")), _raw(_completion("c"))])
    llm.call_llm("writer", MSGS, bypass_cache=True)
    r = llm.call_llm("writer", MSGS)          # nothing was stored -> real call
    assert not r.cache_hit
    r2 = llm.call_llm("writer", MSGS, bypass_cache=True)  # stored entry ignored
    assert not r2.cache_hit and len(client.calls) == 3


def test_errors_not_cached(monkeypatch):
    client = install(monkeypatch, [_status_error(400, "bad request"), _raw(_completion("fine"))])
    with pytest.raises(openai.APIStatusError):
        llm.call_llm("writer", MSGS)
    r = llm.call_llm("writer", MSGS)
    assert r.text == "fine" and not r.cache_hit and len(client.calls) == 2


def test_timeout_not_cached(monkeypatch):
    req = httpx.Request("POST", "https://x")
    client = install(monkeypatch, [openai.APITimeoutError(request=req), _raw(_completion("fine"))])
    with pytest.raises(llm.TransportError):
        llm.call_llm("writer", MSGS, max_tries=1)
    assert llm.call_llm("writer", MSGS).text == "fine"


# ------------------------------------------------------------------ usage / headers / tool calls

def test_usage_with_reasoning_tokens(monkeypatch):
    usage = _Usage(prompt_tokens=10, completion_tokens=30, total_tokens=40,
                   completion_tokens_details={"reasoning_tokens": 25})
    install(monkeypatch, [_raw(_completion(usage=usage))])
    u = llm.call_llm("writer", MSGS).usage
    assert (u.prompt_tokens, u.completion_tokens, u.reasoning_tokens, u.total_tokens) == (10, 30, 25, 40)


def test_usage_missing_reasoning_tokens():
    u = llm.parse_usage(_Usage(prompt_tokens=1, completion_tokens=2, total_tokens=3))
    assert u.reasoning_tokens is None and u.total_tokens == 3
    u2 = llm.parse_usage(_Usage(prompt_tokens=1, completion_tokens=2, total_tokens=3,
                                completion_tokens_details=None))
    assert u2.reasoning_tokens is None
    assert llm.parse_usage(None).total_tokens is None


def test_rate_limit_headers_parsed(monkeypatch):
    headers = {"X-RateLimit-Limit-Requests": "1000", "x-ratelimit-remaining-tokens": "7000",
               "x-ratelimit-reset-tokens": "1.5s", "content-type": "application/json"}
    install(monkeypatch, [_raw(_completion(), headers)])
    rl = llm.call_llm("writer", MSGS).rate_limits
    assert rl == {"x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-tokens": "7000",
                  "x-ratelimit-reset-tokens": "1.5s"}


def test_rate_limit_headers_missing(monkeypatch):
    install(monkeypatch, [_raw(_completion(), {"content-type": "x"})])
    assert llm.call_llm("writer", MSGS).rate_limits == {}
    assert llm.parse_rate_limit_headers(None) == {}


def test_cache_hit_has_empty_rate_limits(monkeypatch):
    install(monkeypatch, [_raw(_completion(), {"x-ratelimit-limit-requests": "1"})])
    llm.call_llm("writer", MSGS)
    assert llm.call_llm("writer", MSGS).rate_limits == {}


def test_parse_duration():
    assert llm.parse_duration_s("7.5s") == 7.5
    assert llm.parse_duration_s("2m59.56s") == pytest.approx(179.56)
    assert llm.parse_duration_s("1h2m3s") == 3723
    assert llm.parse_duration_s("30") == 30
    assert llm.parse_duration_s("120ms") == pytest.approx(0.12)
    assert llm.parse_duration_s("soon") is None and llm.parse_duration_s(None) is None


def _tc(name, args):
    return SimpleNamespace(id="c1", function=SimpleNamespace(name=name, arguments=args))


def test_tool_calls_parsed_and_roundtrip_through_cache(monkeypatch):
    msg_calls = [_tc("search", '{"query": "erasure"}'), _tc("decline", "{not json")]
    install(monkeypatch, [_raw(_completion(None, tool_calls=msg_calls))])
    tools = [{"type": "function", "function": {"name": "search"}}]
    first = llm.call_llm("decider_hosted", MSGS, tools=tools)
    hit = llm.call_llm("decider_hosted", MSGS, tools=tools)
    assert hit.cache_hit
    for r in (first, hit):
        assert r.tool_calls[0].arguments == {"query": "erasure"}
        assert r.tool_calls[1].arguments is None and "invalid JSON" in r.tool_calls[1].parse_error


# ------------------------------------------------------------------ retries

def test_retry_on_429_then_success(monkeypatch, env):
    client = install(monkeypatch, [_status_error(429, "slow down", {"retry-after": "3"}),
                                   _status_error(503, "unavailable"), _raw(_completion("ok"))])
    r = llm.call_llm("writer", MSGS)
    assert r.text == "ok" and len(client.calls) == 3
    assert env == [3.0, 4.0]  # retry-after honoured, then exponential backoff


def test_gives_up_after_three_tries(monkeypatch):
    client = install(monkeypatch, [_status_error(500)] * 3)
    with pytest.raises(llm.TransportError) as ei:
        llm.call_llm("writer", MSGS)
    assert len(client.calls) == 3 and ei.value.status == 500


def test_no_retry_on_daily_limit(monkeypatch, env):
    msg = "Rate limit reached for model x on tokens per day (TPD): Limit 200000. Please try again in 7m12s."
    client = install(monkeypatch, [_status_error(429, msg)])
    with pytest.raises(llm.DailyLimitReached) as ei:
        llm.call_llm("writer", MSGS)
    assert len(client.calls) == 1 and env == []
    assert ei.value.reset == "7m12s"


def test_no_retry_on_client_error(monkeypatch):
    client = install(monkeypatch, [_status_error(400, "bad")])
    with pytest.raises(openai.APIStatusError):
        llm.call_llm("writer", MSGS)
    assert len(client.calls) == 1


def test_role_params_and_model_override_sent(monkeypatch):
    client = install(monkeypatch, [_raw(_completion())])
    llm.call_llm("writer", MSGS, model="other-model", temperature=0.2)
    sent = client.calls[0]
    assert sent["model"] == "other-model" and sent["reasoning_effort"] == "low" and sent["temperature"] == 0.2
    assert "tools" not in sent


# ------------------------------------------------------------------ reasoning effort (D28 / D28a)

def test_effort_defaults_per_role():
    assert config.get_role("decider_hosted").params == {"reasoning_effort": "low", "max_tokens": 4096}
    assert config.get_role("writer").params == {"reasoning_effort": "low"}
    assert config.get_role("decider_local").params == {"reasoning_effort": "none"}  # frozen, "D28a update"
    assert "reasoning_effort" not in config.get_role("judge_local").params  # local judge effort not decided


def test_local_role_rejects_low_in_config():
    with pytest.raises(config.ConfigError, match="local"):
        config.RoleConfig("x", "local", model="m", params={"reasoning_effort": "low"})
    config.RoleConfig("x", "local", model="m", params={"reasoning_effort": "none"})
    config.RoleConfig("x", "local", model="m", params={"reasoning_effort": "high"})
    config.RoleConfig("x", "groq", model="m", api_key_env="GROQ_API_KEY", params={"reasoning_effort": "low"})


@pytest.mark.parametrize("bad", ["low", "medium", "minimal", ""])
def test_local_override_rejects_other_efforts_before_any_request(monkeypatch, bad):
    client = install(monkeypatch, [_raw(_completion())])
    with pytest.raises(config.ConfigError, match="none, high"):
        llm.call_llm("decider_local", MSGS, reasoning_effort=bad)
    assert client.calls == []


@pytest.mark.parametrize("effort", ["none", "high"])
def test_local_accepts_none_and_high_and_sends_it(monkeypatch, effort):
    client = install(monkeypatch, [_raw(_completion())])
    llm.call_llm("decider_local", MSGS, reasoning_effort=effort)
    assert client.calls[0]["reasoning_effort"] == effort


def test_effort_is_part_of_cache_key(monkeypatch):
    client = install(monkeypatch, [_raw(_completion("n")), _raw(_completion("h"))])
    a = llm.call_llm("decider_local", MSGS, reasoning_effort="none")
    b = llm.call_llm("decider_local", MSGS, reasoning_effort="high")
    c = llm.call_llm("decider_local", MSGS, reasoning_effort="none")
    assert (a.cache_hit, b.cache_hit, c.cache_hit) == (False, False, True) and c.text == "n"
    assert len(client.calls) == 2


def test_hosted_decider_sends_low(monkeypatch):
    client = install(monkeypatch, [_raw(_completion())])
    llm.call_llm("decider_hosted", MSGS)
    assert client.calls[0]["reasoning_effort"] == "low"


# ------------------------------------------------------------------ transport vs model failures

def _conn_error():
    return openai.APIConnectionError(request=httpx.Request("POST", "https://x"))


def test_connection_error_retried_then_transport_error(monkeypatch, env):
    client = install(monkeypatch, [_conn_error(), _conn_error(), _conn_error()])
    with pytest.raises(llm.TransportError, match="APIConnectionError"):
        llm.call_llm("writer", MSGS)
    assert len(client.calls) == 3 and env == [2.0, 4.0]


def test_connection_error_then_success(monkeypatch):
    client = install(monkeypatch, [_conn_error(), _raw(_completion("ok"))])
    assert llm.call_llm("writer", MSGS).text == "ok" and len(client.calls) == 2


def test_model_load_5xx_is_transport_and_not_cached(monkeypatch):
    install(monkeypatch, [_status_error(503, "model loading")] * 3)
    with pytest.raises(llm.TransportError) as ei:
        llm.call_llm("decider_local", MSGS)
    assert ei.value.status == 503
    client = install(monkeypatch, [_raw(_completion("later"))])
    assert not llm.call_llm("decider_local", MSGS).cache_hit and len(client.calls) == 1


def test_non_daily_429_exhausted_is_transport_error(monkeypatch):
    install(monkeypatch, [_status_error(429, "too fast")] * 3)
    with pytest.raises(llm.TransportError):
        llm.call_llm("writer", MSGS)


TOOLS = [{"type": "function", "function": {"name": "search"}}]


def test_provider_400_parse_failure_is_model_failure(monkeypatch):
    msg = "Parsing failed. The model generated output that could not be parsed."
    client = install(monkeypatch, [_status_error(400, msg), _raw(_completion("x"))])
    r = llm.call_llm("decider_hosted", MSGS, tools=TOOLS)
    assert r.model_error and "parsing" in r.model_error.lower()
    assert r.tool_calls == [] and r.text is None and not r.cache_hit
    assert len(client.calls) == 1  # no retry
    # not cached: the next identical call goes to the network again
    assert llm.call_llm("decider_hosted", MSGS, tools=TOOLS).text == "x" and len(client.calls) == 2


def test_400_parse_message_without_tools_is_plain_error(monkeypatch):
    install(monkeypatch, [_status_error(400, "Parsing failed")])
    with pytest.raises(openai.BadRequestError):
        llm.call_llm("writer", MSGS)


def test_finish_reason_property():
    r = llm.LLMResult(None, [], {"choices": [{"finish_reason": "length"}]}, llm.Usage(), 0, False, "p", "m")
    assert r.finish_reason == "length"
    assert llm.LLMResult(None, [], {}, llm.Usage(), 0, False, "p", "m").finish_reason is None


def test_reasoning_chars_reads_reasoning_field():
    from core.llm import LLMResult, Usage
    mk = lambda raw: LLMResult(None, [], raw, Usage(), 0.0, False, "local", "m")  # noqa: E731
    assert mk({"choices": [{"message": {"reasoning": "abcd"}}]}).reasoning_chars == 4
    assert mk({"choices": [{"message": {}}]}).reasoning_chars is None
    assert mk({}).reasoning_chars is None


# ------------------------------------------------------------------ truncation guard (near_ctx_limit)

def _with_prompt(n):
    return _Usage(prompt_tokens=n, completion_tokens=1, total_tokens=(n or 0) + 1)


def _guard_call(monkeypatch, role, prompt_tokens, num_ctx="1000", **kw):
    if num_ctx is None:
        monkeypatch.delenv("DECIDER_LOCAL_NUM_CTX", raising=False)
    else:
        monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", num_ctx)
        llm.serving.ollama_model_info("", "")["num_ctx"] = int(num_ctx)  # the server really runs with it
    usage = _with_prompt(prompt_tokens) if prompt_tokens is not None else _Usage(completion_tokens=1)
    install(monkeypatch, [_raw(_completion(usage=usage))])
    return llm.call_llm(role, MSGS, **kw)


def test_ctx_guard_below_threshold(monkeypatch, caplog):
    with caplog.at_level("WARNING", logger="core.llm"):
        r = _guard_call(monkeypatch, "decider_local", 949)
    assert r.near_ctx_limit is False
    assert not caplog.records


def test_ctx_guard_at_threshold_flags_and_warns(monkeypatch, caplog):
    with caplog.at_level("WARNING", logger="core.llm"):
        r = _guard_call(monkeypatch, "decider_local", 950)  # exactly 95% of 1000
    assert r.near_ctx_limit is True
    assert any("1000" in rec.getMessage() and "truncate" in rec.getMessage() for rec in caplog.records)


def test_ctx_guard_above_threshold(monkeypatch):
    assert _guard_call(monkeypatch, "decider_local", 5000).near_ctx_limit is True


def test_ctx_guard_missing_value_is_skipped(monkeypatch, caplog):
    with caplog.at_level("WARNING", logger="core.llm"):
        r = _guard_call(monkeypatch, "decider_local", 10**6, num_ctx=None)
    assert r.near_ctx_limit is False and not caplog.records


def test_ctx_guard_invalid_value_raises(monkeypatch):
    for bad in ("abc", "0", "-5"):
        monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", bad)
        with pytest.raises(config.ConfigError, match="DECIDER_LOCAL_NUM_CTX"):
            config.get_role("decider_local").resolved_num_ctx()


def test_ctx_guard_skipped_when_server_reports_no_prompt_tokens(monkeypatch):
    assert _guard_call(monkeypatch, "decider_local", None).near_ctx_limit is False


def test_ctx_guard_skipped_for_hosted_roles(monkeypatch):
    monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", "10")  # must not leak into hosted roles
    install(monkeypatch, [_raw(_completion(usage=_with_prompt(10**6)))])
    assert llm.call_llm("decider_hosted", MSGS).near_ctx_limit is False
    assert config.get_role("decider_hosted").resolved_num_ctx() is None


def test_ctx_guard_applies_on_cache_hit(monkeypatch):
    first = _guard_call(monkeypatch, "decider_local", 960)
    assert first.near_ctx_limit is True and not first.cache_hit
    hit = llm.call_llm("decider_local", MSGS)
    assert hit.cache_hit and hit.near_ctx_limit is True


# ------------------------------------------------------------------ review fixes (17 Dec)

def _with_finish(finish_reason, text="", tool_calls=None):
    comp = _completion(text, tool_calls=tool_calls)
    comp.model_dump = lambda: {"id": "x", "choices": [{"message": {"content": text}, "finish_reason": finish_reason}],
                               "usage": None}
    return comp


# 1. cache key: schema version, model digest, real num_ctx

def test_cache_key_includes_schema_version_digest_and_num_ctx(monkeypatch):
    base = dict(provider="local", base_url="http://localhost:11434/v1", model="m", messages=MSGS, tools=None,
                params={"reasoning_effort": "none"})
    srv = {"digest": "d1", "num_ctx": 16384}
    k = llm.make_cache_key(**base, local_server=srv)
    assert llm.make_cache_key(**base, local_server={"digest": "d2", "num_ctx": 16384}) != k
    assert llm.make_cache_key(**base, local_server={"digest": "d1", "num_ctx": 4096}) != k
    assert llm.make_cache_key(**base, local_server=None) != k
    monkeypatch.setattr(llm, "CACHE_SCHEMA_VERSION", llm.CACHE_SCHEMA_VERSION + 1)
    assert llm.make_cache_key(**base, local_server=srv) != k


def test_hosted_calls_do_not_read_the_local_server(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("hosted role must not probe Ollama")
    monkeypatch.setattr(llm.serving, "ollama_model_info", boom)
    install(monkeypatch, [_raw(_completion("ok"))])
    assert llm.call_llm("writer", MSGS).text == "ok"


def test_new_digest_misses_the_cache(monkeypatch, server):
    client = install(monkeypatch, [_raw(_completion("a")), _raw(_completion("b"))])
    llm.call_llm("decider_local", MSGS)
    assert llm.call_llm("decider_local", MSGS).cache_hit  # same digest: hit
    server["digest"] = "digest-2"  # model recreated under the same name
    r = llm.call_llm("decider_local", MSGS)
    assert not r.cache_hit and len(client.calls) == 2


def test_bumping_schema_version_invalidates_but_keeps_entries(monkeypatch):
    client = install(monkeypatch, [_raw(_completion("a")), _raw(_completion("b"))])
    llm.call_llm("decider_local", MSGS)
    monkeypatch.setattr(llm, "CACHE_SCHEMA_VERSION", llm.CACHE_SCHEMA_VERSION + 1)
    assert not llm.call_llm("decider_local", MSGS).cache_hit and len(client.calls) == 2
    with llm._connect() as conn:  # the old entry is still in the file
        assert conn.execute("SELECT COUNT(*) FROM llm_cache").fetchone()[0] == 2


# 2. num_ctx sync

def test_num_ctx_mismatch_raises_before_any_call(monkeypatch, server):
    monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", "16384")
    server["num_ctx"] = 4096
    client = install(monkeypatch, [_raw(_completion("x"))])
    with pytest.raises(config.ConfigError, match="DECIDER_LOCAL_NUM_CTX=16384.*num_ctx=4096"):
        llm.call_llm("decider_local", MSGS)
    assert client.calls == []


def test_num_ctx_match_passes_and_unset_skips_the_check(monkeypatch, server):
    server["num_ctx"] = 4096
    monkeypatch.delenv("DECIDER_LOCAL_NUM_CTX", raising=False)  # nothing configured: nothing to compare
    install(monkeypatch, [_raw(_completion("x")), _raw(_completion("y"))])
    assert llm.call_llm("decider_local", MSGS).text == "x"
    monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", "4096")
    assert llm.call_llm("decider_local", [{"role": "user", "content": "other"}]).text == "y"


def test_num_ctx_unreadable_warns_and_proceeds(monkeypatch, caplog):
    monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", "16384")  # fixture server reports num_ctx None
    install(monkeypatch, [_raw(_completion("x"))])
    with caplog.at_level("WARNING", logger="core.llm"):
        assert llm.call_llm("decider_local", MSGS).text == "x"
    assert any("sync check skipped" in r.getMessage() for r in caplog.records)


def test_num_ctx_checked_per_role(monkeypatch, server):
    monkeypatch.setenv("DECIDER_LOCAL_NUM_CTX", "16384")
    monkeypatch.setenv("JUDGE_LOCAL_NUM_CTX", "8192")
    server["num_ctx"] = 16384
    install(monkeypatch, [_raw(_completion("x"))])
    llm.call_llm("decider_local", MSGS)
    with pytest.raises(config.ConfigError, match="JUDGE_LOCAL_NUM_CTX=8192"):
        llm.call_llm("judge_local", MSGS)


# 3. what is not cached

def test_length_without_tool_call_is_not_cached(monkeypatch):
    client = install(monkeypatch, [_raw(_with_finish("length")), _raw(_with_finish("length"))])
    r1 = llm.call_llm("decider_local", MSGS)
    r2 = llm.call_llm("decider_local", MSGS)
    assert r1.finish_reason == "length" and not r2.cache_hit and len(client.calls) == 2


def test_length_with_a_tool_call_is_cached(monkeypatch):
    comp = _with_finish("length", tool_calls=[_tc("search", '{"query": "x"}')])
    client = install(monkeypatch, [_raw(comp)])
    llm.call_llm("decider_local", MSGS)
    assert llm.call_llm("decider_local", MSGS).cache_hit and len(client.calls) == 1


def test_normal_stop_is_cached(monkeypatch):
    client = install(monkeypatch, [_raw(_with_finish("stop", "hi"))])
    llm.call_llm("decider_local", MSGS)
    assert llm.call_llm("decider_local", MSGS).cache_hit and len(client.calls) == 1


def test_model_error_is_not_cached(monkeypatch):
    err = _status_error(400, "Parsing failed. The model generated output that could not be parsed")
    client = install(monkeypatch, [err, _raw(_completion("ok"))])
    r = llm.call_llm("decider_hosted", MSGS, tools=[{"type": "function", "function": {"name": "search"}}])
    assert r.model_error and not r.tool_calls
    r2 = llm.call_llm("decider_hosted", MSGS, tools=[{"type": "function", "function": {"name": "search"}}])
    assert r2.model_error is None and r2.text == "ok" and len(client.calls) == 2


# 4. empty choices, non-function tool calls

def test_empty_choices_is_a_model_error_not_an_exception(monkeypatch):
    comp = SimpleNamespace(choices=[], usage=None, model_dump=lambda: {"id": "x", "choices": []})
    client = install(monkeypatch, [_raw(comp), _raw(comp)])
    r = llm.call_llm("decider_local", MSGS)
    assert r.model_error == "empty_choices" and r.text is None and r.tool_calls == []
    assert not llm.call_llm("decider_local", MSGS).cache_hit and len(client.calls) == 2  # never cached


def test_non_function_tool_call_gets_parse_error():
    msg = SimpleNamespace(tool_calls=[SimpleNamespace(id="c1", type="custom")])
    (tc,) = llm.parse_tool_calls(msg)
    assert tc.id == "c1" and tc.name == "custom" and tc.arguments is None
    assert "unsupported tool call type" in tc.parse_error


def test_function_tool_call_still_parsed():
    msg = SimpleNamespace(tool_calls=[_tc("search", '{"query": "x"}')])
    (tc,) = llm.parse_tool_calls(msg)
    assert tc.name == "search" and tc.arguments == {"query": "x"} and tc.parse_error is None


# 5. SQLite WAL + busy timeout

def test_sqlite_connection_uses_wal_and_30s_busy_timeout():
    conn = llm._connect()
    try:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
    finally:
        conn.close()
