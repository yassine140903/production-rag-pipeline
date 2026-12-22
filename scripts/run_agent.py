"""M6a agent runs on DEV tuning rows only (D48). Never on test or hold-out rows.

  python scripts/run_agent.py debug    # local Nemotron, stub writer, 5 rows -> eval_runs/m6/debug_local.jsonl
  python scripts/run_agent.py tune     # hosted decider, 20 tuning rows, decisions only -> eval_runs/m6/agent_dev_v1.jsonl
  python scripts/run_agent.py report   # eval_runs/m6/TUNING_AGENT.md (no LLM calls)

`tune` is resumable: finished rows are skipped, finished calls of a stopped row replay from the LLM cache.
Needs Qdrant + Elasticsearch (not for `report`).
"""
from __future__ import annotations

import argparse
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
from pipelines.evaluation.v1_runner import Pacer
from scripts.run_m5 import DATASET, append, build_v2, cached, read_jsonl

OUT = ROOT / "eval_runs" / "m6"
TUNE_PATH = OUT / "agent_dev_v1.jsonl"
DEBUG_PATH = OUT / "debug_local.jsonl"
NEAR_MISS = ("Q080", "Q081", "Q082")
# D48, in the run order asked for: clarify, declines, near-miss, the rest.
TUNING = ("Q076", "Q077", "Q002", "Q008", "Q032", "Q046a", "Q046b", "Q080", "Q081", "Q082",
          "Q019", "Q020", "Q024", "Q026", "Q027", "Q037", "Q054", "Q056", "Q061", "Q069")
DEBUG = ("Q002", "Q019", "Q054", "Q061", "Q076")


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


def record(q, result: loop.AgentResult) -> dict:
    rec = result.to_dict()
    if rec["writer"]:
        rec["writer"].pop("context")
    return {"id": q.id, "question": q.question, "expected_action": q.expected_action,
            "relevant": sorted({article_number(a) for a in q.relevant_articles}), **rec,
            "prompt_sha256": loop.prompt_sha256(1), "ts": time.time()}


def run(path: Path, rows: list, decide_llm, search) -> None:
    done = {r["id"] for r in read_jsonl(path)}
    finished = len([q for q in rows if q.id in done])
    for q in rows:
        if q.id in done:
            continue
        try:
            result = loop.run_agent(q.question, search, decide_llm, stub_writer)
        except (DailyLimitReached, TransportError) as e:
            print(f"STOP on {q.id}: {e}. {finished}/{len(rows)} rows done; rerun resumes from the cache.")
            return
        append(path, record(q, result))
        finished += 1
        print(f"  {q.id}: expected {action_class(q.expected_action):8s} -> {result.action} "
              f"({len(result.decisions)} decisions, {result.api_calls} calls, retries {result.retries}, "
              f"forced {result.forced})", flush=True)
    print(f"done: {finished}/{len(rows)}")


def local_decider(messages, tools) -> LLMResult:
    return call_llm("decider_local", messages, tools=tools, timeout=300.0)


def hosted_decider():
    pacer = Pacer()

    def decide(messages, tools) -> LLMResult:
        if cached("decider_hosted", messages, tools):
            return call_llm("decider_hosted", messages, tools=tools)
        est = len(json.dumps(messages)) // 4 + len(json.dumps(tools)) // 4 + 500
        pacer.wait(est)
        res = call_llm("decider_hosted", messages, tools=tools)
        pacer.record(res.usage.total_tokens or est)
        return res

    return decide


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["debug", "tune", "report"])
    step = ap.parse_args().step
    if step == "report":
        from scripts.report_agent import write_report
        write_report()
        return
    search = V2Search(build_v2())
    if step == "debug":
        DEBUG_PATH.unlink(missing_ok=True)
        print(f"debug: {get_role('decider_local').resolved_model()}, stub writer")
        run(DEBUG_PATH, tuning_rows(DEBUG), local_decider, search)
    else:
        print(f"tune: {get_role('decider_hosted').resolved_model()}, prompt {loop.prompt_sha256(1)[:12]}")
        run(TUNE_PATH, tuning_rows(TUNING), hosted_decider(), search)


if __name__ == "__main__":
    main()
