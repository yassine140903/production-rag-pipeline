"""core.serving: where a call was served + Ollama PROCESSOR split (no network)."""
import io
import json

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


def _fake_urlopen(payload=None, exc=None):
    def f(url, timeout=None):
        f.url = url
        if exc:
            raise exc
        return io.BytesIO(json.dumps(payload).encode())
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


def test_serving_record_can_skip_probe(monkeypatch):
    monkeypatch.setattr(serving.socket, "gethostname", lambda: "BOX")
    rec = serving.serving_record("https://api.groq.com/openai/v1", probe_ollama=False)
    assert rec["ollama_ps"] is None and rec["serving_host"]["machine"] == "api.groq.com"
