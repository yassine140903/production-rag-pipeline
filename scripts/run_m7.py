"""M7: the one test run (D61). The frozen agent on the same 62 inputs as the other systems.

  python scripts/run_m7.py check      # no API call: nothing frozen differs from the freeze commit
  python scripts/run_m7.py decisions  # Cloudflare decider, 62 inputs, stub writer -> eval_runs/m7/agent_decisions.jsonl
  python scripts/run_m7.py answers    # Groq writer, rows whose action is answer   -> eval_runs/m7/agent_answers.jsonl
  python scripts/run_m7.py router     # no API call: the Router's 62 rows are complete and reuse System B's answers
  python scripts/run_m7.py judge      # frozen judge on Router (C2) and Agent (D)  -> eval_runs/m7/judge.jsonl

The loop is called as it is. Its writer step gets a stub, and the writer input it built (the context) is saved, so
the `answers` step sends exactly what the loop would have sent. Each row is appended as soon as it is done; a rerun
skips finished rows and replays the calls of a stopped row from the LLM cache. `agent_test.jsonl` (one row per input,
with the final action) is rebuilt from the two agent files after `decisions` and `answers`.
Run each step once; rerun only after a crash or a daily limit. Needs Qdrant + Elasticsearch for `decisions`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from core import config, serving
from core.config import get_role
from core.dataset_schema import article_number, load_questions
from core.llm import DailyLimitReached, TransportError, call_llm, mask_secrets, neurons_used
from pipelines.agent import loop
from pipelines.agent.search import V2Search
from pipelines.evaluation.v1_runner import (_HEADER_RE, Pacer, prompt_hash, turn2_question, v1_action,
                                            writer_messages)
from scripts import run_m5
from scripts.run_agent import hosted_decider, schema_sha256, stub_writer
from scripts.run_m5 import DATASET, append, read_jsonl
from scripts.run_v1_eval import OUT_ANSWER_MEAN, TOKEN_STOP, _count_tokens, tokens_today, work_items

OUT = ROOT / "eval_runs" / "m7"
DECISIONS = OUT / "agent_decisions.jsonl"
ANSWERS = OUT / "agent_answers.jsonl"
AGENT = OUT / "agent_test.jsonl"
JUDGE = OUT / "judge.jsonl"
FREEZE_COMMIT = "4d76353"
FROZEN_PATHS = ("pipelines", "core", "prompts", "config", "models", "data")  # loop, prompts, schemas, validator, retrieval, settings, dataset
HOLDOUT = ROOT / "eval_runs" / "m6" / "agent_holdout_v1.jsonl"  # the run of the frozen agent: same prompt and schema
OUTCOMES = {"ask_clarification": "clarify", "decline": "decline", "invalid": "invalid"}


# ---------------------------------------------------------------------------------------- freeze check

def _git(*args: str) -> str:
    """Read-only git commands."""
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def freeze_check(git=_git) -> None:
    """Exits unless the frozen paths equal the freeze commit and the agent's prompt and schema are the hold-out's."""
    diff = git("diff", "--stat", FREEZE_COMMIT, "--", *FROZEN_PATHS)
    untracked = git("status", "--porcelain", "--untracked-files=all", "--", *FROZEN_PATHS)
    version = config.AGENT_FORM_VERSION
    now = (version, loop.prompt_sha256(1, version), schema_sha256(version))
    then = {(r["form_version"], r["prompt_sha256"], r["schema_sha256"]) for r in read_jsonl(HOLDOUT)}
    print(f"git diff {FREEZE_COMMIT} -- {' '.join(FROZEN_PATHS)}: {diff or '(empty)'}")
    print(f"uncommitted or untracked there: {untracked or '(none)'}")
    print(f"form {version}, prompt {now[1][:12]}, schema {now[2][:12]}; hold-out run: "
          f"{'same' if then == {now} else 'DIFFERENT'}")
    if diff or untracked or then != {now}:
        raise SystemExit("STOP: something frozen differs from the freeze commit.")


# ---------------------------------------------------------------------------------------- agent decisions

def key(r: dict) -> tuple[str, int]:
    return r["id"], r["turn"]


def decision_record(q, turn: int, text: str, result: loop.AgentResult, wall_s: float) -> dict:
    rec = result.to_dict()
    writer = rec.pop("writer")
    writer_input = None
    if writer:  # the action is answer: keep what the writer would get; the outcome is the real writer's
        context = writer["context"]
        messages = writer_messages(text, context)
        loop_hash = hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()[:16]
        if loop_hash != writer["prompt_hash"]:
            raise RuntimeError(f"{q.id} t{turn}: the rebuilt writer input differs from the loop's")
        writer_input = {"context": context, "parent_citations": _HEADER_RE.findall(context),
                        "prompt_hash": prompt_hash(messages)}
        rec["outcome"], rec["text"] = None, None
    version = config.AGENT_FORM_VERSION
    return mask_secrets({
        "id": q.id, "turn": turn, "expected_action": q.expected_action, "turn2_action": q.turn2_action,
        "split": q.split, "question_sent": text, "relevant": sorted({article_number(a) for a in q.relevant_articles}),
        **rec, "writer_input": writer_input, "form_version": version,
        "prompt_sha256": loop.prompt_sha256(turn, version), "schema_sha256": schema_sha256(version),
        "wall_s": round(wall_s, 3), "ts": time.time()})


def run_decisions(items, search, decide_llm, path: Path) -> bool:
    """True when every input has a decision."""
    done = {key(r) for r in read_jsonl(path)}
    print(f"decisions: {len(done)}/{len(items)} already done; neurons used today {neurons_used():,.0f}")
    for q, turn, text in items:
        if (q.id, turn) in done:
            continue
        start = time.perf_counter()
        try:
            result = loop.run_agent(q.question, search, decide_llm, stub_writer, turn=turn,
                                    missing_info=q.missing_info if turn == 2 else None)
        except (DailyLimitReached, TransportError) as e:
            print(f"STOP on {q.id} t{turn}: {mask_secrets(str(e))}. {len(done)}/{len(items)} done; "
                  "rerun resumes from the cache.")
            return False
        append(path, decision_record(q, turn, text, result, time.perf_counter() - start))
        done.add((q.id, turn))
        print(f"  {q.id} t{turn}: {result.action} ({result.api_calls} calls; neurons today {neurons_used():,.0f})",
              flush=True)
    print(f"done: {len(done)}/{len(items)}")
    return True


# ---------------------------------------------------------------------------------------- agent answers

def run_answers(decisions_path: Path, path: Path, write_llm, pacer: Pacer, is_cached) -> bool:
    """One writer call per `answer` decision, on the saved input. `parts_not_found` is not added to the text (D56)."""
    todo_all = [r for r in read_jsonl(decisions_path) if r["action"] == "answer"]
    done = {key(r): r for r in read_jsonl(path)}
    print(f"answers: {len(done)}/{len(todo_all)} already done")
    used = tokens_today(done.values())
    model = get_role("writer").resolved_model()
    for r in todo_all:
        if key(r) in done:
            continue
        if used >= TOKEN_STOP:
            print(f"STOP: {used:,} writer tokens in 24 h. {len(done)}/{len(todo_all)} done; rerun later.")
            return False
        messages = writer_messages(r["question_sent"], r["writer_input"]["context"])
        est = _count_tokens(messages) + OUT_ANSWER_MEAN + 100
        waited = 0.0 if is_cached(messages) else pacer.wait(est)
        try:
            res = write_llm(messages)
        except (DailyLimitReached, TransportError) as e:
            print(f"STOP: {e}. {len(done)}/{len(todo_all)} done; rerun resumes from the cache.")
            return False
        if not res.cache_hit:
            pacer.record(res.usage.total_tokens or est)
            used += res.usage.total_tokens or 0
        if res.text is None or not res.text.strip():
            print(f"STOP: empty writer output for {r['id']} t{r['turn']} ({res.model_error or res.finish_reason}).")
            return False
        if res.model != model:
            raise SystemExit(f"STOP: writer answered with {res.model}, expected {model}")
        rec = {"id": r["id"], "turn": r["turn"], "answer": res.text, "v1_action": v1_action(res.text),
               "model": res.model, "provider": res.provider, "usage": res.usage.to_dict(),
               "latency_s": round(res.latency_s, 3), "cache_hit": res.cache_hit, "finish_reason": res.finish_reason,
               "prompt_hash": r["writer_input"]["prompt_hash"], "paced_wait_s": round(waited, 1),
               "serving_host": serving.serving_record(get_role("writer").resolved_base_url(),
                                                      probe_ollama=False)["serving_host"], "ts": time.time()}
        append(path, rec)
        done[key(r)] = rec
        print(f"  {r['id']} t{r['turn']}: written", flush=True)
    print(f"done: {len(done)}/{len(todo_all)}")
    return True


def merge(decisions_path: Path, answers_path: Path, path: Path) -> int:
    """One row per input with its final action (`v1_action`, as in the other systems' files). An `answer` decision
    without its writer record yet is left out. Rebuilt from scratch: no calls."""
    answers = {key(r): r for r in read_jsonl(answers_path)}
    rows = []
    for r in read_jsonl(decisions_path):
        base = {k: r[k] for k in ("id", "turn", "expected_action", "turn2_action", "split", "question_sent")}
        base["agent_action"] = r["action"]
        if r["action"] != "answer":
            rows.append({**base, "v1_action": OUTCOMES[r["action"]], "answer": None, "context": "",
                         "parent_citations": []})
            continue
        a = answers.get(key(r))
        if a is None:
            continue
        rows.append({**base, "v1_action": a["v1_action"], "answer": a["answer"],
                     "context": r["writer_input"]["context"],
                     "parent_citations": r["writer_input"]["parent_citations"]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
    return len(rows)


# ---------------------------------------------------------------------------------------- router

def check_router(items, decisions_path: Path, c_path: Path, b_path: Path) -> list[str]:
    """What is wrong with the Router's rows (empty = complete): one decision and one row per input, and every answered
    row carries System B's answer to the identical writer input."""
    want = {(q.id, t) for q, t, _ in items}
    b = {key(r): r for r in read_jsonl(b_path)}
    rows = {key(r): r for r in read_jsonl(c_path)}
    decisions = {key(r): r for r in read_jsonl(decisions_path)}
    bad = [f"no decision for {i} t{t}" for i, t in sorted(want - set(decisions))]
    bad += [f"no row for {i} t{t}" for i, t in sorted(want - set(rows))]
    for k, r in sorted(rows.items()):
        if k not in decisions or decisions[k]["action"] != r["router_action"]:
            bad.append(f"{k[0]} t{k[1]}: row and decision disagree")
        if r["router_action"] == "answer" and (k not in b or r["answer"] != b[k]["answer"]
                                               or r["prompt_hash"] != b[k]["prompt_hash"]):
            bad.append(f"{k[0]} t{k[1]}: not System B's answer to the same input")
    return bad


# ---------------------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["check", "decisions", "answers", "router", "judge"])
    step = ap.parse_args().step
    os.chdir(ROOT)  # the prompts and the LLM cache are read from relative paths
    freeze_check()
    if step == "check":
        return
    questions = load_questions(DATASET)
    items = work_items(questions)
    assert len(items) == 62 and sum(t == 1 for _, t, _ in items) == 55, len(items)
    assert all(q.split == "test" for q, _, _ in items)
    assert all(text == (turn2_question(q.question, q.missing_info) if t == 2 else q.question) for q, t, text in items)

    if step == "decisions":
        v2 = run_m5.build_v2()
        if bad := run_m5.check_against_m4({(q.id, t): run_m5.retrieve_b(v2, text) for q, t, text in items}):
            raise SystemExit(f"STOP: retrieval differs from the M4c frozen run: {bad}")
        run_decisions(items, V2Search(v2), hosted_decider, DECISIONS)
        print(f"agent_test.jsonl: {merge(DECISIONS, ANSWERS, AGENT)} rows")
    elif step == "answers":
        if len(read_jsonl(DECISIONS)) != len(items):
            raise SystemExit(f"STOP: decisions are not complete ({len(read_jsonl(DECISIONS))}/{len(items)}).")
        run_answers(DECISIONS, ANSWERS, lambda m: call_llm("writer", m), Pacer(),
                    lambda m: run_m5.cached("writer", m))
        print(f"agent_test.jsonl: {merge(DECISIONS, ANSWERS, AGENT)} rows")
    elif step == "router":
        bad = check_router(items, run_m5.C2_DECISIONS, run_m5.C2_PATH, run_m5.B_PATH)
        if bad:
            raise SystemExit(f"STOP: the Router's rows are not complete: {bad}")
        rows = read_jsonl(run_m5.C2_PATH)
        print(f"router complete: {len(rows)} rows, {sum(r['router_action'] == 'answer' for r in rows)} reuse "
              "System B's answer; no call needed.")
    else:
        if len(read_jsonl(AGENT)) != len(items):
            raise SystemExit(f"STOP: the agent's answers are not complete ({len(read_jsonl(AGENT))}/{len(items)}).")
        run_m5.run_judge(questions, systems=(("C2", run_m5.C2_PATH), ("D", AGENT)), out_path=JUDGE,
                         prior=run_m5.JUDGE_PATH)


if __name__ == "__main__":
    main()
