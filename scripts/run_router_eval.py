"""Run a decider on the router task over the test split (M3b, D38). No writer calls, no retrieval re-run.

  python scripts/run_router_eval.py --decider local      # nemotron-e4b-q4 via Ollama, effort none (free) - run first
  python scripts/run_router_eval.py --decider hosted     # openai/gpt-oss-20b on Groq, effort low

Input: eval_runs/m3/v1_test.jsonl. Passages = v1's top-5 reranked chunks, fetched BY STORED CHUNK ID from the
Elasticsearch index (the jsonl keeps ids and citations, not chunk text); no reranker scores, retrieval is not re-run.
Turn 1 on all 55 test rows; turn 2 on every clarify row that has a turn-2 record, whatever the turn-1 action.
Output (appended, resumable): eval_runs/m3/router_decisions.jsonl. Infra errors are retried with backoff rounds,
never scored, never cached; a daily limit (or exhausted rounds) stops the run cleanly with a count.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv

load_dotenv(".env")

from core import serving
from core.config import get_role
from core.dataset_schema import load_questions
from core.llm import DailyLimitReached, TransportError, call_llm
from pipelines.evaluation.v1_runner import Pacer
from pipelines.router import router

RUN = Path("eval_runs/m3/v1_test.jsonl")
OUT = Path("eval_runs/m3/router_decisions.jsonl")
ROLES = {"local": "decider_local", "hosted": "decider_hosted"}
INFRA_BACKOFF_ROUNDS_S = (30, 90, 180)   # extra rounds after core.llm's own 3 tries
TOKEN_STOP = 190_000                     # hosted: stop cleanly at this many live tokens in 24 h (cap 200K TPD)
LOCAL_TIMEOUT_S = 300.0


def expected_action(q, turn: int) -> str:
    if turn == 2:
        return q.turn2_action
    return "answer" if q.expected_action in ("answer_single", "answer_multi") else q.expected_action


def load_records() -> dict:
    return {(r["id"], r["turn"]): r for r in map(json.loads, (l for l in RUN.read_text(encoding="utf-8").splitlines() if l.strip()))}


def work_items(questions, records) -> list[tuple]:
    test = [q for q in questions if q.split == "test"]
    items = [(q, 1) for q in test]
    items += [(q, 2) for q in test if q.expected_action == "clarify" and (q.id, 2) in records]
    return items


def fetch_chunk_texts(es, chunk_ids: list[str]) -> dict[str, str]:
    docs = es.mget(index="gdpr_chunks", ids=list(dict.fromkeys(chunk_ids)))["docs"]
    found = {d["_id"]: d["_source"]["text"] for d in docs if d.get("found")}
    missing = [c for c in chunk_ids if c not in found]
    if missing:
        raise RuntimeError(f"chunk ids not found in the index: {missing[:3]}... ({len(missing)})")
    return found


def passages_for(rec: dict, texts: dict[str, str]) -> str:
    return router.format_passages([{"citation": c["citation"], "text": texts[c["chunk_id"]]} for c in rec["top5"]])


def _tokens(decision) -> dict:
    tot = {"prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0, "total_tokens": 0, "live_total_tokens": 0}
    for a in decision.attempts:
        u = a.usage
        for k in ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens"):
            tot[k] += getattr(u, k) or 0
        if not a.cache_hit:
            tot["live_total_tokens"] += u.total_tokens or 0
    return tot


def load_done() -> dict:
    done = {}
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done[(r["decider"], r["id"], r["turn"])] = r
    return done


def live_tokens_24h(done: dict, decider: str) -> int:
    now = time.time()
    return sum(r.get("live_total_tokens", 0) for (d, _, _), r in done.items() if d == decider and now - r.get("ts", 0) < 86400)


def probe_hosted_limit() -> dict:
    """One tiny call (not cached) to read the rate-limit headers before starting."""
    r = call_llm("decider_hosted", [{"role": "user", "content": "Reply with OK."}], bypass_cache=True, max_tokens=50)
    return {k: v for k, v in r.rate_limits.items() if "requests" in k or "tokens" in k}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--decider", required=True, choices=sorted(ROLES))
    args = ap.parse_args()
    role = ROLES[args.decider]
    hosted = args.decider == "hosted"
    cfg = get_role(role)
    base_url = cfg.resolved_base_url()
    model = cfg.resolved_model()

    from elasticsearch import Elasticsearch
    questions = load_questions("data/real_questions.json")
    records = load_records()
    items = work_items(questions, records)
    es = Elasticsearch("http://localhost:9201")
    texts = fetch_chunk_texts(es, [c["chunk_id"] for q, t in items for c in records[(q.id, t)]["top5"]])
    done = load_done()
    sha = router.prompt_sha256()
    pacer = Pacer()
    todo = [(q, t) for q, t in items if (args.decider, q.id, t) not in done]
    print(f"{args.decider}: {len(items) - len(todo)}/{len(items)} already done; model {model}; prompt sha256 {sha[:12]}")

    overrides: dict = {}
    if not hosted:
        overrides["timeout"] = LOCAL_TIMEOUT_S
        t0 = time.monotonic()
        call_llm(role, [{"role": "user", "content": "Reply with OK."}], bypass_cache=True, **overrides)  # warm-up: loads the model, excluded
        print(f"warm-up (excluded): {time.monotonic() - t0:.1f}s; ollama ps: {serving.ollama_ps(base_url)}")
    else:
        print("hosted rate limits before start:", probe_hosted_limit())

    finished = len(items) - len(todo)
    for q, turn in todo:
        rec = records[(q.id, turn)]
        passages = passages_for(rec, texts)
        missing = q.missing_info if turn == 2 else None
        if hosted:
            if live_tokens_24h(done, args.decider) >= TOKEN_STOP:
                print(f"STOP: {TOKEN_STOP:,} live tokens in 24 h. {finished}/{len(items)} done; rerun later (cache resumes).")
                return
            est = len(router.build_messages(turn, q.question, passages, missing)[1]["content"]) // 3 + 700 + 400
            pacer.wait(est)
        decision, err = None, None
        for wait in (0,) + INFRA_BACKOFF_ROUNDS_S:
            if wait:
                print(f"  infra error ({err}); waiting {wait}s then retrying {q.id} t{turn} (never scored)")
                time.sleep(wait)
            try:
                decision = router.decide(role, turn, q.question, passages, missing, **overrides)
                break
            except DailyLimitReached as e:
                print(f"STOP: daily limit ({e}). {finished}/{len(items)} done; rerun after reset (cache resumes).")
                return
            except TransportError as e:
                err = str(e)[:160]
        if decision is None:
            print(f"STOP: infra errors persisted on {q.id} turn {turn} ({err}). {finished}/{len(items)} done.")
            return
        toks = _tokens(decision)
        if hosted:
            pacer.record(toks["live_total_tokens"] or 1)
        last = decision.attempts[-1]
        out = {"id": q.id, "turn": turn, "decider": args.decider, "role": role, "model": last.model,
               "provider": last.provider, "expected_action": expected_action(q, turn), "category": q.expected_action,
               "action": decision.action or "fallback", "reason": decision.reason, "clarify_question": decision.clarify_question,
               "status": decision.status, "repairs": decision.repairs, "errors": decision.errors, "notes": decision.notes,
               "n_calls": len(decision.attempts), "cache_hit": all(a.cache_hit for a in decision.attempts),
               "latency_s": round(sum(a.latency_s for a in decision.attempts), 3), **toks,
               "near_ctx_limit": any(a.near_ctx_limit for a in decision.attempts),
               "serving": serving.serving_record(base_url, probe_ollama=not hosted),
               "prompt_sha256": sha, "retrieved_articles": [c["article"] for c in rec["top5"]], "ts": time.time()}
        with OUT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
        done[(args.decider, q.id, turn)] = out
        finished += 1
        print(f"  {q.id} t{turn}: expected {out['expected_action']:8s} -> {out['action']:8s} [{decision.status}] {out['latency_s']}s")
    print(f"done: {finished}/{len(items)} for {args.decider}")


if __name__ == "__main__":
    main()
