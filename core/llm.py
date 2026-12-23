"""One OpenAI-compatible LLM client with a persistent SQLite cache (v2).

`call_llm(role, messages, tools=None, **overrides) -> LLMResult`

* Provider/model/base URL/key come from `core.config` roles.
* Cache key = sha256 of canonical JSON of CACHE_SCHEMA_VERSION, provider, base_url, model,
  messages, tools and every request param; for local (Ollama) roles also the model digest and the
  server's real num_ctx. Bumping CACHE_SCHEMA_VERSION invalidates every old entry (file kept).
  Never cached: errors, timeouts, 429s, `model_error` results, and answers cut off by max_tokens
  (finish_reason "length" with no tool call).
* After every real call, `x-ratelimit-*` / `retry-after` headers are parsed
  into `LLMResult.rate_limits` (raw strings, nothing invented).
* Retries: 429/5xx/connection errors/timeouts, exponential backoff, max 3 tries,
  honours retry-after, then TransportError (a server problem, not a model failure).
  A daily-limit 429 is not retried: DailyLimitReached is raised.
* Cloudflare (M6e): neurons are counted locally per UTC day (table `neuron_usage` in the cache DB) and calls stop
  with DailyLimitReached at NEURON_STOP. The account ID and token are masked in every log line and error message.
* A provider 400 "parsing failed" on a tool call is a MODEL failure: returned as an
  LLMResult with `model_error` set (no tool calls), never cached.

v1's generator and judge are NOT wired to this client yet (first step of M3).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openai
from openai import OpenAI

from core import serving
from core.config import (CLOUDFLARE_ACCOUNT_ENV, CLOUDFLARE_TOKEN_ENV, ConfigError, RoleConfig, get_role,
                         validate_effort)

logger = logging.getLogger(__name__)

DEFAULT_CACHE_PATH = Path("data/cache/llm_cache.sqlite")
CACHE_PATH_ENV = "LLM_CACHE_PATH"
CACHE_SCHEMA_VERSION = 2   # bump to invalidate every existing cache entry (the file is kept)
SQLITE_BUSY_TIMEOUT_MS = 30_000
MAX_TRIES = 3
NEAR_CTX_FRACTION = 0.95  # prompt_tokens >= this share of the configured context -> near_ctx_limit
BACKOFF_BASE_S = 2.0
BACKOFF_CAP_S = 60.0
DEFAULT_TIMEOUT_S = 120.0
NEURONS_PER_M_INPUT = 18_182    # @cf/openai/gpt-oss-20b, Cloudflare pricing page (23 Dec 2026)
NEURONS_PER_M_OUTPUT = 27_273
NEURON_STOP = 9_000             # of the free 10,000 per UTC day

_sleep = time.sleep  # patched in tests
request_count = 0  # real HTTP attempts made by this process (retries included)


# --------------------------------------------------------------------------- masking

def mask_secrets(value: Any) -> Any:
    """Replace the Cloudflare account ID and token in a string (or a JSON-like value)."""
    if isinstance(value, dict):
        return {k: mask_secrets(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_secrets(v) for v in value]
    if not isinstance(value, str):
        return value
    value = re.sub(r"(/accounts/)[^/\s\"']+", r"\1<account>", value)
    for env, label in ((CLOUDFLARE_ACCOUNT_ENV, "<account>"), (CLOUDFLARE_TOKEN_ENV, "<token>")):
        secret = os.environ.get(env, "").strip()
        if secret:
            value = value.replace(secret, label)
    return value


def _install_log_mask() -> None:
    """HTTP libraries log every request URL, and Cloudflare's holds the account ID. Records are masked when they are
    created, so no logger name has to be listed (the SDK here logs as `httpx2`)."""
    previous = logging.getLogRecordFactory()
    if getattr(previous, "_masks_secrets", False):
        return

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        try:
            text = record.getMessage()
        except Exception:  # a badly formatted record is left for logging itself to report
            return record
        masked = mask_secrets(text)
        if masked != text:
            record.msg, record.args = masked, None
        return record

    factory._masks_secrets = True
    logging.setLogRecordFactory(factory)


_install_log_mask()


def _mask_error(exc: openai.APIStatusError) -> openai.APIStatusError:
    """Same exception type (callers catch BadRequestError), with a masked message and body."""
    exc.message = mask_secrets(exc.message)
    exc.body = mask_secrets(exc.body)
    exc.args = (exc.message,)
    return exc


class DailyLimitReached(RuntimeError):
    """A per-day request/token quota is exhausted; retrying is pointless."""

    def __init__(self, message: str, reset: str | None = None):
        super().__init__(message)
        self.reset = reset


class TransportError(RuntimeError):
    """Transport/server failure after retries: connection refused/reset, timeout, 5xx
    (incl. model-load errors), or a non-daily 429 that outlasted the retries.
    Not a model failure; never cached."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class _ToolParseFailure(Exception):
    """Provider returned 400 because the model's tool call could not be parsed (model failure)."""

    def __init__(self, message: str, body: Any):
        super().__init__(message)
        self.body = body


_TOOL_PARSE_RE = re.compile(r"parsing failed|tool_use_failed|failed_generation|failed to parse tool|could not be parsed", re.I)


@dataclass
class Usage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None  # None when the provider does not return it
    total_tokens: int | None = None

    def to_dict(self) -> dict[str, int | None]:
        return {"prompt_tokens": self.prompt_tokens, "completion_tokens": self.completion_tokens,
                "reasoning_tokens": self.reasoning_tokens, "total_tokens": self.total_tokens}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Usage":
        return cls(d.get("prompt_tokens"), d.get("completion_tokens"),
                   d.get("reasoning_tokens"), d.get("total_tokens"))


@dataclass
class ToolCall:
    id: str | None
    name: str
    arguments_raw: str                 # exactly what the model sent
    arguments: dict[str, Any] | None   # parsed JSON object, None if it did not parse to an object
    parse_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "arguments_raw": self.arguments_raw,
                "arguments": self.arguments, "parse_error": self.parse_error}


@dataclass
class LLMResult:
    text: str | None
    tool_calls: list[ToolCall]
    raw: dict[str, Any]
    usage: Usage
    latency_s: float
    cache_hit: bool
    provider: str
    model: str
    rate_limits: dict[str, str] = field(default_factory=dict)
    model_error: str | None = None   # set when the model's tool call was rejected as unparseable (never cached)
    near_ctx_limit: bool = False     # prompt_tokens >= 95% of the role's configured context (silent-truncation risk)

    @property
    def reasoning_chars(self) -> int | None:
        """Length of the reasoning text some servers (Ollama) return next to the answer; None if absent.
        Used to estimate reasoning tokens when the server folds them into completion_tokens."""
        try:
            r = self.raw["choices"][0]["message"].get("reasoning")
        except (KeyError, IndexError, TypeError, AttributeError):
            return None
        return len(r) if isinstance(r, str) else None

    @property
    def finish_reason(self) -> str | None:
        try:
            return self.raw["choices"][0].get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            return None


# --------------------------------------------------------------------------- parsing

def parse_usage(usage_obj: Any) -> Usage:
    """Read usage from an SDK object or dict; missing fields stay None."""
    if usage_obj is None:
        return Usage()
    d = usage_obj if isinstance(usage_obj, dict) else usage_obj.model_dump()
    details = d.get("completion_tokens_details") or {}
    reasoning = details.get("reasoning_tokens") if isinstance(details, dict) else None
    return Usage(d.get("prompt_tokens"), d.get("completion_tokens"), reasoning, d.get("total_tokens"))


def parse_tool_calls(message: Any) -> list[ToolCall]:
    calls: list[ToolCall] = []
    for tc in (getattr(message, "tool_calls", None) or []):
        fn = getattr(tc, "function", None)
        if fn is None:  # e.g. a custom tool call: not a function call, reported, never raised
            kind = getattr(tc, "type", None) or "unknown"
            calls.append(ToolCall(getattr(tc, "id", None), str(kind), "", None,
                                  f"unsupported tool call type {kind!r} (only function calls are handled)"))
            continue
        raw = fn.arguments or ""
        parsed: dict[str, Any] | None = None
        err: str | None = None
        try:
            value = json.loads(raw) if raw.strip() else {}
            if isinstance(value, dict):
                parsed = value
            else:
                err = "arguments JSON is not an object"
        except json.JSONDecodeError as e:
            err = f"invalid JSON: {e.msg}"
        calls.append(ToolCall(getattr(tc, "id", None), fn.name, raw, parsed, err))
    return calls


_RATE_PREFIXES = ("x-ratelimit-",)


def parse_rate_limit_headers(headers: Any) -> dict[str, str]:
    """Keep `x-ratelimit-*` and `retry-after` headers verbatim (lowercased names)."""
    out: dict[str, str] = {}
    if headers is None:
        return out
    for k, v in dict(headers).items():
        lk = str(k).lower()
        if lk.startswith(_RATE_PREFIXES) or lk == "retry-after":
            out[lk] = str(v)
    return out


_DURATION_RE = re.compile(r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m(?!s))?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?$")


def parse_duration_s(text: str | None) -> float | None:
    """'7.66s' / '2m59.56s' / '1h2m' / '30' (plain seconds) -> seconds; None if unparseable."""
    if not text:
        return None
    text = text.strip()
    try:
        return float(text)
    except ValueError:
        pass
    m = _DURATION_RE.fullmatch(text)
    if not m or not any(m.groups()):
        return None
    h, mi, s, ms = (float(g) if g else 0.0 for g in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


# --------------------------------------------------------------------------- cache

def cache_path() -> Path:
    return Path(os.environ.get(CACHE_PATH_ENV) or DEFAULT_CACHE_PATH)


def _connect() -> sqlite3.Connection:
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000)
    conn.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA journal_mode=WAL")  # readers and one writer do not block each other
    conn.execute(
        "CREATE TABLE IF NOT EXISTS llm_cache ("
        "key TEXT PRIMARY KEY, created_at REAL NOT NULL, provider TEXT, model TEXT, "
        "text TEXT, tool_calls TEXT, raw TEXT, usage TEXT, latency_s REAL)"
    )
    return conn


def make_cache_key(provider: str, base_url: str, model: str, messages: list[dict],
                   tools: list[dict] | None, params: dict[str, Any],
                   local_server: dict[str, Any] | None = None) -> str:
    """`local_server` = {"digest", "num_ctx"} of the local model server (None for hosted roles)."""
    payload = {"v": CACHE_SCHEMA_VERSION, "provider": provider, "base_url": base_url, "model": model,
               "messages": messages, "tools": tools,
               "params": {k: v for k, v in params.items() if v is not None}}
    if local_server is not None:
        payload["server"] = {"model_digest": local_server.get("digest"), "num_ctx": local_server.get("num_ctx")}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cache_get(key: str) -> LLMResult | None:
    with _connect() as conn:
        row = conn.execute("SELECT provider, model, text, tool_calls, raw, usage, latency_s "
                           "FROM llm_cache WHERE key=?", (key,)).fetchone()
    conn.close()
    if row is None:
        return None
    provider, model, text, tool_calls, raw, usage, latency = row
    return LLMResult(
        text=text,
        tool_calls=[ToolCall(**tc) for tc in json.loads(tool_calls)],
        raw=json.loads(raw),
        usage=Usage.from_dict(json.loads(usage)),
        latency_s=latency,
        cache_hit=True,
        provider=provider,
        model=model,
        rate_limits={},  # headers describe a live call; none was made
    )


def _cache_put(key: str, r: LLMResult) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO llm_cache VALUES (?,?,?,?,?,?,?,?,?)",
            (key, time.time(), r.provider, r.model, r.text,
             json.dumps([tc.to_dict() for tc in r.tool_calls]),
             json.dumps(r.raw), json.dumps(r.usage.to_dict()), r.latency_s))
    conn.close()


# --------------------------------------------------------------------------- neurons (Cloudflare)

def neurons(prompt_tokens: int | None, completion_tokens: int | None) -> float:
    return ((prompt_tokens or 0) * NEURONS_PER_M_INPUT + (completion_tokens or 0) * NEURONS_PER_M_OUTPUT) / 1_000_000


def _utc_day() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _neuron_table() -> sqlite3.Connection:
    conn = _connect()
    conn.execute("CREATE TABLE IF NOT EXISTS neuron_usage (day TEXT PRIMARY KEY, neurons REAL NOT NULL)")
    return conn


def neurons_used(day: str | None = None) -> float:
    conn = _neuron_table()
    with conn:
        row = conn.execute("SELECT neurons FROM neuron_usage WHERE day=?", (day or _utc_day(),)).fetchone()
    conn.close()
    return row[0] if row else 0.0


def _add_neurons(amount: float) -> None:
    conn = _neuron_table()
    with conn:
        conn.execute("INSERT INTO neuron_usage VALUES (?, ?) "
                     "ON CONFLICT(day) DO UPDATE SET neurons = neurons + excluded.neurons", (_utc_day(), amount))
    conn.close()


# --------------------------------------------------------------------------- client

_clients: dict[tuple[str, str], OpenAI] = {}


def _make_client(base_url: str, api_key: str, timeout: float) -> OpenAI:
    # max_retries=0: retries are done here, so they are logged and counted.
    return OpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=timeout)


def _get_client(base_url: str, api_key: str, timeout: float) -> OpenAI:
    k = (base_url, f"{timeout}")
    if k not in _clients:
        _clients[k] = _make_client(base_url, api_key, timeout)
    return _clients[k]


# TODO(M3): Gemini's daily-limit 429 wording is unchecked (this regex is written from Groq's wording).
# Fix before the M3 judge run.
_DAILY_RE = re.compile(r"per day|perday|\(rpd\)|\(tpd\)|requests per day|tokens per day|daily free allocation", re.I)
_TRY_AGAIN_RE = re.compile(r"try again in ([0-9hms.]*[0-9hms])", re.I)


def _error_message(exc: openai.APIStatusError) -> str:
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error", body)
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])
    return str(exc)


def _headers_of(exc: openai.APIStatusError) -> dict[str, str]:
    resp = getattr(exc, "response", None)
    return parse_rate_limit_headers(getattr(resp, "headers", None))


def is_daily_limit(exc: openai.APIStatusError) -> bool:
    return bool(_DAILY_RE.search(_error_message(exc)))


def _retry_delay(exc: openai.APIStatusError, attempt: int) -> float:
    hdr = _headers_of(exc).get("retry-after")
    secs = parse_duration_s(hdr)
    if secs is not None:
        return min(secs, BACKOFF_CAP_S * 5)
    return min(BACKOFF_BASE_S * (2 ** attempt), BACKOFF_CAP_S)


def _request(client: OpenAI, kwargs: dict[str, Any], role_name: str,
             max_tries: int = MAX_TRIES) -> tuple[Any, dict[str, str]]:
    """Send one request with retries. Returns (parsed completion, rate-limit headers).

    Raises DailyLimitReached, _ToolParseFailure (model failure), TransportError
    (connection/timeout/5xx/429 after retries) or the SDK's APIStatusError (other 4xx)."""
    global request_count
    model = kwargs.get("model")
    for attempt in range(max_tries):
        request_count += 1
        last = attempt >= max_tries - 1
        try:
            raw = client.chat.completions.with_raw_response.create(**kwargs)
            return raw.parse(), parse_rate_limit_headers(raw.headers)
        except openai.APIStatusError as exc:
            status = exc.status_code
            exc = _mask_error(exc)
            if status == 429 and is_daily_limit(exc):
                reset = _headers_of(exc).get("retry-after")
                m = _TRY_AGAIN_RE.search(_error_message(exc))
                reset = reset or (m.group(1) if m else None)
                raise DailyLimitReached(
                    f"Daily limit reached for {model} (role {role_name}); "
                    f"reset in {reset or 'unknown'}.", reset=reset) from exc
            # TODO(M3): Gemini tool-parse 400s are not recognised here (Groq wording only). Fix before the M3 judge run.
            if status == 400 and kwargs.get("tools") and _TOOL_PARSE_RE.search(_error_message(exc)):
                raise _ToolParseFailure(_error_message(exc), getattr(exc, "body", None)) from None
            if status == 429 or status >= 500:
                if last:
                    raise TransportError(f"HTTP {status} from {model} (role {role_name}) after "
                                         f"{max_tries} tries: {_error_message(exc)[:200]}", status) from None
                delay = _retry_delay(exc, attempt)
                logger.warning("LLM call %s (role %s) got HTTP %s; retry %d/%d in %.1fs",
                               model, role_name, status, attempt + 1, max_tries - 1, delay)
                _sleep(delay)
                continue
            raise exc from None
        except openai.APIConnectionError as exc:  # includes APITimeoutError
            if last:
                raise TransportError(f"{type(exc).__name__} calling {model} (role {role_name}) after "
                                     f"{max_tries} tries: {mask_secrets(str(exc))}") from None
            delay = min(BACKOFF_BASE_S * (2 ** attempt), BACKOFF_CAP_S)
            logger.warning("LLM call %s (role %s) %s; retry %d/%d in %.1fs",
                           model, role_name, type(exc).__name__, attempt + 1, max_tries - 1, delay)
            _sleep(delay)
    raise AssertionError("unreachable")


def _apply_ctx_guard(result: LLMResult, cfg: RoleConfig) -> LLMResult:
    """Flag (and warn about) prompts that fill the configured context: Ollama truncates silently.
    Skipped when the role has no configured context (hosted roles) or the server did not report
    prompt_tokens. Recomputed on cache hits so the flag always reflects the current setting."""
    num_ctx = cfg.resolved_num_ctx()
    used = result.usage.prompt_tokens
    result.near_ctx_limit = bool(num_ctx and used is not None and used >= NEAR_CTX_FRACTION * num_ctx)
    if result.near_ctx_limit:
        logger.warning("role %s: prompt_tokens=%s is >= %d%% of the configured context (%s tokens); "
                       "the server may truncate this prompt", cfg.name, used, round(NEAR_CTX_FRACTION * 100), num_ctx)
    return result


_ctx_verified: set[tuple[str, str, str]] = set()  # (role, base_url, model) whose num_ctx matched the server


def _local_server_info(cfg: RoleConfig, base_url: str, model: str) -> dict[str, Any] | None:
    """Digest + real num_ctx of the local Ollama model (None for hosted roles). Read once per process
    by core.serving. For a local role with DECIDER_/JUDGE_LOCAL_NUM_CTX set, the first call also
    checks that the server really runs with that context: a mismatch raises ConfigError, no call made."""
    if cfg.provider != "local":
        return None
    info = serving.ollama_model_info(base_url, model)
    configured = cfg.resolved_num_ctx()
    checked = (cfg.name, base_url, model)
    if configured is not None and checked not in _ctx_verified:
        actual = info.get("num_ctx")
        if actual is None:
            logger.warning("role %s: cannot read num_ctx of %s from the server (%s); sync check skipped",
                           cfg.name, model, info.get("error", "not reported"))
        elif actual != configured:
            raise ConfigError(
                f"{cfg.num_ctx_env}={configured} but the server runs {model!r} with num_ctx={actual}. "
                f"Make them match (PARAMETER num_ctx in the Modelfile, then `ollama create`, or fix the env var).")
        else:
            _ctx_verified.add(checked)
    return info


def call_llm(role: str | RoleConfig, messages: list[dict], tools: list[dict] | None = None,
             *, bypass_cache: bool = False, **overrides: Any) -> LLMResult:
    """Call an LLM role. `overrides` may include `model` (replaces the role's model),
    `timeout` and `max_tries` (neither is part of the cache key) and any request param (temperature,
    reasoning_effort, max_tokens, tool_choice, ...). A None override removes the param."""
    cfg = get_role(role) if isinstance(role, str) else role
    model = overrides.pop("model", None) or cfg.resolved_model()
    timeout = overrides.pop("timeout", DEFAULT_TIMEOUT_S)
    max_tries = overrides.pop("max_tries", MAX_TRIES)  # not a request param, not in the cache key
    base_url = cfg.resolved_base_url()
    params = {**cfg.params, **overrides}
    params = {k: v for k, v in params.items() if v is not None}
    validate_effort(cfg.provider, params.get("reasoning_effort"), cfg.name)

    local_server = _local_server_info(cfg, base_url, model)
    key = make_cache_key(cfg.provider, base_url, model, messages, tools, params, local_server)
    if not bypass_cache:
        hit = _cache_get(key)
        if hit is not None:
            return _apply_ctx_guard(hit, cfg)

    metered = cfg.provider == "cloudflare"
    if metered and neurons_used() >= NEURON_STOP:
        raise DailyLimitReached(f"Local neuron count reached {NEURON_STOP} for {_utc_day()} UTC "
                                f"(role {cfg.name}); no call made.", reset="00:00 UTC")
    client = _get_client(base_url, cfg.resolved_api_key(), timeout)
    kwargs: dict[str, Any] = {"model": model, "messages": messages, **params}
    if tools:
        kwargs["tools"] = tools

    t0 = time.perf_counter()
    try:
        completion, rate_limits = _request(client, kwargs, cfg.name, max_tries)
    except _ToolParseFailure as e:
        # Model failure, not transport: returned as an invalid result and never cached.
        return LLMResult(text=None, tool_calls=[], raw={"error": e.body}, usage=Usage(),
                         latency_s=time.perf_counter() - t0, cache_hit=False, provider=cfg.provider,
                         model=model, rate_limits={}, model_error=f"provider rejected tool call: {e}"[:300])
    latency = time.perf_counter() - t0
    if metered:
        u = parse_usage(completion.usage)
        _add_neurons(neurons(u.prompt_tokens, u.completion_tokens))

    if not completion.choices:  # e.g. a content filter: a failed answer, not an exception
        return LLMResult(text=None, tool_calls=[], raw=completion.model_dump(), usage=parse_usage(completion.usage),
                         latency_s=latency, cache_hit=False, provider=cfg.provider, model=model,
                         rate_limits=rate_limits, model_error="empty_choices")
    msg = completion.choices[0].message
    result = LLMResult(
        text=msg.content,
        tool_calls=parse_tool_calls(msg),
        raw=completion.model_dump(),
        usage=parse_usage(completion.usage),
        latency_s=latency,
        cache_hit=False,
        provider=cfg.provider,
        model=model,
        rate_limits=rate_limits,
    )
    cut_off = result.finish_reason == "length" and not result.tool_calls
    if not bypass_cache and not cut_off:  # a max_tokens cut-off with no tool call is never cached
        _cache_put(key, result)
    return _apply_ctx_guard(result, cfg)
