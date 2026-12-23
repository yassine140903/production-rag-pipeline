"""M6e: the Cloudflare provider. No network: the OpenAI client is faked, the account ID and token are made up."""
import logging

import httpx
import openai
import pytest

from core import config, llm
from tests.test_llm import MSGS, FakeClient, _completion, _raw, _Usage, install

ACCOUNT = "acct0123456789abcdef"
TOKEN = "cf-token-secret-value"
ROLE = "decider_hosted"


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_CACHE_PATH", str(tmp_path / "cache.sqlite"))
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", ACCOUNT)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", TOKEN)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(llm, "_clients", {})
    monkeypatch.setattr(llm, "_sleep", lambda s: None)


def _ok(prompt=1000, completion=200):
    usage = _Usage(prompt_tokens=prompt, completion_tokens=completion, total_tokens=prompt + completion)
    return _raw(_completion(usage=usage))


def _cf_error(status, body, cls):
    request = httpx.Request("POST", f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1/chat/completions")
    response = httpx.Response(status, request=request)
    return cls(f"Error code: {status} - {body}", response=response, body=body)


def test_config_and_groq_stays_default():
    cfg = config.get_role(ROLE)
    assert cfg.resolved_model() == "@cf/openai/gpt-oss-20b"
    assert cfg.resolved_base_url() == f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1"
    assert cfg.resolved_api_key() == TOKEN
    groq = config.get_role("decider_groq")
    assert cfg.provider == "cloudflare" and groq.provider == "groq"
    assert cfg.params == {**groq.params, "max_tokens": 4096}  # Cloudflare cuts off at 256 by default
    assert config.get_role("writer").provider == config.frozen_judge().provider == "groq"


def test_serving_record_masks_the_account():
    from core import serving
    url = config.get_role(ROLE).resolved_base_url()
    assert ACCOUNT not in str(serving.serving_record(url, probe_ollama=False))


@pytest.mark.parametrize("name", ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"])
def test_missing_variable_is_named(monkeypatch, name):
    monkeypatch.delenv(name)
    with pytest.raises(config.ConfigError, match=name):
        cfg = config.get_role(ROLE)
        cfg.resolved_base_url(), cfg.resolved_api_key()


def test_provider_is_part_of_cache_key():
    args = ("https://same/v1", "same-model", MSGS, None, {})
    assert llm.make_cache_key("groq", *args) != llm.make_cache_key("cloudflare", *args)


def test_groq_answer_is_not_reused(monkeypatch):
    client = install(monkeypatch, [_ok(), _ok()])
    llm.call_llm("decider_groq", MSGS)
    result = llm.call_llm(ROLE, MSGS)
    assert not result.cache_hit and len(client.calls) == 2


def test_mask_secrets():
    text = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1 id={ACCOUNT} Bearer {TOKEN}"
    assert llm.mask_secrets({"m": [text]}) == {
        "m": ["https://api.cloudflare.com/client/v4/accounts/<account>/ai/v1 id=<account> Bearer <token>"]}


@pytest.mark.parametrize("name", ["httpx", "httpx2", "openai._base_client", "anything.else"])
def test_url_is_masked_in_every_log(caplog, name):
    url = httpx.URL(f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/v1/chat/completions")
    with caplog.at_level(logging.INFO, logger=name):
        logging.getLogger(name).info("HTTP Request: %s %s", "POST", url)
    assert ACCOUNT not in caplog.text and "<account>" in caplog.text


@pytest.mark.parametrize("status,cls,raised", [(403, openai.PermissionDeniedError, openai.PermissionDeniedError),
                                               (500, openai.InternalServerError, llm.TransportError)])
def test_errors_are_masked(monkeypatch, status, cls, raised):
    body = {"errors": [{"message": f"account {ACCOUNT} refused {TOKEN}"}]}
    install(monkeypatch, [_cf_error(status, body, cls) for _ in range(3)])
    with pytest.raises(raised) as ei:
        llm.call_llm(ROLE, MSGS)
    seen = str(ei.value) + str(getattr(ei.value, "body", ""))
    assert ACCOUNT not in seen and TOKEN not in seen and ei.value.__cause__ is None


def test_neuron_count(monkeypatch):
    assert llm.neurons(1_000_000, 1_000_000) == 18_182 + 27_273
    install(monkeypatch, [_ok(1000, 200)])
    llm.call_llm(ROLE, MSGS)
    llm.call_llm(ROLE, MSGS)  # cache hit: not counted
    assert llm.neurons_used() == pytest.approx((1000 * 18_182 + 200 * 27_273) / 1e6)


def test_neurons_are_per_utc_day(monkeypatch):
    monkeypatch.setattr(llm, "_utc_day", lambda: "2026-12-23")
    llm._add_neurons(9_500)
    monkeypatch.setattr(llm, "_utc_day", lambda: "2026-12-24")
    assert llm.neurons_used() == 0
    install(monkeypatch, [_ok()])
    llm.call_llm(ROLE, MSGS)


def test_stops_at_local_neuron_limit_without_a_call(monkeypatch):
    client = install(monkeypatch, [_ok()])
    llm._add_neurons(9_000)
    with pytest.raises(llm.DailyLimitReached):
        llm.call_llm(ROLE, MSGS)
    assert client.calls == []


def test_groq_is_not_metered(monkeypatch):
    llm._add_neurons(9_000)
    install(monkeypatch, [_ok()])
    llm.call_llm("decider_groq", MSGS)
    assert llm.neurons_used() == 9_000


def test_cloudflare_daily_limit_error_is_not_retried(monkeypatch):
    body = {"errors": [{"code": 3036, "message": "You have used up your daily free allocation of 10,000 neurons."}]}
    client = install(monkeypatch, [_cf_error(429, body, openai.RateLimitError)])
    with pytest.raises(llm.DailyLimitReached):
        llm.call_llm(ROLE, MSGS)
    assert len(client.calls) == 1
