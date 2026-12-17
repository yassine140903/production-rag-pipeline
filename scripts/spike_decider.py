"""Decider spike (M1, D10): MECHANICS only - valid tool calls, speed, tokens.

Does NOT measure accuracy: no "correct action" rate is computed or printed.

Usage:
    python scripts/spike_decider.py --only hosted            # Groq (<= 25 calls, role default effort)
    python scripts/spike_decider.py --only local             # every DECIDER_LOCAL_MODELS entry, effort none then high
    python scripts/spike_decider.py --only local --effort high
    python scripts/spike_decider.py --summary-only           # reprint stored results, no calls

Only MODEL failures (no tool call, malformed call, provider "parsing failed") count as invalid.
Transport/server failures (connection, timeout, 5xx after retries) get their own column and are
excluded from the valid/invalid tally; any prompt that ends as one is flagged in the summary.

Results are merged into results/spike_decider.json (rows of models not re-run are kept).
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import llm, serving  # noqa: E402
from core.config import ConfigError, decider_local_models, get_role  # noqa: E402

QUESTIONS_PATH = ROOT / "data" / "spike_questions.json"
RESULTS_PATH = ROOT / "results" / "spike_decider.json"

SYSTEM_PROMPT = (
    "You are the decision step of a GDPR assistant. Your knowledge source is the "
    "text of the GDPR (articles 1–99). For the user's question, call exactly one "
    "tool: search to look up GDPR articles, ask_clarification if one missing fact "
    "decides the answer, decline if the question is outside the GDPR text or asks "
    "for advice on a specific dispute, or answer only if you already have the "
    "articles you need."
)

GROQ_MAX_CALLS = 25          # per Groq model, retries included (free tier ~100 RPD/model)
GROQ_FALLBACK_INTERVAL_S = 7.0
LOCAL_TIMEOUT_S = 600        # first call may include model load time
GATE_VALID = 18              # D10: local model needs >= 18/20 valid


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required, "additionalProperties": False}}}


TOOLS = [
    _fn("search", "Search the GDPR text.",
        {"query": {"type": "string"},
         "article_filter": {"anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "null"}]}},
        ["query"]),
    _fn("ask_clarification", "Ask the user for the one missing fact.",
        {"question": {"type": "string"}}, ["question"]),
    _fn("decline", "Decline to answer.",
        {"reason": {"type": "string"}}, ["reason"]),
    _fn("answer", "Answer now, citing the articles already seen.",
        {"citations": {"type": "array", "items": {"type": "string"}}}, ["citations"]),
]
SCHEMAS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}


# ------------------------------------------------------------------ validation

def _type_ok(schema: dict, value) -> bool:
    if "anyOf" in schema:
        return any(_type_ok(s, value) for s in schema["anyOf"])
    t = schema.get("type")
    if t == "string":
        return isinstance(value, str)
    if t == "null":
        return value is None
    if t == "array":
        return isinstance(value, list) and all(_type_ok(schema.get("items", {}), v) for v in value)
    return False


def validate_call(tool_calls, text, model_error: str | None = None) -> tuple[bool, str | None, str | None]:
    """-> (valid, invalid_reason, tool_name)."""
    if model_error:
        return False, model_error, None
    if not tool_calls:
        return False, "plain text, no tool call" if text else "empty response", None
    if len(tool_calls) > 1:
        return False, f"{len(tool_calls)} tool calls", None
    tc = tool_calls[0]
    if tc.name not in SCHEMAS:
        return False, f"unknown tool {tc.name!r}", tc.name
    if tc.arguments is None:
        return False, f"bad JSON arguments ({tc.parse_error})", tc.name
    schema = SCHEMAS[tc.name]
    props = schema["properties"]
    for key in schema["required"]:
        if key not in tc.arguments:
            return False, f"schema mismatch: missing required {key!r}", tc.name
    for key, val in tc.arguments.items():
        if key not in props:
            return False, f"schema mismatch: unexpected argument {key!r}", tc.name
        if not _type_ok(props[key], val):
            return False, f"schema mismatch: {key!r} has wrong type", tc.name
    return True, None, tc.name


# ------------------------------------------------------------------ pacing

def interval_from_headers(headers: dict[str, str]) -> tuple[float, str]:
    """Seconds between calls. Uses a per-minute REQUEST limit only if a header states it
    explicitly (name mentions 'minute'); otherwise the 7 s fallback."""
    for k, v in headers.items():
        if "limit-requests" in k and "minute" in k:
            try:
                return 60.0 / float(v) + 0.5, f"{k}={v}"
            except ValueError:
                pass
    return GROQ_FALLBACK_INTERVAL_S, "no per-minute request limit in headers -> fallback"


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    if not s:
        return float("nan")
    k = (len(s) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


# ------------------------------------------------------------------ environment notes

def docker_state() -> str:
    try:
        out = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True, timeout=20)
        if out.returncode != 0:
            return "docker daemon not reachable"
        names = [n for n in out.stdout.split() if n]
        return f"UP ({len(names)} containers running: {', '.join(names)})" if names else "DOWN (no containers running)"
    except Exception as e:  # noqa: BLE001
        return f"unknown ({type(e).__name__})"


def estimate_reasoning_tokens(completion_tokens, reasoning_chars, visible_chars):
    """Ollama folds reasoning into completion_tokens and returns no separate count. Estimate it by
    splitting completion_tokens in proportion to characters (reasoning text vs answer + tool call).
    An ESTIMATE, stored in its own column; the API-reported reasoning_tokens stays None."""
    if completion_tokens is None or reasoning_chars is None:
        return None
    total = reasoning_chars + visible_chars
    return round(completion_tokens * reasoning_chars / total) if total else 0


# ------------------------------------------------------------------ run

WARMUP_QUESTION = "What does Article 17 of the GDPR cover?"  # throwaway; not in the question set


def run_model(label: str, role: str, model: str | None, questions: list[dict], hosted: bool,
              effort: str | None = None) -> dict:
    cfg = get_role(role)
    model_name = model or cfg.resolved_model()
    print(f"\n=== {label}  ({cfg.provider}, {model_name}, effort={effort or 'role default'}) ===", flush=True)
    env_notes = {}
    if not hosted:
        env_notes = {"docker": docker_state()}
        print(f"  docker: {env_notes['docker']}", flush=True)
    base_url = cfg.resolved_base_url()
    serve = serving.serving_host(base_url)
    print(f"  serving_host: {serve['machine']} ({serve['base_url']})", flush=True)
    rows: list[dict] = []
    first_headers: dict[str, str] = {}
    last_headers: dict[str, str] = {}
    interval, interval_src = (GROQ_FALLBACK_INTERVAL_S, "not yet known") if hosted else (0.0, "local: none")
    start_requests = llm.request_count
    consecutive_errors = 0
    aborted = None

    def overrides_for(used: int = 0) -> dict:
        o = {"model": model_name, "bypass_cache": True}
        if effort is not None:
            o["reasoning_effort"] = effort
        if hosted:
            o["max_tries"] = max(1, min(llm.MAX_TRIES, GROQ_MAX_CALLS - used))
        else:
            o["timeout"] = LOCAL_TIMEOUT_S
        return o

    warmup = None
    ps_start = None
    if not hosted:  # includes model load time; excluded from every number
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": WARMUP_QUESTION}]
        t = time.monotonic()
        try:
            w = llm.call_llm(role, msgs, tools=TOOLS, **overrides_for())
            warmup = {"ok": True, "seconds": round(time.monotonic() - t, 2), "latency_s": round(w.latency_s, 2)}
        except Exception as e:  # noqa: BLE001
            warmup = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
        print(f"  warm-up (excluded): {warmup}", flush=True)
        ps_start = serving.ollama_ps(base_url)  # model is loaded now
        print(f"  ollama ps after warm-up: {ps_start}", flush=True)
        if not warmup["ok"]:
            return {"label": label, "model_name": model_name, "provider": cfg.provider, "effort": effort,
                    "rows": [], "first_headers": {}, "last_headers": {}, "pacing": None, "http_requests": 0,
                    "aborted": f"warm-up failed: {warmup['error']}", "hosted": hosted, "env": env_notes,
                    "warmup": warmup, "serving_host": serve, "ollama_ps_start": serving.ollama_ps(base_url)}

    for i, q in enumerate(questions):
        used = llm.request_count - start_requests
        if hosted and used >= GROQ_MAX_CALLS:
            aborted = f"stopped: Groq call budget ({GROQ_MAX_CALLS}) used"
            break
        row = {"model": label, "model_name": model_name, "effort": effort, "question_id": q["id"],
               "valid": False, "invalid_reason": None, "transport_failure": None, "tool": None,
               "serving_host": serve, "ollama_ps": None, "reasoning_chars": None, "reasoning_tokens_est": None,
               "finish_reason": None, "capped_without_tool": False, "near_ctx_limit": False, "latency_s": None,
               "prompt_tokens": None, "completion_tokens": None, "reasoning_tokens": None, "total_tokens": None}
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": q["question"]}]
        t_start = time.monotonic()
        try:
            r = llm.call_llm(role, messages, tools=TOOLS, **overrides_for(used))
        except llm.DailyLimitReached as e:
            row["invalid_reason"] = f"DailyLimitReached: {e}"
            rows.append(row)
            aborted = row["invalid_reason"]
            print(f"  {q['id']}: {row['invalid_reason']}", flush=True)
            break
        except llm.TransportError as e:
            row["transport_failure"] = str(e)[:300]
            rows.append(row)
            consecutive_errors += 1
            print(f"  {q['id']}: TRANSPORT FAILURE (not counted): {row['transport_failure']}", flush=True)
            if consecutive_errors >= 3:
                aborted = "stopped after 3 consecutive transport failures"
                break
            continue
        except Exception as e:  # noqa: BLE001 - recorded, never silently dropped
            row["transport_failure"] = f"unexpected {type(e).__name__}: {str(e)[:250]}"
            rows.append(row)
            aborted = f"stopped on unexpected error: {row['transport_failure']}"
            print(f"  {q['id']}: {aborted}", flush=True)
            break
        consecutive_errors = 0
        ps = None if hosted else serving.ollama_ps(base_url)
        row["ollama_ps"] = ps
        valid, reason, tool = validate_call(r.tool_calls, r.text, r.model_error)
        capped = (r.finish_reason == "length") and not r.tool_calls
        row.update(valid=valid, invalid_reason=reason, tool=tool, finish_reason=r.finish_reason,
                   capped_without_tool=capped, near_ctx_limit=r.near_ctx_limit, latency_s=round(r.latency_s, 3),
                   prompt_tokens=r.usage.prompt_tokens, completion_tokens=r.usage.completion_tokens,
                   reasoning_tokens=r.usage.reasoning_tokens, total_tokens=r.usage.total_tokens,
                   reasoning_chars=r.reasoning_chars)
        visible = len(r.text or "") + sum(len(tc.name) + len(tc.arguments_raw) for tc in r.tool_calls)
        row["reasoning_tokens_est"] = estimate_reasoning_tokens(r.usage.completion_tokens, r.reasoning_chars, visible)
        rows.append(row)
        print(f"  {q['id']}: {'valid' if valid else 'INVALID (' + str(reason) + ')'}  "
              f"{r.latency_s:.1f}s  tok={r.usage.total_tokens} reasoning={r.usage.reasoning_tokens}"
              f"{' CAPPED' if capped else ''}", flush=True)
        if r.rate_limits:
            last_headers = r.rate_limits
            if not first_headers:
                first_headers = r.rate_limits
                if hosted:
                    interval, interval_src = interval_from_headers(first_headers)
                    print(f"  pacing: {interval:.1f}s between calls ({interval_src})", flush=True)
        elif hosted and not first_headers and i == 0:
            interval, interval_src = GROQ_FALLBACK_INTERVAL_S, "no headers returned -> fallback"
        if hosted and i < len(questions) - 1:
            wait = interval - (time.monotonic() - t_start)
            if wait > 0:
                time.sleep(wait)

    return {"label": label, "model_name": model_name, "provider": cfg.provider, "effort": effort, "rows": rows,
            "first_headers": first_headers, "last_headers": last_headers,
            "pacing": {"interval_s": interval, "source": interval_src} if hosted else None,
            "http_requests": llm.request_count - start_requests, "aborted": aborted, "hosted": hosted,
            "env": env_notes, "warmup": warmup, "serving_host": serve,
            "ollama_ps_start": ps_start, "ollama_ps_end": None if hosted else serving.ollama_ps(base_url)}


def _num(x):
    try:
        return float(str(x))
    except (TypeError, ValueError):
        return None


def projection_lines(headers: dict[str, str], mean_total_tokens: float | None) -> list[str]:
    """Projection from header values ONLY (D28): requests/day is the binding limit; the token
    counter is a per-minute pacing limit and says nothing about calls left today.
    Windows are inferred from the reset times (seconds -> per minute, hours -> per day)."""
    def find(prefix):
        for k, v in headers.items():
            if k.startswith(prefix):
                return v
        return None

    lim_req, rem_req = _num(find("x-ratelimit-limit-requests")), _num(find("x-ratelimit-remaining-requests"))
    reset_req = find("x-ratelimit-reset-requests")
    lim_tok, rem_tok = _num(find("x-ratelimit-limit-tokens")), _num(find("x-ratelimit-remaining-tokens"))
    reset_tok = find("x-ratelimit-reset-tokens")
    lines = []
    if rem_req is not None:
        extra = f" of {lim_req:.0f}" if lim_req is not None else ""
        lines.append(f"requests/day (binding): {rem_req:.0f}{extra} left; counter resets in {reset_req or 'unknown'}"
                     f" -> at most {rem_req:.0f} more calls today for this model")
    else:
        lines.append("requests/day: not in headers")
    if lim_tok is not None:
        s = f"tokens/minute (pacing only): limit {lim_tok:.0f}"
        if rem_tok is not None:
            s += f", {rem_tok:.0f} left in the current window (resets in {reset_tok or 'unknown'})"
        lines.append(s)
        if mean_total_tokens:
            lines.append(f"  at ~{mean_total_tokens:.0f} tokens/call the token limit allows ~{lim_tok / mean_total_tokens:.0f} "
                         f"calls/minute (a pacing limit, not a daily budget)")
    else:
        lines.append("tokens/minute: not in headers")
    lines.append("(counter windows are inferred from reset times; header names do not state them)")
    return lines


def summarise(res: dict, n_questions: int) -> None:
    # Rows stored by the first hosted run predate some columns; fill defaults, change nothing else.
    rows = [{"transport_failure": None, "capped_without_tool": False, "near_ctx_limit": False,
             "reasoning_tokens_est": None, "reasoning_chars": None, **r} for r in res["rows"]]
    counted = [r for r in rows if not r["transport_failure"]]
    transport = [r for r in rows if r["transport_failure"]]
    ok = [r for r in counted if r["valid"]]
    lat = [r["latency_s"] for r in counted if r["latency_s"] is not None]
    eff = res.get("effort")
    print(f"\n--- {res['label']} ({res['model_name']}) effort={eff or 'default'} ---")
    if res.get("env"):
        print(f"docker: {res['env'].get('docker')}")
    sh = res.get("serving_host")
    if sh:
        print(f"serving_host: {sh['machine']} ({sh['base_url']})")
    for k in ("ollama_ps_start", "ollama_ps_end"):
        if res.get(k) is not None:
            print(f"{k}: {res[k]}")
    splits = sorted({m["processor"] for r in rows for m in (r.get("ollama_ps") or []) if isinstance(m, dict) and "processor" in m})
    if splits:
        print(f"PROCESSOR split seen across the {len(rows)} calls: {', '.join(splits)}")
    if res.get("warmup"):
        print(f"warm-up (excluded): {res['warmup']}")
    print(f"valid: {len(ok)}/{n_questions}   invalid: {len(counted) - len(ok)}   transport failures: {len(transport)}"
          f"   (HTTP requests: {res['http_requests']})")
    if res["aborted"]:
        print(f"NOTE: {res['aborted']}")
    for r in counted:
        if not r["valid"]:
            print(f"  invalid {r['question_id']}: {r['invalid_reason']}")
    for r in transport:
        print(f"  TRANSPORT {r['question_id']}: {r['transport_failure']}")
    if transport:
        print(f"FLAG: {len(transport)} prompt(s) ended as transport failures after retries: "
              f"{', '.join(r['question_id'] for r in transport)} - excluded from the tally, rerun needed")
    done = len(rows)
    if done < n_questions and not res["aborted"]:
        print(f"FLAG: only {done}/{n_questions} prompts recorded")
    if lat:
        print(f"seconds/step  p50={pct(lat, .5):.2f}  p95={pct(lat, .95):.2f}  (n={len(lat)})")

    def stats(key):
        vals = [r[key] for r in counted if r[key] is not None]
        return (statistics.mean(vals), max(vals), len(vals)) if vals else (None, None, 0)

    fmt = lambda v: "n/a" if v is None else f"{v:.0f}"  # noqa: E731
    mp, _, _ = stats("prompt_tokens"); mc, xc, _ = stats("completion_tokens")
    mr, xr, nr = stats("reasoning_tokens"); mt, _, _ = stats("total_tokens")
    me, xe, ne = stats("reasoning_tokens_est")
    print(f"tokens/call: prompt mean={fmt(mp)} | completion mean={fmt(mc)} max={fmt(xc)} | "
          f"reasoning mean={fmt(mr)} max={fmt(xr)}{'' if nr else ' (not returned by API)'} | total mean={fmt(mt)}")
    if ne and not nr:
        print(f"reasoning tokens ESTIMATED from reasoning chars / answer chars: mean={fmt(me)} max={fmt(xe)} (n={ne})")
    near = [r["question_id"] for r in counted if r.get("near_ctx_limit")]
    print(f"calls with prompt >= 95% of the configured context (truncation risk): {len(near)}"
          f"{' (' + ', '.join(near) + ')' if near else ''}")
    capped = [r["question_id"] for r in counted if r["capped_without_tool"]]
    print(f"calls that hit the completion cap without a tool call: {len(capped)}"
          f"{' (' + ', '.join(capped) + ')' if capped else ''}")
    if not res["hosted"]:
        print(f"D10 gate (>= {GATE_VALID}/{n_questions} valid): "
              f"{'PASSED' if len(ok) >= GATE_VALID else 'NOT passed'}  (reported only; latency is not a criterion)")
    else:
        print("rate limits (first -> last response headers):")
        keys = sorted(set(res["first_headers"]) | set(res["last_headers"]))
        for k in keys:
            print(f"  {k}: {res['first_headers'].get(k, '-')} -> {res['last_headers'].get(k, '-')}")
        if not keys:
            print("  (provider returned no rate-limit headers)")
        print(f"pacing used: {res['pacing']['interval_s']:.1f}s/call ({res['pacing']['source']})")
        print("projection (header values only):")
        for line in projection_lines(res["last_headers"], mt):
            print("  " + line)


def result_key(res: dict) -> str:
    return res["label"] if res.get("hosted") else f"{res['label']} | effort={res.get('effort')}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["hosted", "local"], help="run only one side")
    ap.add_argument("--effort", choices=["none", "high"], action="append",
                    help="local reasoning effort(s); default: none then high")
    ap.add_argument("--summary-only", action="store_true", help="reprint stored results; make no calls")
    args = ap.parse_args()

    if args.summary_only:
        for res in json.loads(RESULTS_PATH.read_text(encoding="utf-8"))["models"].values():
            summarise(res, 20)
        return 0

    if not QUESTIONS_PATH.exists():
        print(f"STOP: {QUESTIONS_PATH} is missing. It must be provided (20 objects {{id, question}}).")
        return 2
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    if len(questions) != 20 or not all({"id", "question"} <= set(q) for q in questions):
        print("STOP: spike_questions.json must hold exactly 20 objects with 'id' and 'question'.")
        return 2

    plan: list[tuple] = []
    try:
        if args.only != "local":
            get_role("decider_hosted").resolved_api_key()
            plan.append(("decider_hosted", "decider_hosted", None, True, None))
        if args.only != "hosted":
            get_role("decider_local").resolved_base_url()
            for m in decider_local_models():
                for effort in (args.effort or ["none", "high"]):
                    plan.append((f"local:{m}", "decider_local", m, False, effort))
    except ConfigError as e:
        print(f"STOP: {e}")
        return 2

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(RESULTS_PATH.read_text(encoding="utf-8")) if RESULTS_PATH.exists() else {"models": {}}
    results = []
    for label, role, model, hosted, effort in plan:
        res = run_model(label, role, model, questions, hosted, effort)
        results.append(res)
        existing["models"][result_key(res)] = res  # saved after every run
        RESULTS_PATH.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
        if res["aborted"] and not hosted:
            print(f"STOPPING: {res['aborted']}")
            break
    for res in results:
        summarise(res, len(questions))
    print(f"\nwrote {RESULTS_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
