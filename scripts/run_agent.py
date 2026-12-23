"""M6a agent runs on DEV tuning rows only (D48). Never on test or hold-out rows.

  python scripts/run_agent.py debug    # local Nemotron, stub writer, 3 rows -> eval_runs/m6/debug_local_v3.jsonl
  python scripts/run_agent.py check    # hosted decider, 3 rows: format check before pass 3 -> format_check_v3.jsonl
  python scripts/run_agent.py tune     # hosted decider, 20 tuning rows, decisions only -> eval_runs/m6/agent_dev_v3.jsonl
  python scripts/run_agent.py tune-v1  # prompt v1 and its form on the same rows (D59, pass 1's schema) -> agent_dev_v1_cf_strict.jsonl
  python scripts/run_agent.py report   # "Pass 4" section of eval_runs/m6/TUNING_AGENT.md (no LLM calls)
The files of passes 1 and 2 are never written again.

`check` stops (exit 1) when 2 or more of its rows have a reply rejected for its format; then fix the tool schema only,
never the prompt (D54). `tune` refuses to start unless the check passed with the current prompt and schema, and counts
the check's rows as they are instead of running them again. `tune` is resumable: finished rows are skipped, finished calls of a stopped
row replay from the LLM cache.
Needs Qdrant + Elasticsearch (not for `report`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from core.config import get_role
from core.dataset_schema import action_class, article_number, load_questions
from core.llm import DailyLimitReached, LLMResult, TransportError, Usage, call_llm
from pipelines.agent import loop
from pipelines.agent.search import V2Search
from pipelines.agent.tools import tool_schemas
from scripts.run_m5 import DATASET, append, build_v2, read_jsonl

OUT = ROOT / "eval_runs" / "m6"
TUNE_PATH = OUT / "agent_dev_v1.jsonl"
TUNE_V2_PATH = OUT / "agent_dev_v2.jsonl"
TUNE_V3_PATH = OUT / "agent_dev_v3.jsonl"
V1_CF_PATH = OUT / "agent_dev_v1_cf.jsonl"  # M6f, lenient schema: not written again
V1_STRICT_PATH = OUT / "agent_dev_v1_cf_strict.jsonl"  # pass 4 (D59)
FORMAT_PATH = OUT / "format_check_v3.jsonl"
DEBUG_PATH = OUT / "debug_local_v3.jsonl"
FORMAT_ROWS = ("Q026", "Q046b", "Q056")
MAX_FORMAT_FAILURES = 1  # M6d: stop when 2 or more of the check rows had a reply rejected for its format
NEAR_MISS = ("Q080", "Q081", "Q082")
# D48, in the run order asked for: clarify, declines, near-miss, the rest.
TUNING = ("Q076", "Q077", "Q002", "Q008", "Q032", "Q046a", "Q046b", "Q080", "Q081", "Q082",
          "Q019", "Q020", "Q024", "Q026", "Q027", "Q037", "Q054", "Q056", "Q061", "Q069")
DEBUG = ("Q002", "Q054", "Q076")


def tuning_rows(ids) -> list:
    """Refuses anything that is not a dev row of the D48 tuning set (so never test or hold-out)."""
    by_id = {q.id: q for q in load_questions(DATASET)}
    bad = [i for i in ids if i not in TUNING or by_id[i].split != "dev"]
    if bad:
        raise ValueError(f"not D48 tuning rows: {bad}")
    return [by_id[i] for i in ids]


def stub_writer(messages) -> LLMResult:
    return LLMResult(text="STUB ANSWER (no writer call)", tool_calls=[], raw={}, usage=Usage(), latency_s=0.0,
                     cache_hit=True, provider="stub", model="stub")


def schema_sha256(form: str = "v3") -> str:
    return hashlib.sha256(json.dumps(tool_schemas(1, form), sort_keys=True).encode()).hexdigest()


def version() -> tuple[str, str]:
    return loop.prompt_sha256(1), schema_sha256()


def of_this_version(rec: dict) -> bool:
    return (rec.get("prompt_sha256"), rec.get("schema_sha256")) == version()


def record(q, result: loop.AgentResult, form: str = "v3") -> dict:
    rec = result.to_dict()
    if rec["writer"]:
        rec["writer"].pop("context")
    return {"id": q.id, "question": q.question, "expected_action": q.expected_action,
            "relevant": sorted({article_number(a) for a in q.relevant_articles}), **rec,
            "prompt_sha256": loop.prompt_sha256(1, form), "schema_sha256": schema_sha256(form), "form_version": form,
            "ts": time.time()}


def run(path: Path, rows: list, decide_llm, search, form: str = "v3") -> None:
    done = {r["id"] for r in read_jsonl(path)}
    finished = len([q for q in rows if q.id in done])
    for q in rows:
        if q.id in done:
            continue
        try:
            result = loop.run_agent(q.question, search, decide_llm, stub_writer, version=form)
        except (DailyLimitReached, TransportError) as e:
            print(f"STOP on {q.id}: {e}. {finished}/{len(rows)} rows done; rerun resumes from the cache.")
            return
        append(path, record(q, result, form))
        finished += 1
        print(f"  {q.id}: expected {action_class(q.expected_action):8s} -> {result.action} "
              f"({len(result.decisions)} decisions, {result.api_calls} calls, retries {result.retries}, "
              f"forced {result.forced})", flush=True)
    print(f"done: {finished}/{len(rows)}")


def format_rejected(rec: dict) -> bool:
    return any(x["format_error"] for d in rec["decisions"] for x in d["replies"])


def format_state(path: Path) -> tuple[int, list[str]]:
    """(check rows run with the current prompt and schema, ids of those with a reply rejected for its format)."""
    recs = [r for r in read_jsonl(path) if of_this_version(r) and r["id"] in FORMAT_ROWS]
    return len({r["id"] for r in recs}), [r["id"] for r in recs if format_rejected(r)]


def format_check(path: Path, decide_llm, search) -> int:
    """Exit code: 0 passed, 1 failed (do not run the pass), 2 not finished."""
    if not all(map(of_this_version, read_jsonl(path))):
        print(f"STOP: {path.name} holds results of another prompt or schema; move it away first.")
        return 2
    for q in tuning_rows(FORMAT_ROWS):
        run(path, [q], decide_llm, search)
        done, failed = format_state(path)
        if len(failed) > MAX_FORMAT_FAILURES:
            print(f"FORMAT CHECK FAILED: replies rejected for their format on {', '.join(failed)}. Do not run pass 3. "
                  "Fix the tool schema only, never the prompt (D54).")
            return 1
    if done < len(FORMAT_ROWS):
        print(f"format check not finished: {done}/{len(FORMAT_ROWS)} rows.")
        return 2
    print(f"FORMAT CHECK PASSED: {len(failed)}/{done} rows with a format rejection ({', '.join(failed) or 'none'}).")
    return 0


def require_format_check(path: Path) -> None:
    done, failed = format_state(path)
    if done < len(FORMAT_ROWS) or len(failed) > MAX_FORMAT_FAILURES:
        raise SystemExit(f"pass 3 not started: the format check has not passed with this prompt "
                         f"({done}/{len(FORMAT_ROWS)} rows, format rejections: {', '.join(failed) or 'none'}). "
                         "Run `python scripts/run_agent.py check` first.")


def adopt_check_rows(check_path: Path, tune_path: Path) -> None:
    """D54: the check's rows count in the pass as they are."""
    done = {r["id"] for r in read_jsonl(tune_path)}
    for r in read_jsonl(check_path):
        if of_this_version(r) and r["id"] not in done:
            append(tune_path, r)


def local_decider(messages, tools) -> LLMResult:
    return call_llm("decider_local", messages, tools=tools, timeout=300.0)


def hosted_decider(messages, tools) -> LLMResult:
    """No pacing: Cloudflare has no per-minute token cap in reach, and core.llm stops at the daily neuron limit."""
    return call_llm("decider_hosted", messages, tools=tools)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["debug", "check", "tune", "tune-v1", "report"])
    step = ap.parse_args().step
    if step == "report":
        from scripts.report_agent_v4 import write_report
        write_report()
        return
    if step == "tune":
        require_format_check(FORMAT_PATH)
    search = V2Search(build_v2())
    if step == "debug":
        DEBUG_PATH.unlink(missing_ok=True)
        print(f"debug: {get_role('decider_local').resolved_model()}, stub writer")
        run(DEBUG_PATH, tuning_rows(DEBUG), local_decider, search)
    elif step == "check":
        print(f"format check: {get_role('decider_hosted').resolved_model()}, prompt {loop.prompt_sha256(1)[:12]}")
        raise SystemExit(format_check(FORMAT_PATH, hosted_decider, search))
    elif step == "tune-v1":
        print(f"tune v1: {get_role('decider_hosted').resolved_model()}, prompt {loop.prompt_sha256(1, 'v1')[:12]}")
        run(V1_STRICT_PATH, tuning_rows(TUNING), hosted_decider, search, form="v1")
    else:
        print(f"tune: {get_role('decider_hosted').resolved_model()}, prompt {loop.prompt_sha256(1)[:12]}")
        adopt_check_rows(FORMAT_PATH, TUNE_V3_PATH)
        run(TUNE_V3_PATH, tuning_rows(TUNING), hosted_decider, search)


if __name__ == "__main__":
    main()
