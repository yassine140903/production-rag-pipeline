"""M5 runs: System B (v1 writer prompt on retrieval v2), System C (router on retrieval v2) and the judge.

  python scripts/run_m5.py budget   # no API call: projections per role, retrieval check against M4c
  python scripts/run_m5.py b        # writer, 62 rows -> eval_runs/m5/v1_r2_test.jsonl
  python scripts/run_m5.py c        # decider, 62 rows -> eval_runs/m5/router_r2_decisions.jsonl (+ router_r2_test.jsonl)
  python scripts/run_m5.py c2-inputs  # no API call: passages the rerun would send (D50 mapping)
  python scripts/run_m5.py c2       # router rerun with D50 passages -> router_r2_mapped_cf_*.jsonl (older C files are kept)
  python scripts/run_m5.py judge    # frozen judge on answered answerable rows of A, B, C -> eval_runs/m5/judge.jsonl

Every LLM call goes through core.llm (cache on). Each step is resumable; a daily limit or transport failure stops it
cleanly with a count. Needs Qdrant + Elasticsearch for budget / b / c.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from core import config as C
from core import serving
from core.config import FROZEN_JUDGE_ROLE, get_role
from core.dataset_schema import load_questions
from core.llm import DailyLimitReached, TransportError, call_llm, make_cache_key, _cache_get
from pipelines.evaluation import judge_v2, m5
from pipelines.evaluation.v1_runner import (ABSTENTION, TOP_K, Pacer, _HEADER_RE, prompt_hash, v1_action,
                                            writer_messages)
from pipelines.router import router
from scripts.run_router_eval import INFRA_BACKOFF_ROUNDS_S, _tokens, expected_action
from scripts.run_v1_eval import OUT_ANSWER_MEAN, TOKEN_STOP, _count_tokens, tokens_today, work_items

OUT = ROOT / "eval_runs" / "m5"
A_PATH = ROOT / "eval_runs" / "m3" / "v1_test.jsonl"
B_PATH = OUT / "v1_r2_test.jsonl"
C_DECISIONS = OUT / "router_r2_decisions.jsonl"
C_PATH = OUT / "router_r2_test.jsonl"
JUDGE_PATH = OUT / "judge.jsonl"
C2_DECISIONS = OUT / "router_r2_mapped_cf_decisions.jsonl"  # D50 rerun of System C, on Cloudflare (D58)
C2_PATH = OUT / "router_r2_mapped_cf_test.jsonl"
C2_GROQ_DECISIONS = OUT / "router_r2_mapped_decisions.jsonl"  # the 46 Groq decisions: agreement only (D58)
DATASET = ROOT / "data" / "real_questions.json"
ROUTER_PROMPT_SHA_PREFIX_FILE = ROOT / "eval_runs" / "m3" / "router_decisions.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def append(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def build_v2():
    """The frozen retrieval v2 (core.config RETRIEVAL_V2_*), as in scripts/final_retrieval_v2_run.py."""
    from elasticsearch import Elasticsearch
    from qdrant_client import QdrantClient

    from pipelines.query.reranker import CrossEncoderReranker
    from pipelines.retrieval_v2 import embedding
    from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2
    from pipelines.retrieval_v2.retrievers import BM25RetrieverV2, DenseRetrieverV2

    qdrant, es = QdrantClient(host="localhost", port=6333), Elasticsearch("http://localhost:9201")
    bge = embedding.bge_small_embedder()
    assert (C.RETRIEVAL_V2_EMBEDDER, C.RETRIEVAL_V2_EMBEDDER_REVISION) == (bge.name, bge.revision)
    cfg = RetrievalConfig(rerank_pool=C.RETRIEVAL_V2_RERANK_POOL, rerank=C.RETRIEVAL_V2_RERANK,
                          bm25_weight=C.RETRIEVAL_V2_BM25_WEIGHT, rrf_k=C.RETRIEVAL_V2_RRF_K,
                          synonyms=C.RETRIEVAL_V2_SYNONYMS, expansions=C.RETRIEVAL_V2_EXPANSIONS)
    reranker = CrossEncoderReranker()
    assert C.RETRIEVAL_V2_RERANKER.endswith("ms-marco-MiniLM-L-6-v2")
    v2 = RetrievalV2(DenseRetrieverV2(qdrant, bge, C.RETRIEVAL_V2_COLLECTION),
                     BM25RetrieverV2(es, C.RETRIEVAL_V2_INDEX), reranker, cfg, es_client=es, index=C.RETRIEVAL_V2_INDEX)
    return v2


def retrieve_b(v2, text: str) -> dict:
    out = v2.retrieve(text)
    context = v2.context(out)
    return {"out": out, "context": context, "parent_citations": _HEADER_RE.findall(context)}


def check_against_m4(rows: dict) -> list[str]:
    """B's context articles must equal M4c's frozen-v2 final run for the answerable rows."""
    final = json.loads((ROOT / "eval_runs" / "m4" / "final_run.json").read_text(encoding="utf-8"))["per_row"]["frozen v2"]
    bad = []
    for turn, key in ((1, "test_t1"), (2, "test_t2")):
        for r in final[key]:
            got = rows[(r["id"], turn)]["out"].context_articles()
            if got != r["context"]:
                bad.append(f"{r['id']} t{turn}: {got} != {r['context']}")
    return bad


def b_record(q, turn: int, text: str, ret: dict) -> dict:
    out = ret["out"]
    return {"id": q.id, "turn": turn, "expected_action": q.expected_action, "turn2_action": q.turn2_action,
            "split": q.split, "question_sent": text,
            "top5": [{"chunk_id": r.chunk_id, "article": r.article_number, "citation": r.citation,
                      "score": round(r.score, 4)} for r in out.ranked[:TOP_K]],
            "retrieved_articles": list(dict.fromkeys(r.article_number for r in out.ranked)),
            "top_reranker_score": round(out.ranked[0].score, 4) if out.ranked else 0.0,
            "parent_citations": ret["parent_citations"], "context": ret["context"],
            "prompt_hash": prompt_hash(writer_messages(text, ret["context"])), "ts": time.time()}


def cached(role: str, messages: list[dict], tools=None, **overrides) -> bool:
    cfg = get_role(role)
    params = {k: v for k, v in {**cfg.params, **overrides}.items() if v is not None}
    key = make_cache_key(cfg.provider, cfg.resolved_base_url(), cfg.resolved_model(), messages, tools, params)
    return _cache_get(key) is not None


# ---------------------------------------------------------------------------------------- budget

def budget(items) -> None:
    v2 = build_v2()
    rows = {(q.id, t): retrieve_b(v2, text) for q, t, text in items}
    bad = check_against_m4(rows)
    print(f"retrieval check vs M4c frozen v2 (42 rows): {'OK' if not bad else bad}")
    w = [_count_tokens(writer_messages(text, rows[(q.id, t)]["context"])) for q, t, text in items]
    out_w = statistics.mean(r["usage"]["completion_tokens"] for r in read_jsonl(A_PATH) if r.get("usage"))
    print(f"writer B: {len(w)} requests; input {sum(w):,} (max {max(w):,}); projected total {sum(w) + len(w) * out_w:,.0f} "
          f"(output {out_w:.0f}/call as in A)")
    m3 = [r for r in read_jsonl(ROUTER_PROMPT_SHA_PREFIX_FILE) if r["decider"] == "hosted"]
    d, skips = [], []
    for q, t, text in items:
        chunks, skipped = m5.decider_chunks(full_ranked(v2, text, rows[(q.id, t)]["out"]))
        skips.append(skipped)
        msgs = router.build_messages(t, q.question, passages(chunks), q.missing_info if t == 2 else None)
        d.append(_count_tokens(msgs))
    mean_total = statistics.mean(r["total_tokens"] for r in m3)
    mean_prompt = statistics.mean(r["prompt_tokens"] for r in m3)
    print(f"decider C: {len(d)} requests (+ retries); input est {sum(d):,} (max {max(d):,}); projected total "
          f"{sum(d) + len(d) * (mean_total - mean_prompt):,.0f} + tool schemas (M3 run used {sum(r['total_tokens'] for r in m3):,})")
    print(f"  rows with an expansion skipped: {sum(s['expansion'] > 0 for s in skips)}/{len(skips)}; "
          f"with a parent doc skipped: {sum(s['parent'] > 0 for s in skips)}/{len(skips)}")
    by_id = {q.id: q for q, _, _ in items}
    a_new, a_hit = [], 0
    for r in read_jsonl(A_PATH):
        if eligible(r, by_id[r["id"]]) and r["v1_action"] == "answer":
            msgs = judge_v2.build_messages(r["question_sent"], r["context"], by_id[r["id"]].key_facts, r["answer"])
            if cached(FROZEN_JUDGE_ROLE, msgs, temperature=0):
                a_hit += 1
            else:
                a_new.append(_count_tokens(msgs))
    answerable = [(q, t, text) for q, t, text in items if t == 2 or q.expected_action.startswith("answer")]
    ju = [r["usage"] for r in read_jsonl(ROOT / ".local" / "m3" / "judge_groq.jsonl") if r.get("usage")]
    j_out = statistics.mean(u["completion_tokens"] for u in ju)
    b_est = [_count_tokens(judge_v2.build_messages(text, rows[(q.id, t)]["context"], q.key_facts, "x " * 250))
             for q, t, text in answerable]
    print(f"judge A: {a_hit} cached, {len(a_new)} new ({sum(a_new) + len(a_new) * j_out:,.0f} tokens)")
    print(f"judge B: up to {len(b_est)} new ({sum(b_est) + len(b_est) * j_out:,.0f} tokens; largest prompt {max(b_est):,}); "
          "C: 0 (identical to B)")
    print(f"judge total, upper bound: {len(a_new) + len(b_est)} requests, "
          f"{sum(a_new) + sum(b_est) + (len(a_new) + len(b_est)) * j_out:,.0f} tokens (limit 100 / 200,000 per day)")


# ---------------------------------------------------------------------------------------- system B

def run_b(items) -> None:
    done = {(r["id"], r["turn"]): r for r in read_jsonl(B_PATH)}
    todo = [(q, t, text) for q, t, text in items if (q.id, t) not in done]
    print(f"B: {len(done)}/{len(items)} already done")
    if not todo:
        return
    v2 = build_v2()
    rows = {(q.id, t): retrieve_b(v2, text) for q, t, text in items}
    if bad := check_against_m4(rows):
        sys.exit(f"STOP: retrieval differs from the M4c frozen run: {bad}")
    pacer = Pacer()
    host = serving.serving_record(get_role("writer").resolved_base_url(), probe_ollama=False)["serving_host"]
    used = tokens_today(done.values())
    finished = len(done)
    for q, turn, text in todo:
        ret = rows[(q.id, turn)]
        rec = {**b_record(q, turn, text, ret), "serving_host": host}
        if not ret["context"].strip():
            rec.update(answer=ABSTENTION, v1_action="decline", model=None, provider=None, usage=None,
                       latency_s=0.0, cache_hit=None, note="empty context: no writer call")
        else:
            if used >= TOKEN_STOP:
                print(f"STOP: {used:,} writer tokens in 24 h. {finished}/{len(items)} done; rerun later.")
                return
            messages = writer_messages(text, ret["context"])
            est = _count_tokens(messages) + OUT_ANSWER_MEAN + 100
            waited = 0.0 if cached("writer", messages) else pacer.wait(est)
            try:
                res = call_llm("writer", messages)
            except (DailyLimitReached, TransportError) as e:
                print(f"STOP: {e}. {finished}/{len(items)} done; rerun resumes from the cache.")
                return
            if not res.cache_hit:
                pacer.record(res.usage.total_tokens or est)
                used += res.usage.total_tokens or 0
            if res.text is None or not res.text.strip():
                print(f"STOP: empty writer output for {q.id} t{turn} ({res.model_error or res.finish_reason}).")
                return
            rec.update(answer=res.text, v1_action=v1_action(res.text), model=res.model, provider=res.provider,
                       usage=res.usage.to_dict(), latency_s=round(res.latency_s, 3), cache_hit=res.cache_hit,
                       finish_reason=res.finish_reason, paced_wait_s=round(waited, 1))
        append(B_PATH, rec)
        finished += 1
        print(f"  {q.id} t{turn} -> {rec['v1_action']}", flush=True)
    print(f"done: {finished}/{len(items)}")


# ---------------------------------------------------------------------------------------- system C

def full_ranked(v2, text: str, out) -> list:
    """The whole fused pool in reranked order (same scores, cached), so skipped hits can be replaced."""
    return v2._rerank(text, out.fused, len(out.fused))


def passages(chunks) -> str:
    return router.format_passages([{"citation": r.citation, "text": r.text} for r in chunks])


def first_five(v2, text: str, out) -> tuple[list, dict]:
    """The passages of the first C run (paragraph chunks left in the pool). Kept to reproduce it: input defect."""
    return m5.decider_chunks(full_ranked(v2, text, out))


def mapped_five(v2, text: str, out) -> tuple[list, dict]:
    """D50: expansion / whole-article hits replaced by their article's best paragraph."""
    from pipelines.agent.search import V2Search
    from pipelines.retrieval_v2.passages import map_to_paragraphs
    search = V2Search(v2)
    return map_to_paragraphs(full_ranked(v2, text, out), lambda article: search.paragraphs(text, article))


def inputs_c2(items) -> None:
    v2 = build_v2()
    counts = [len(mapped_five(v2, text, v2.retrieve(text))[0]) for _, _, text in items]
    print(f"c2 inputs: {len(counts)} rows; passages per row: " + str({n: counts.count(n) for n in sorted(set(counts))}))


def run_c(items, select=first_five, decisions_path: Path = C_DECISIONS, c_path: Path = C_PATH) -> None:
    b = {(r["id"], r["turn"]): r for r in read_jsonl(B_PATH)}
    # Decisions do not depend on B (own quota bucket); a row enters C_PATH once B has its record.
    sha = router.prompt_sha256()
    m3_sha = {r["prompt_sha256"] for r in read_jsonl(ROUTER_PROMPT_SHA_PREFIX_FILE)}
    if m3_sha != {sha}:
        sys.exit(f"STOP: router prompt sha256 {sha} differs from the M3 run {m3_sha}")
    done = {(r["id"], r["turn"]): r for r in read_jsonl(decisions_path)}
    v2 = build_v2()
    role, base_url = "decider_hosted", get_role("decider_hosted").resolved_base_url()
    pacer = Pacer()
    used = sum(r.get("live_total_tokens", 0) for r in done.values() if time.time() - r["ts"] < 86400)
    c_path.unlink(missing_ok=True)  # derived from the decisions + B, rebuilt on every run (no calls)
    finished = 0
    for q, turn, text in items:
        ret = retrieve_b(v2, text)
        b_rec = b.get((q.id, turn))
        chunks, skipped = select(v2, text, ret["out"])
        out = done.get((q.id, turn))
        if out is None:
            if used >= TOKEN_STOP:
                print(f"STOP: {used:,} decider tokens in 24 h. {finished}/{len(items)} done; rerun later.")
                return
            block = passages(chunks)
            missing = q.missing_info if turn == 2 else None
            est = len(router.build_messages(turn, q.question, block, missing)[1]["content"]) // 3 + 1100
            if get_role(role).provider == "groq":
                pacer.wait(est)
            decision, err = None, None
            for wait in (0,) + INFRA_BACKOFF_ROUNDS_S:
                if wait:
                    print(f"  infra error ({err}); waiting {wait}s then retrying {q.id} t{turn}")
                    time.sleep(wait)
                try:
                    decision = router.decide(role, turn, q.question, block, missing)
                    break
                except DailyLimitReached as e:
                    print(f"STOP: daily limit ({e}). {finished}/{len(items)} done; rerun after reset.")
                    return
                except TransportError as e:
                    err = str(e)[:160]
            if decision is None:
                print(f"STOP: infra errors persisted on {q.id} t{turn} ({err}). {finished}/{len(items)} done.")
                return
            toks = _tokens(decision)
            pacer.record(toks["live_total_tokens"] or 1)
            used += toks["live_total_tokens"]
            last = decision.attempts[-1]
            out = {"id": q.id, "turn": turn, "decider": "hosted", "role": role, "model": last.model,
                   "provider": last.provider, "expected_action": expected_action(q, turn), "category": q.expected_action,
                   "action": decision.action or "fallback", "reason": decision.reason,
                   "clarify_question": decision.clarify_question, "status": decision.status,
                   "repairs": decision.repairs, "errors": decision.errors, "notes": decision.notes,
                   "n_calls": len(decision.attempts), "cache_hit": all(a.cache_hit for a in decision.attempts),
                   "latency_s": round(sum(a.latency_s for a in decision.attempts), 3), **toks,
                   "serving": serving.serving_record(base_url, probe_ollama=False), "prompt_sha256": sha,
                   "passages": [{"chunk_id": r.chunk_id, "citation": r.citation} for r in chunks],
                   "skipped": skipped, "ts": time.time(),
                   "retrieved_articles": list(dict.fromkeys(r.article_number for r in ret["out"].ranked))}
            append(decisions_path, out)
            print(f"  {q.id} t{turn}: expected {out['expected_action']:8s} -> {out['action']:8s} [{decision.status}]", flush=True)
        if b_rec is None:
            continue
        writer = None
        if out["action"] == "answer":
            try:
                writer = m5.reuse_answer(b_rec, prompt_hash(writer_messages(text, ret["context"])))
            except m5.PromptMismatch as e:
                sys.exit(f"STOP: {e}")
        final = m5.final_action(out["action"], writer)
        append(c_path, {**b_rec, "router_action": out["action"], "v1_action": final,
                        "answer": writer["answer"] if writer else None, "writer_reused": writer is not None})
        finished += 1
    print(f"done: {len(read_jsonl(decisions_path))}/{len(items)} decisions, {finished} complete C rows")


# ---------------------------------------------------------------------------------------- judge

def eligible(rec: dict, q) -> bool:
    """Rows whose answer is judged: answerable turn-1 rows and clarify turn-2 rows with turn2_action 'answer'."""
    if rec["turn"] == 2:
        return q.turn2_action == "answer"
    return q.expected_action.startswith("answer")


def run_judge(questions, systems=None, out_path: Path | None = None, prior: Path | None = None) -> None:
    """Defaults = the M5 run. M7 names its own systems and output file; `prior` = a finished judge file whose
    identical inputs are reused."""
    systems = systems or (("A", A_PATH), ("B", B_PATH), ("C", C_PATH), ("C2", C2_PATH))
    out_path = out_path or JUDGE_PATH
    by_id = {q.id: q for q in questions}
    done = {(r["system"], r["id"], r["turn"]): r for r in read_jsonl(out_path)}
    by_hash = {r["judge_prompt_hash"]: r for r in (read_jsonl(prior) if prior else []) + list(done.values())}
    todo = []
    for system, path in systems:
        for r in read_jsonl(path):
            if eligible(r, by_id[r["id"]]) and r["v1_action"] == "answer" and (system, r["id"], r["turn"]) not in done:
                todo.append((system, r))
    print(f"judge: {len(done)} done, {len(todo)} to do")
    pacer = Pacer(7500, 6.5)  # as scripts/run_judge.py (Groq 8K TPM / 10 RPM)
    for i, (system, r) in enumerate(todo):
        q = by_id[r["id"]]
        msgs = judge_v2.build_messages(r["question_sent"], r["context"], q.key_facts, r["answer"])
        h = prompt_hash(msgs)
        base = {"system": system, "id": r["id"], "turn": r["turn"], "judge_prompt_hash": h}
        if h in by_hash:  # identical answer on identical context: judged once
            prev = by_hash[h]
            rec = {**prev, **base, "reused_from": prev.get("reused_from") or prev["system"]}
        else:
            chars = sum(len(m["content"]) for m in msgs)
            if not cached(FROZEN_JUDGE_ROLE, msgs, temperature=0):
                pacer.wait(chars // 4 + 500)
            try:
                res = judge_v2.judge_row(FROZEN_JUDGE_ROLE, r["question_sent"], r["context"], q.key_facts, r["answer"])
            except (DailyLimitReached, TransportError) as e:
                print(f"STOP: {e}. {i}/{len(todo)} of this run done; rerun resumes from the cache.")
                return
            if not res.cache_hit:
                pacer.record((res.usage or {}).get("total_tokens") or chars // 4 + 500)
            rec = {**base, "status": res.status, "scores": res.scores, "error": res.error, "repaired": res.repaired,
                   "attempts": res.attempts, "cache_hit": res.cache_hit, "usage": res.usage, "latency_s": res.latency_s,
                   "model": res.model, "provider": res.provider, "serving_host": res.serving_host, "reused_from": None,
                   "ts": time.time()}
            if res.status != "ok":
                rec.update(raw_text=res.raw_text, raw_text_repair=res.raw_text_repair)
        append(out_path, rec)
        by_hash[h] = rec
        print(f"  {system} {r['id']} t{r['turn']}: {rec['status']}{' (reused)' if rec['reused_from'] else ''}", flush=True)
    print("done")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["budget", "b", "c", "c2-inputs", "c2", "judge"])
    step = ap.parse_args().step
    questions = load_questions(DATASET)
    items = work_items(questions)
    assert len(items) == 62, len(items)
    if step == "judge":
        run_judge(questions)
    else:
        steps = {"budget": budget, "b": run_b, "c": run_c, "c2-inputs": inputs_c2,
                 "c2": lambda i: run_c(i, mapped_five, C2_DECISIONS, C2_PATH)}
        steps[step](items)


if __name__ == "__main__":
    main()
