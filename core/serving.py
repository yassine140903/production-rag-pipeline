"""Where a model call was served, recorded on every spike / eval output record.

`serving_record(base_url)` returns:
  serving_host : {"url_host", "machine", "base_url"}
                 url_host is the host in the base URL; machine is this computer's hostname when
                 the URL host is loopback (the server is then this very machine), else the URL host.
  ollama_ps    : the PROCESSOR split of the loaded model(s) as `ollama ps` prints it, measured via
                 Ollama's /api/ps (size vs size_vram). None when the endpoint is not an Ollama server.

Nothing here raises: a failed probe is recorded as {"error": ...} so a run is never lost to it.
"""
from __future__ import annotations

import json
import socket
import urllib.request
from typing import Any
from urllib.parse import urlparse

_LOOPBACK = {"localhost", "127.0.0.1", "::1"}


def serving_host(base_url: str) -> dict[str, str]:
    host = urlparse(base_url).hostname or ""
    machine = socket.gethostname() if host in _LOOPBACK else host
    return {"url_host": host, "machine": machine, "base_url": base_url}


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


def ollama_ps(base_url: str, timeout: float = 5.0) -> list[dict[str, Any]] | dict[str, str] | None:
    """Loaded models and their CPU/GPU split. None if the server is not Ollama."""
    root = base_url.split("/v1")[0].rstrip("/")
    try:
        with urllib.request.urlopen(root + "/api/ps", timeout=timeout) as r:
            data = json.loads(r.read())
    except Exception as e:  # noqa: BLE001 - recorded, not raised
        return {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    models = data.get("models") if isinstance(data, dict) else None
    if models is None:
        return None
    return [{"name": m.get("name"), "size_bytes": m.get("size"), "size_vram_bytes": m.get("size_vram"),
             "processor": processor_split(m.get("size"), m.get("size_vram")),
             "context": m.get("context_length")} for m in models]


def serving_record(base_url: str, probe_ollama: bool = True) -> dict[str, Any]:
    return {"serving_host": serving_host(base_url),
            "ollama_ps": ollama_ps(base_url) if probe_ollama else None}
