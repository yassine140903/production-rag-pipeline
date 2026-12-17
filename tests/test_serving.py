"""core.serving: where a call was served + Ollama PROCESSOR split (no network)."""
import io
import json

import pytest

from core import serving


def test_processor_split_formats_like_ollama_ps():
    assert serving.processor_split(7117639515, 2299380367) == "68%/32% CPU/GPU"
    assert serving.processor_split(100, 100) == "100% GPU"
    assert serving.processor_split(100, 0) == "100% CPU"
    assert serving.processor_split(None, 5) == "unknown"
    assert serving.processor_split(100, 500) == "100% GPU"  # vram clamped to size


def test_serving_host_loopback_uses_machine_name(monkeypatch):
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    h = serving.serving_host("http://localhost:11434/v1")
    assert h == {"url_host": "localhost", "machine": "BOX", "base_url": "http://localhost:11434/v1"}


def test_serving_host_remote_keeps_url_host(monkeypatch):
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    h = serving.serving_host("https://api.groq.com/openai/v1")
    assert h["machine"] == "api.groq.com" and h["url_host"] == "api.groq.com"


def _fake_urlopen(payload=None, exc=None, routes=None):
    """Fake urlopen. `routes` maps a URL to its payload; every requested URL is recorded in f.urls."""
    def f(req, timeout=None):
        url = req if isinstance(req, str) else req.full_url
        f.url = url
        f.urls.append(url)
        f.bodies.append(None if isinstance(req, str) or req.data is None else json.loads(req.data))
        if exc:
            raise exc
        return io.BytesIO(json.dumps(routes[url] if routes is not None else payload).encode())
    f.urls, f.bodies = [], []
    return f


def test_ollama_ps_reads_api_ps(monkeypatch):
    fake = _fake_urlopen({"models": [{"name": "m:latest", "size": 100, "size_vram": 32, "context_length": 4096}]})
    monkeypatch.setattr(serving.urllib.request, "urlopen", fake)
    out = serving.ollama_ps("http://localhost:11434/v1")
    assert fake.url == "http://localhost:11434/api/ps"
    assert out == [{"name": "m:latest", "size_bytes": 100, "size_vram_bytes": 32,
                    "processor": "68%/32% CPU/GPU", "context": 4096}]


def test_ollama_ps_none_for_non_ollama_and_error_recorded(monkeypatch):
    monkeypatch.setattr(serving.urllib.request, "urlopen", _fake_urlopen({"object": "list"}))
    assert serving.ollama_ps("http://x/v1") is None
    monkeypatch.setattr(serving.urllib.request, "urlopen", _fake_urlopen(exc=OSError("down")))
    assert "error" in serving.ollama_ps("http://x/v1")


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(serving, "_MODEL_INFO", {})


def test_serving_record_can_skip_probe(monkeypatch):
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    rec = serving.serving_record("https://api.groq.com/openai/v1", probe_ollama=False)
    assert rec["ollama_ps"] is None and rec["serving_host"]["machine"] == "api.groq.com"


# ------------------------------------------------------------------ URL parsing (fix 10)

@pytest.mark.parametrize("url,root", [
    ("http://localhost:11434/v1", "http://localhost:11434"),
    ("http://localhost:11434/v1/", "http://localhost:11434"),
    ("https://generativelanguage.googleapis.com/v1beta/openai/", "https://generativelanguage.googleapis.com"),
    ("http://10.0.0.5:11434/some/v1/path", "http://10.0.0.5:11434"),
    ("http://localhost:11434", "http://localhost:11434"),
])
def test_ollama_root_from_scheme_host_port(url, root):
    assert serving.ollama_root(url) == root


def test_ollama_root_rejects_urls_without_host():
    assert serving.ollama_root("localhost:11434/v1") is None
    assert serving.ollama_root("not a url") is None
    assert serving.ollama_root("/v1") is None


def test_ollama_ps_uses_parsed_root_for_v1beta(monkeypatch):
    fake = _fake_urlopen({"object": "list"})
    monkeypatch.setattr(serving.urllib.request, "urlopen", fake)
    serving.ollama_ps("http://localhost:11434/v1beta/openai/")
    assert fake.url == "http://localhost:11434/api/ps"


# ------------------------------------------------------------------ local-only probe (fix 11)

def test_hosted_urls_are_never_probed(monkeypatch):
    fake = _fake_urlopen({"models": []})
    monkeypatch.setattr(serving.urllib.request, "urlopen", fake)
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    for url in ("https://api.groq.com/openai/v1", "https://generativelanguage.googleapis.com/v1beta/openai/"):
        rec = serving.serving_record(url)
        assert rec["ollama_ps"] is None
    assert fake.urls == []  # no request at all


def test_local_hosts_are_probed(monkeypatch):
    fake = _fake_urlopen({"models": []})
    monkeypatch.setattr(serving.urllib.request, "urlopen", fake)
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    for url in ("http://localhost:11434/v1", "http://127.0.0.1:11434/v1", "http://[::1]:11434/v1", "http://box:11434/v1"):
        assert serving.serving_record(url)["ollama_ps"] == []
    assert len(fake.urls) == 4


def test_is_local_host(monkeypatch):
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    assert serving.is_local_host("localhost") and serving.is_local_host("BOX") and serving.is_local_host("::1")
    assert not serving.is_local_host("api.groq.com") and not serving.is_local_host("192.168.1.9")
    assert not serving.is_local_host(None) and not serving.is_local_host("")


# ------------------------------------------------------------------ model info (digest + num_ctx)

SHOW = {"serving_context_length": 16384, "parameters": "num_ctx                        16384\nstop  \"<turn|>\""}
TAGS = {"models": [{"name": "m:latest", "model": "m:latest", "digest": "abc123"},
                   {"name": "other:latest", "digest": "zzz"}]}
ROUTES = {"http://localhost:11434/api/show": SHOW, "http://localhost:11434/api/tags": TAGS}


def test_model_info_reads_digest_and_num_ctx_once(monkeypatch):
    fake = _fake_urlopen(routes=ROUTES)
    monkeypatch.setattr(serving.urllib.request, "urlopen", fake)
    a = serving.ollama_model_info("http://localhost:11434/v1", "m")
    assert a == {"digest": "abc123", "num_ctx": 16384}
    assert fake.bodies[0] == {"model": "m"}
    n = len(fake.urls)
    assert serving.ollama_model_info("http://localhost:11434/v1", "m") == a
    assert len(fake.urls) == n  # cached: no further requests


def test_model_info_num_ctx_falls_back_to_parameters(monkeypatch):
    routes = {**ROUTES, "http://localhost:11434/api/show": {"parameters": "num_ctx    4096"}}
    monkeypatch.setattr(serving.urllib.request, "urlopen", _fake_urlopen(routes=routes))
    assert serving.ollama_model_info("http://localhost:11434/v1", "m")["num_ctx"] == 4096


def test_model_info_failure_is_recorded_not_cached(monkeypatch):
    monkeypatch.setattr(serving.urllib.request, "urlopen", _fake_urlopen(exc=OSError("down")))
    info = serving.ollama_model_info("http://localhost:11434/v1", "m")
    assert info["digest"] is None and info["num_ctx"] is None and "error" in info
    monkeypatch.setattr(serving.urllib.request, "urlopen", _fake_urlopen(routes=ROUTES))
    assert serving.ollama_model_info("http://localhost:11434/v1", "m")["digest"] == "abc123"  # re-probed


def test_model_info_unknown_model_has_no_digest(monkeypatch):
    monkeypatch.setattr(serving.urllib.request, "urlopen", _fake_urlopen(routes=ROUTES))
    info = serving.ollama_model_info("http://localhost:11434/v1", "nope")
    assert info["digest"] is None
