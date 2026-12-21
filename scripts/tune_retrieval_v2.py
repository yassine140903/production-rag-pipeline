"""M4b Task 2: D41 tuning of retrieval v2 on the DEV answerable rows (25). No LLM calls. Never touches test.

Steps (D41, keep-the-winner, in order): 1 pool 20 vs 64 -> 2 rerank on vs off -> 3 bm25_weight 1/1.5/2 -> 4 rrf k 10/30/60/100.
Start: v1's values (pool 20, rerank on, weight 1, k 60) with D40 + D42 on. Step 5 (synonyms) is NOT run.
Keep rule: a change is kept only if it finds >= 2 more relevant articles (pooled, in the writer's context) than the
current setting; otherwise the current (earlier, v1) setting stays. Among eligible candidates of one step: most found,
then Recall@5, then the smaller change. Also reports v1 as shipped and "v1 + D40 + D42 only".

Usage: my_env/Scripts/python.exe scripts/tune_retrieval_v2.py
Writes eval_runs/m4/tuning_dev.json and eval_runs/m4/TUNING.md.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from core.dataset_schema import article_number, load_questions
from pipelines.evaluation.v1_runner import build_pipeline, retrieve as v1_retrieve
from pipelines.query.bm25_retriever import BM25Retriever
from pipelines.query.dense_retriever import DenseRetriever
from pipelines.retrieval_v2.index import COLLECTION_V2, INDEX_V2
from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2

OUT = ROOT / "eval_runs" / "m4"
MIN_GAIN = 2  # articles (pooled, writer context) a change must add to be kept
START = RetrievalConfig()  # pool 20, rerank on, weight 1, k 60, synonyms off
STEPS = [
    ("1. Rerank pool", [("pool=64", {"rerank_pool": 64})]),
    ("2. Reranker", [("rerank=off", {"rerank": False})]),
    ("3. BM25 weight in RRF", [("bm25_weight=1.5", {"bm25_weight": 1.5}), ("bm25_weight=2", {"bm25_weight": 2.0})]),
    ("4. RRF k", [("k=10", {"rrf_k": 10}), ("k=30", {"rrf_k": 30}), ("k=100", {"rrf_k": 100})]),
]
_CITATION_ARTICLE = re.compile(r"GDPR Article (\d+)")


def load_dev() -> list[dict]:
    rows = []
    for q in load_questions(ROOT / "data" / "real_questions.json"):
        if q.split == "dev" and q.expected_action in ("answer_single", "answer_multi") and q.relevant_articles:
            rows.append({"id": q.id, "question": q.question, "multi": q.expected_action == "answer_multi",
                         "relevant": sorted({article_number(a) for a in q.relevant_articles})})
    return rows


def score_row(row: dict, top5: list[int], context: list[int]) -> dict:
    rel = set(row["relevant"])
    return {"id": row["id"], "relevant": row["relevant"], "top5": top5, "context": context,
            "found_context": len(rel & set(context)), "found_top5": len(rel & set(top5)), "n_relevant": len(rel),
            "recall_context": len(rel & set(context)) / len(rel), "recall5": len(rel & set(top5)) / len(rel),
            "all_found_top5": rel <= set(top5), "all_found_context": rel <= set(context), "multi": row["multi"]}


def summarise(per_row: list[dict]) -> dict:
    multi = [r for r in per_row if r["multi"]]
    return {"n_rows": len(per_row), "n_relevant": sum(r["n_relevant"] for r in per_row),
            "found_context": sum(r["found_context"] for r in per_row),
            "writer_context_recall": statistics.mean(r["recall_context"] for r in per_row),
            "found_top5": sum(r["found_top5"] for r in per_row),
            "recall5": statistics.mean(r["recall5"] for r in per_row),
            "n_multi": len(multi), "all_found_top5_multi": sum(r["all_found_top5"] for r in multi),
            "all_found_context_multi": sum(r["all_found_context"] for r in multi)}


def run_v1_shipped(pipeline, rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        r = v1_retrieve(pipeline, row["question"])
        context = [int(a) for p in r.parent_citations for a in _CITATION_ARTICLE.findall(p)[:1]]
        out.append(score_row(row, r.retrieved_articles()[:5], context))
    return out


def run_config(v2: RetrievalV2, rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        o = v2.retrieve(row["question"])
        out.append(score_row(row, o.top5_articles(), o.context_articles()))
    return out


def choose(current: dict, candidates: list[tuple[str, dict, dict]]) -> tuple[str | None, str]:
    """candidates: (label, overrides, summary). The best one that beats `current` by >= MIN_GAIN found articles,
    else None. Ties: higher Recall@5, then the earlier (smaller) change."""
    eligible = [c for c in candidates if c[2]["found_context"] - current["found_context"] >= MIN_GAIN]
    if not eligible:
        return None, f"no change finds >= {MIN_GAIN} more articles; current setting kept"
    best = max(eligible, key=lambda c: (c[2]["found_context"], c[2]["recall5"], -candidates.index(c)))
    return best[0], f"{best[0]} finds {best[2]['found_context'] - current['found_context']:+d} articles"


def fmt(s: dict) -> list:
    return [f"{100 * s['writer_context_recall']:.1f}%", f"{100 * s['recall5']:.1f}%",
            f"{s['all_found_top5_multi']}/{s['n_multi']}", f"{s['all_found_context_multi']}/{s['n_multi']}",
            f"{s['found_context']}/{s['n_relevant']} ({100 * s['found_context'] / s['n_relevant']:.1f}%)",
            f"{s['found_top5']}/{s['n_relevant']}", s["n_rows"]]


HEAD = ["Configuration", "Writer-context recall", "Recall@5", "All-found@5 (multi)", "All-found in context (multi)",
        "Found in context / relevant", "Found in top-5 / relevant", "n rows"]


def table(rows: list[list]) -> str:
    lines = ["| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def main() -> None:
    rows = load_dev()
    if len(rows) != 25:
        sys.exit(f"expected 25 labelled dev answer rows, found {len(rows)}: export the dev labels first (Task 0)")
    pipeline = build_pipeline()
    v2 = RetrievalV2(DenseRetriever(pipeline.dense_retriever.client, pipeline.dense_retriever.embedder, COLLECTION_V2),
                     BM25Retriever(pipeline.bm25_retriever.client, INDEX_V2), pipeline.reranker, START,
                     es_client=pipeline.bm25_retriever.client, index=INDEX_V2)

    log: dict = {"n_rows": len(rows), "keep_rule": f">= {MIN_GAIN} more articles found in the writer context (pooled)",
                 "rows": [r["id"] for r in rows]}
    md = ["# M4b: retrieval v2 tuning on DEV (D41)", "",
          f"Dev answerable rows with labels: n={len(rows)} ({sum(r['multi'] for r in rows)} multi, "
          f"{sum(not r['multi'] for r in rows)} single); {sum(len(r['relevant']) for r in rows)} relevant articles. "
          "No test rows, no LLM calls. Retrieval v2 = new `*_v2` index (D42 chunk rule) + D40 context assembly, always on.", "",
          f"Selection metric: writer-context recall, counted as articles found (pooled). A change is kept only if it finds "
          f">= {MIN_GAIN} more articles than the current setting; otherwise the current setting stays. "
          "Recall@5 is the tie-break between eligible candidates.", ""]

    shipped = run_v1_shipped(pipeline, rows)
    base_rows = run_config(v2, rows)
    log["v1_as_shipped"] = {"summary": summarise(shipped), "per_row": shipped}
    log["v1_plus_D40_D42"] = {"config": START.__dict__, "summary": summarise(base_rows), "per_row": base_rows}
    md += ["## Reference points", "",
           table([["v1 as shipped (v1 index, summed-score context)", *fmt(summarise(shipped))],
                  ["v1 + D40 + D42 only (" + START.label() + ")", *fmt(summarise(base_rows))]])]

    current_cfg, current = START, summarise(base_rows)
    log["steps"] = []
    for name, candidates in STEPS:
        results = []
        for label, overrides in candidates:
            cfg = RetrievalConfig(**{**current_cfg.__dict__, **overrides})
            per_row = run_config(v2.with_config(cfg), rows)
            results.append((label, overrides, summarise(per_row), per_row, cfg))
        winner, why = choose(current, [(l, o, s) for l, o, s, _, _ in results])
        md += [f"## Step {name}", "", f"Current setting entering the step: `{current_cfg.label()}`", "",
               table([[f"current ({current_cfg.label()})", *fmt(current)]] +
                     [[f"{l} ({c.label()})", *fmt(s)] for l, _, s, _, c in results])]
        step = {"step": name, "entering": current_cfg.__dict__, "current_summary": current,
                "candidates": [{"label": l, "config": c.__dict__, "summary": s, "per_row": p} for l, _, s, p, c in results]}
        if winner:
            _, overrides, s, _, cfg = next(r for r in results if r[0] == winner)
            current_cfg, current = cfg, s
        step.update(kept=winner or "current", reason=why, setting_after=current_cfg.__dict__)
        log["steps"].append(step)
        md += [f"**Kept: {winner or 'current setting'}** ({why}). Setting after the step: `{current_cfg.label()}`", ""]

    log["final"] = {"config": current_cfg.__dict__, "summary": current}
    md += ["## Final setting (steps 1-4; synonyms not run)", "", f"`{current_cfg.label()}`", "",
           table([["final", *fmt(current)], ["v1 as shipped", *fmt(summarise(shipped))]])]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tuning_dev.json").write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    report, text = OUT / "TUNING.md", "\n".join(md)
    if report.exists():  # keep the hand-written notes across reruns
        _, mark, notes = report.read_text(encoding="utf-8").partition("\n## Notes and caveats")
        text += mark + notes
    report.write_text(text, encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
