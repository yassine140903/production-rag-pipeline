"""v1 on the real-question test split with the D12 writer (M3a, D37).

New script (the existing `pipelines/evaluation/pipeline.py` runs the 35-row gold set with Mistral and
stays untouched). Retrieval + prompt are v1's (`pipelines/evaluation/v1_runner.py`).

  python scripts/run_v1_eval.py --budget      # Task 0: build every writer prompt, NO API call
  python scripts/run_v1_eval.py --run         # Task 1: call the writer (cached, resumable)
  python scripts/run_v1_eval.py --summary     # summary of eval_runs/m3/v1_test.jsonl (no API call)

Turn 1 = the question (all 55 test rows). Turn 2 = question + missing_info for clarify rows whose
turn2_action == "answer" (D2). Output: eval_runs/m3/v1_test.jsonl, one record per (id, turn).
A rerun skips finished records and replays the rest from the LLM cache. On a daily limit or a
transport failure the run stops cleanly and reports how many rows finished (no loops on 429).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv(".env")

from core.dataset_schema import load_questions
from pipelines.evaluation.retrieval_metrics import recall_at_k
from pipelines.evaluation.v1_runner import (ABSTENTION, TOP_K, Pacer, build_pipeline, prompt_hash, retrieve,
                                            turn2_question, v1_action, writer_messages)

OUT = Path("eval_runs/m3/v1_test.jsonl")
DATASET = "data/real_questions.json"
# Groq gpt-oss-120b free tier as recorded in D28 (never hard-coded in code paths; used for the budget report only)
LIMITS = {"rpd": 100, "tpm": 8000, "tpd": 200_000}
# Output estimate per call (an ESTIMATE, labelled so in the report): v1 gold answers written by mistral-small
# average 246 tokens (max 625, o200k_base); reasoning at effort=low has not been measured for this model,
# the M1 spike measured 338 reasoning tokens at DEFAULT effort for gpt-oss-20b (an upper bound).
OUT_ANSWER_MEAN, OUT_ANSWER_MAX = 246, 625
TOKEN_STOP = 190_000      # stop cleanly once today's live writer tokens (usage of each response) reach this
MEASURE_AFTER = 5         # report real reasoning tokens per call after this many live calls (log only)
WINDOW_S = 24 * 3600      # "today" = the last 24 h of live calls recorded in the jsonl
REASONING_LOW_GUESS, REASONING_SPIKE_DEFAULT = 100, 338


def work_items(questions):
    """(row, turn, text_sent) for every call of the run, judge-relevant records FIRST (so an early stop still
    allows the D9 sample): the 35 answerable turn-1 rows + the 7 clarify turn-2 calls, then the 20 turn-1
    rows that are expected decline/clarify."""
    test = [q for q in questions if q.split == "test"]
    first = [(q, 1, q.question) for q in test if q.expected_action in ("answer_single", "answer_multi")]
    first += [(q, 2, turn2_question(q.question, q.missing_info))
              for q in test if q.expected_action == "clarify" and q.turn2_action == "answer"]
    rest = [(q, 1, q.question) for q in test if q.expected_action in ("decline", "clarify")]
    return first + rest


def _count_tokens(messages) -> int:
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    return sum(len(enc.encode(m["content"])) for m in messages)


def budget(pipeline, items) -> dict:
    rows, empty = [], 0
    for q, turn, text in items:
        ret = retrieve(pipeline, text)
        if not ret.context.strip():
            empty += 1
            rows.append((q.id, turn, 0))
            continue
        rows.append((q.id, turn, _count_tokens(writer_messages(text, ret.context))))
    toks = [t for _, _, t in rows if t]
    n = len(toks)
    inp = sum(toks)
    out = {"requests": n, "empty_context_no_call": empty, "turn1": sum(1 for r in rows if r[1] == 1),
           "turn2": sum(1 for r in rows if r[1] == 2), "input_tokens": inp, "input_min": min(toks),
           "input_median": statistics.median(toks), "input_max": max(toks)}
    for name, reasoning in (("low_guess", REASONING_LOW_GUESS), ("spike_default", REASONING_SPIKE_DEFAULT)):
        o = n * (OUT_ANSWER_MEAN + reasoning)
        out[f"total_{name}"] = inp + o
        out[f"share_of_tpd_{name}"] = round((inp + o) / LIMITS["tpd"], 3)
    o_max = n * (OUT_ANSWER_MAX + REASONING_SPIKE_DEFAULT)
    out["total_worst"] = inp + o_max
    out["share_of_tpd_worst"] = round((inp + o_max) / LIMITS["tpd"], 3)
    out["requests_share_of_rpd"] = round(n / LIMITS["rpd"], 2)
    out["over_tpm_alone"] = [r for r in rows if r[2] > LIMITS["tpm"]]
    return out


def _load_done() -> dict:
    done = {}
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done[(r["id"], r["turn"])] = r
    return done


def _usage_tokens(usage: dict | None) -> int:
    """Tokens one response counts against the daily cap: total_tokens, else prompt + completion (+ reasoning
    when the provider reports it separately from completion)."""
    if not usage:
        return 0
    if usage.get("total_tokens"):
        return int(usage["total_tokens"])
    return int((usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0))


def tokens_today(records, now: float | None = None) -> int:
    """Live (non-cache) writer tokens recorded in the last 24 h."""
    now = time.time() if now is None else now
    return sum(_usage_tokens(r.get("usage")) for r in records
               if r.get("cache_hit") is False and now - r.get("ts", 0) < WINDOW_S)


def run(pipeline, items) -> None:
    from core import serving
    from core.config import get_role
    from core.llm import DailyLimitReached, TransportError, call_llm

    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = _load_done()
    pacer = Pacer()
    base_url = get_role("writer").resolved_base_url()
    host = serving.serving_record(base_url, probe_ollama=False)["serving_host"]
    finished = len(done)
    used = tokens_today(done.values())
    live_usages: list[dict] = []
    measured = False
    print(f"{finished}/{len(items)} records already in {OUT}; live tokens in the last 24 h: {used:,} (stop at {TOKEN_STOP:,})")
    for q, turn, text in items:
        if (q.id, turn) in done:
            continue
        ret = retrieve(pipeline, text)
        messages = writer_messages(text, ret.context)
        rec = {"id": q.id, "turn": turn, "expected_action": q.expected_action, "turn2_action": q.turn2_action,
               "split": q.split, "question_sent": text, "top5": ret.top5, "retrieved_articles": ret.retrieved_articles(),
               "top_reranker_score": round(ret.top_score, 4), "parent_citations": ret.parent_citations,
               "context": ret.context, "prompt_hash": prompt_hash(messages), "serving_host": host, "ts": time.time()}
        if not ret.context.strip():  # v1 never calls the writer on an empty context
            rec.update(answer=ABSTENTION, v1_action="decline", model=None, provider=None, usage=None,
                       latency_s=0.0, cache_hit=None, note="empty context: no writer call")
        else:
            if used >= TOKEN_STOP:
                print(f"STOP: {used:,} tokens used in the last 24 h (limit {TOKEN_STOP:,}). {finished}/{len(items)} records "
                      f"finished; rerun later, finished records are kept and the rest resumes from the cache.")
                return
            est = _count_tokens(messages) + OUT_ANSWER_MEAN + REASONING_LOW_GUESS
            waited = pacer.wait(est)
            try:
                res = call_llm("writer", messages)
            except DailyLimitReached as e:
                print(f"STOP: daily limit reached ({e}). {finished}/{len(items)} records finished; rerun after reset.")
                return
            except TransportError as e:
                print(f"STOP: transport failure ({e}). {finished}/{len(items)} records finished; rerun resumes.")
                return
            if not res.cache_hit:
                pacer.record(res.usage.total_tokens or est)
                used += _usage_tokens(res.usage.to_dict())
                live_usages.append(res.usage.to_dict())
                if len(live_usages) == MEASURE_AFTER and not measured:
                    measured = True
                    n_left = len(items) - finished - 1
                    per_call = statistics.mean(_usage_tokens(u) for u in live_usages)
                    print(f"MEASURE after {MEASURE_AFTER} live calls: reasoning tokens per call "
                          f"{[u.get('reasoning_tokens') for u in live_usages]}, completion tokens "
                          f"{[u.get('completion_tokens') for u in live_usages]}, total per call mean {per_call:,.0f}; "
                          f"projected total for all {len(items)} records: {used + n_left * per_call:,.0f} "
                          f"(cap 200,000; stop {TOKEN_STOP:,})")
            if res.text is None or not res.text.strip():
                print(f"STOP: empty writer output for {q.id} turn {turn} ({res.model_error or res.finish_reason}); "
                      f"{finished}/{len(items)} finished.")
                return
            rec.update(answer=res.text, v1_action=v1_action(res.text), model=res.model, provider=res.provider,
                       usage=res.usage.to_dict(), latency_s=round(res.latency_s, 3), cache_hit=res.cache_hit,
                       finish_reason=res.finish_reason, paced_wait_s=round(waited, 1))
        with OUT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        finished += 1
        print(f"  {q.id} t{turn} -> {rec['v1_action']} ({'cache' if rec.get('cache_hit') else 'live'})")
    print(f"done: {finished}/{len(items)} records in {OUT}")


def summary(questions) -> dict:
    by_id = {q.id: q for q in questions}
    recs = list(_load_done().values())
    out: dict = {"records": len(recs)}
    cnt: dict = {}
    for r in recs:
        key = r["expected_action"] if r["turn"] == 1 else "clarify_turn2"
        cnt.setdefault(key, {"answer": 0, "decline": 0})[r["v1_action"]] += 1
    out["v1_action_by_expected"] = cnt
    rec_vals, multi_all = {}, []
    for r in recs:
        q = by_id[r["id"]]
        if q.expected_action == "decline" or (q.expected_action == "clarify" and r["turn"] == 1) or not q.relevant_articles:
            continue
        if q.expected_action == "clarify" and q.turn2_action != "answer":
            continue
        rel = {f"{a.split('(')[0]}" for a in q.relevant_articles}
        got = [str(a) for a in r["retrieved_articles"]]
        val = recall_at_k(got, rel, TOP_K)
        grp = "answerable_turn1" if r["turn"] == 1 else "clarify_turn2"
        rec_vals.setdefault(grp, []).append(val)
        if q.expected_action == "answer_multi" and r["turn"] == 1:
            multi_all.append(set(got[:TOP_K]) >= rel)
    out["recall_at_5_fraction"] = {g: {"n": len(v), "mean": round(sum(v) / len(v), 4)} for g, v in rec_vals.items()}
    out["all_found_rate_answer_multi_turn1"] = ({"n": len(multi_all), "rate": round(sum(multi_all) / len(multi_all), 4)}
                                                if multi_all else None)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--budget", action="store_true")
    g.add_argument("--run", action="store_true")
    g.add_argument("--summary", action="store_true")
    args = ap.parse_args()
    questions = load_questions(DATASET)
    items = work_items(questions)
    if args.summary:
        print(json.dumps(summary(questions), indent=2))
        return
    pipeline = build_pipeline()
    if args.budget:
        print(json.dumps(budget(pipeline, items), indent=2))
    else:
        run(pipeline, items)


if __name__ == "__main__":
    main()
