"""Where a model call was served, recorded on every spike / eval output record, plus what the
local Ollama server really runs (model digest, context window).

`serving_record(base_url)` returns:
  serving_host : {"url_host", "machine", "base_url"}
                 url_host is the host in the base URL; machine is this computer's hostname when
                 the URL host is this machine (loopback or its own name), else the URL host.
  ollama_ps    : the PROCESSOR split of the loaded model(s) as `ollama ps` prints it, measured via
                 Ollama's /api/ps (size vs size_vram). None when the host is not local or the
                 endpoint is not an Ollama server. Hosted URLs are never probed.

`ollama_model_info(base_url, model)` reads the model digest (/api/tags) and the real context window
(/api/show) once per process; the llm cache key and the num_ctx sync check use it.

Nothing here raises: a failed probe is recorded as {"error": ...} (or None values) so a run is never
lost to it.
"""
from __future__ import annotations

import json
import re
import socket
import urllib.request
from typing import Any
from urllib.parse import urlparse

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}

# (ollama root, model) -> {"digest", "num_ctx"}; only complete lookups are kept.
_MODEL_INFO: dict[tuple[str, str], dict[str, Any]] = {}


def _own_names() -> set[str]:
    try:
        return {socket.gethostname().lower()}
    except OSError:
        return set()


def is_local_host(host: str | None) -> bool:
    """True for loopback addresses and this machine's own hostname."""
    if not host:
        return False
    h = host.strip("[]").lower()
    return h in _LOOPBACK or h in _own_names()


def serving_host(base_url: str) -> dict[str, str]:
    host = urlparse(base_url).hostname or ""
    machine = socket.gethostname() if is_local_host(host) else host
    shown = re.sub(r"(/accounts/)[^/]+", r"\1<account>", base_url)  # Cloudflare's URL holds the account ID
    return {"url_host": host, "machine": machine, "base_url": shown}


def ollama_root(base_url: str) -> str | None:
    """scheme://host[:port] of a base URL, whatever path follows ('/v1', '/v1beta/openai/', ...)."""
    p = urlparse(base_url)
    if not p.scheme or not p.netloc:
        return None
    return f"{p.scheme}://{p.netloc}"


def processor_split(size: int | None, size_vram: int | None) -> str:
    """Format like `ollama ps` PROCESSOR: '100% GPU', '100% CPU' or 'NN%/MM% CPU/GPU'."""
    if not size:
        return "unknown"
    vram = max(0, min(size_vram or 0, size))
    gpu = round(100 * vram / size)
    if gpu >= 100:
        return "100% GPU"
    if gpu <= 0:
        return "100% CPU"
    return f"{100 - gpu}%/{gpu}% CPU/GPU"


def _http_json(url: str, body: dict | None = None, timeout: float = 5.0) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ollama_ps(base_url: str, timeout: float = 5.0) -> list[dict[str, Any]] | dict[str, str] | None:
    """Loaded models and their CPU/GPU split. None if the URL is unusable or the server is not Ollama."""
    root = ollama_root(base_url)
    if root is None:
        return None
    try:
        data = _http_json(root + "/api/ps", timeout=timeout)
    except Exception as e:  # noqa: BLE001 - recorded, not raised
        return {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    models = data.get("models") if isinstance(data, dict) else None
    if models is None:
        return None
    return [{"name": m.get("name"), "size_bytes": m.get("size"), "size_vram_bytes": m.get("size_vram"),
             "processor": processor_split(m.get("size"), m.get("size_vram")),
             "context": m.get("context_length")} for m in models]


def _parse_num_ctx(show: dict[str, Any]) -> int | None:
    """The context the server serves this model with: `serving_context_length`, else the
    `num_ctx` line of the persisted parameters."""
    val = show.get("serving_context_length")
    if isinstance(val, int) and val > 0:
        return val
    for line in str(show.get("parameters") or "").splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == "num_ctx" and parts[1].isdigit():
            return int(parts[1])
    return None


def ollama_model_info(base_url: str, model: str, timeout: float = 5.0) -> dict[str, Any]:
    """{"digest", "num_ctx"} of `model` on the Ollama server at `base_url`, read once per process.

    digest: manifest digest from /api/tags (/api/show has none); num_ctx: from /api/show.
    A value that cannot be read is None (and "error" says why); only complete lookups are cached,
    so a server that was down is probed again on the next call."""
    root = ollama_root(base_url)
    if root is None:
        return {"digest": None, "num_ctx": None, "error": "base URL has no scheme/host"}
    key = (root, model)
    if key in _MODEL_INFO:
        return _MODEL_INFO[key]
    info: dict[str, Any] = {"digest": None, "num_ctx": None}
    try:
        info["num_ctx"] = _parse_num_ctx(_http_json(root + "/api/show", {"model": model}, timeout))
        wanted = {model, model if ":" in model else model + ":latest"}
        for m in _http_json(root + "/api/tags", timeout=timeout).get("models", []):
            if m.get("name") in wanted or m.get("model") in wanted:
                info["digest"] = m.get("digest")
                break
    except Exception as e:  # noqa: BLE001 - recorded, not raised
        info["error"] = f"{type(e).__name__}: {str(e)[:120]}"
    if info["digest"] is not None and info["num_ctx"] is not None:
        _MODEL_INFO[key] = info
    return info


def serving_record(base_url: str, probe_ollama: bool = True) -> dict[str, Any]:
    """serving_host + Ollama split. Hosted (non-local) URLs are never probed."""
    local = is_local_host(urlparse(base_url).hostname)
    return {"serving_host": serving_host(base_url),
            "ollama_ps": ollama_ps(base_url) if (probe_ollama and local) else None}
