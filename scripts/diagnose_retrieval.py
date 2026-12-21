"""M4a: where does v1 retrieval lose the relevant articles? Read-only, no LLM calls.

Groups: test turn 1 (35 answerable rows), test clarify turn 2 (7), gold (35).
Ranks are *article* ranks: position in the list of distinct articles in chunk-rank order, which is
how v1's Recall@5 is computed (pipeline_adapter). Chunk ranks are kept in the JSON.

Usage: my_env/Scripts/python.exe scripts/diagnose_retrieval.py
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
from pipelines.evaluation.v1_runner import build_pipeline, turn2_question
from pipelines.query.bm25_retriever import BM25Retriever
from pipelines.query.dense_retriever import DenseRetriever
from pipelines.query.query_preprocessor import preprocess_query
from pipelines.query.rrf_fusion import rrf_fuse

OUT = ROOT / "eval_runs" / "m4"
DEEP = 100
KS = (5, 10, 20, 50)
STAGES = ("dense", "bm25", "rrf", "rerank")
STAGE_LABEL = {"dense": "Dense", "bm25": "BM25", "rrf": "RRF (100+100)", "rerank": "RRF+rerank (v1)"}
GROUPS = {"test_t1": "Test turn 1", "test_t2": "Test clarify turn 2", "gold": "Gold"}
CATEGORIES = ("not_in_either_top100", "dense_only", "bm25_only", "lost_in_fusion", "lost_in_rerank", "cut_at_5")


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def article_ranking(results) -> list[int]:
    return list(dict.fromkeys(r.article_number for r in results))


def rank_of(item, ranking: list) -> int | None:
    return ranking.index(item) + 1 if item in ranking else None


def classify(dense: int | None, bm25: int | None, final: int | None) -> str | None:
    """None = hit (final article rank <= 5). `final` is None if not among v1's rerank candidates."""
    if final is not None:
        if final <= 5:
            return None
        return "cut_at_5" if final <= 10 else "lost_in_rerank"
    if dense is None and bm25 is None:
        return "not_in_either_top100"
    if bm25 is None:
        return "dense_only"
    if dense is None:
        return "bm25_only"
    return "lost_in_fusion"


def load_queries() -> list[dict]:
    rows = []
    for q in load_questions(ROOT / "data" / "real_questions.json"):
        if q.split != "test":
            continue
        arts = sorted({article_number(a) for a in q.relevant_articles})
        if q.expected_action.startswith("answer"):
            rows.append({"id": q.id, "group": "test_t1", "query": q.question, "relevant": arts})
        elif q.expected_action == "clarify" and q.turn2_action == "answer":
            rows.append({"id": q.id, "group": "test_t2",
                         "query": turn2_question(q.question, q.missing_info), "relevant": arts})
    gold = json.loads((ROOT / "data" / "gold_dataset.json").read_text(encoding="utf-8"))["samples"]
    for i, s in enumerate(gold, start=1):
        arts = sorted({int(a.removeprefix("GDPR Article ")) for a in s["relevant_sources"]})
        rows.append({"id": f"G{i:02d}", "group": "gold", "query": s["query"], "relevant": arts})
    return rows


def article_stats(es) -> dict[int, dict]:
    hits = es.search(index="gdpr_chunks", size=1000, query={"match_all": {}})["hits"]["hits"]
    out: dict[int, dict] = {}
    for h in hits:
        src = h["_source"]
        a = out.setdefault(src["article"], {"tokens": set(), "chunk_lengths": []})
        a["tokens"] |= set(tokens(src["text"]))
        if src.get("parent_id"):
            a["chunk_lengths"].append(len(tokens(src["text"])))
    return out


def diagnose(row: dict, p, deep_dense, deep_bm25, arts: dict) -> dict:
    query = row["query"]
    flt = preprocess_query(query)["article_filter"]
    # v1's own path (top 20 + top 20 -> RRF top 20 -> cross-encoder)
    v1_dense = p.dense_retriever.retrieve(query)
    v1_bm25 = p.bm25_retriever.retrieve(query, article_filter=flt)
    v1_fused = rrf_fuse(v1_dense, v1_bm25)
    all_scored = p.reranker.rerank(query, v1_fused)  # reranker.top_n raised to 20 in main()
    v1_top10 = all_scored[:10]
    # deep lists
    dense = deep_dense.retrieve(query)
    bm25 = deep_bm25.retrieve(query, article_filter=flt)
    fused = rrf_fuse(dense, bm25, k=60, top_n=DEEP)

    lists = {"dense": dense, "bm25": bm25, "rrf": fused, "rerank": all_scored}
    rankings = {s: article_ranking(r) for s, r in lists.items()}
    v1_dense_arts, v1_bm25_arts = article_ranking(v1_dense), article_ranking(v1_bm25)
    context_arts = [int(n) for n in re.findall(r"^\[Source: GDPR Article (\d+)",
                                               p.context_assembler.assemble(v1_top10), re.M)]

    q_tokens = set(tokens(query))
    relevant = []
    for a in row["relevant"]:
        ranks = {s: rank_of(a, rankings[s]) for s in STAGES}
        chunk_ranks = {s: next((i for i, r in enumerate(lists[s], 1) if r.article_number == a), None)
                       for s in STAGES}
        info = arts[a]
        relevant.append({
            "article": a,
            "article_rank": ranks,
            "chunk_rank": chunk_ranks,
            "category": classify(ranks["dense"], ranks["bm25"], ranks["rerank"]),
            "in_v1_top20_of_a_retriever": a in v1_dense_arts or a in v1_bm25_arts,
            "in_writer_context": a in context_arts,
            "overlap": len(q_tokens & info["tokens"]) / len(q_tokens),
            "chunk_count": len(info["chunk_lengths"]),
            "mean_chunk_words": statistics.mean(info["chunk_lengths"]),
        })
    return {
        **row,
        "query_words": len(tokens(query)),
        "article_filter": flt,
        "relevant_detail": relevant,
        "rankings": {s: r[:50] for s, r in rankings.items()},
        "top5": rankings["rerank"][:5],
        "writer_context_articles": context_arts,
        "top_reranker_score": round(all_scored[0].score, 4) if all_scored else None,
        "v1_top5_chunk_ids": [r.chunk_id for r in v1_top10[:5]],
        "deep_prefix_matches_v1": ([r.chunk_id for r in dense[:20]] == [r.chunk_id for r in v1_dense]
                                   and [r.chunk_id for r in bm25[:20]] == [r.chunk_id for r in v1_bm25]),
    }


def recall(row: dict, stage: str, k: int) -> float:
    ranks = [d["article_rank"][stage] for d in row["relevant_detail"]]
    return sum(r is not None and r <= k for r in ranks) / len(ranks)


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.1f}%)" if d else "0/0"


def table(header: list[str], body: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in body]
    return "\n".join(lines) + "\n"


def summarise(rows: list[dict]) -> dict:
    out = {}
    for g in GROUPS:
        sub = [r for r in rows if r["group"] == g]
        details = [d for r in sub for d in r["relevant_detail"]]
        missed = [d for d in details if d["category"]]
        out[g] = {
            "n_rows": len(sub),
            "n_relevant_articles": len(details),
            "n_missed": len(missed),
            "categories": {c: sum(d["category"] == c for d in missed) for c in CATEGORIES},
            "recall": {s: {str(k): {
                "mean_fraction": statistics.mean(recall(r, s, k) for r in sub),
                "articles_found": sum(d["article_rank"][s] is not None and d["article_rank"][s] <= k
                                      for d in details),
            } for k in KS} for s in STAGES},
            "missed_in_v1_top20_of_a_retriever": sum(d["in_v1_top20_of_a_retriever"] for d in missed),
            "missed_but_in_writer_context": sum(d["in_writer_context"] for d in missed),
            "writer_context_recall": statistics.mean(
                sum(d["in_writer_context"] for d in r["relevant_detail"]) / len(r["relevant_detail"])
                for r in sub),
        }
        for name, ds in (("missed", missed), ("hit", [d for d in details if not d["category"]])):
            qw = [r["query_words"] for r in sub for d in r["relevant_detail"] if bool(d["category"]) == (name == "missed")]
            out[g][f"{name}_features"] = {
                "n": len(ds),
                "query_words": statistics.mean(qw),
                "overlap": statistics.mean(d["overlap"] for d in ds),
                "chunk_count": statistics.mean(d["chunk_count"] for d in ds),
                "mean_chunk_words": statistics.mean(d["mean_chunk_words"] for d in ds),
            } if ds else {"n": 0}
    return out


def worst_rows(rows: list[dict], n: int = 10) -> list[dict]:
    """Test rows with the lowest final recall@5; ties: worse mean RRF(100) rank (absent = 101) first."""
    test = [r for r in rows if r["group"] != "gold"]
    return sorted(test, key=lambda r: (
        recall(r, "rerank", 5),
        -statistics.mean(d["article_rank"]["rrf"] or DEEP + 1 for d in r["relevant_detail"]),
        r["id"]))[:n]


def render(rows: list[dict], s: dict) -> str:
    md = ["# M4a: retrieval failure diagnosis", "",
          "Descriptive only. It looks at TEST, so nothing here may be used to pick parameters (that happens on dev).",
          "No LLM calls. v1 code paths and parameters. Ranks are distinct-article ranks, as in v1's Recall@5.",
          "Generated by `scripts/diagnose_retrieval.py`; per-article detail in `diagnosis.json`.", "",
          "## 1. Why relevant articles are missed from the final top-5", "",
          "Unit: (query, relevant article). Percentages are of missed articles.", ""]
    body = [[c] + [pct(s[g]["categories"][c], s[g]["n_missed"]) for g in GROUPS] for c in CATEGORIES]
    body.append(["**all missed** (of relevant)"] + [pct(s[g]["n_missed"], s[g]["n_relevant_articles"]) for g in GROUPS])
    md.append(table(["Category"] + [f"{v} (n={s[g]['n_rows']} queries)" for g, v in GROUPS.items()], body))
    md += ["Order of assignment: in v1's 20 rerank candidates -> `cut_at_5` (rank 6-10) or `lost_in_rerank` "
           "(rank 11+). Otherwise by the top-100 lists: neither, one only (`dense_only` / `bm25_only`), or "
           "both (`lost_in_fusion`).", ""]
    md.append(table(["Of the missed articles"] + list(GROUPS.values()), [
        ["in the top-20 of dense or BM25 (v1's depth)"] +
        [pct(s[g]["missed_in_v1_top20_of_a_retriever"], s[g]["n_missed"]) for g in GROUPS],
        ["still in the writer's context (parent assembly)"] +
        [pct(s[g]["missed_but_in_writer_context"], s[g]["n_missed"]) for g in GROUPS],
    ]))
    md += ["## 2. Recall@k per stage", "",
           "Cells: mean per-query recall (D7) · articles found / relevant articles (pooled).",
           "RRF+rerank can only hold v1's 20 candidate chunks, so its @20 and @50 are the candidate ceiling.", ""]
    for g, label in GROUPS.items():
        md += [f"### {label} (n={s[g]['n_rows']} queries, {s[g]['n_relevant_articles']} relevant articles)", ""]
        body = []
        for stage in STAGES:
            cells = []
            for k in KS:
                c = s[g]["recall"][stage][str(k)]
                cells.append(f"{100 * c['mean_fraction']:.1f}% · {pct(c['articles_found'], s[g]['n_relevant_articles'])}")
            body.append([STAGE_LABEL[stage]] + [c for c in cells])
        md.append(table(["Stage"] + [f"@{k}" for k in KS], body))
    md.append(table(["Writer context (up to 5 parents)"] + list(GROUPS.values()),
                    [["mean recall"] + [f"{100 * s[g]['writer_context_recall']:.1f}%" for g in GROUPS]]))
    md += ["## 3. Missed vs found articles", "",
           "Means. Overlap = share of the query's unique lowercase tokens present in the article's text "
           "(stopwords included). Chunk length in words.", ""]
    body = []
    for g, label in GROUPS.items():
        for name in ("missed", "hit"):
            f = s[g][f"{name}_features"]
            if f["n"]:
                body.append([label, "missed" if name == "missed" else "found", f["n"], f"{f['query_words']:.1f}",
                             f"{100 * f['overlap']:.1f}%", f"{f['chunk_count']:.1f}", f"{f['mean_chunk_words']:.0f}"])
    md.append(table(["Group", "Articles", "n", "Query words", "Overlap", "Chunks per article", "Words per chunk"], body))
    md += ["Per missed article:", ""]
    body = [[r["id"], d["article"], d["category"], r["query_words"], f"{100 * d['overlap']:.0f}%", d["chunk_count"],
             f"{d['mean_chunk_words']:.0f}"] + [d["article_rank"][x] or "-" for x in STAGES]
            for r in rows for d in r["relevant_detail"] if d["category"]]
    md.append(table(["Row", "Art.", "Category", "Query words", "Overlap", "Chunks", "Words/chunk",
                     "Dense", "BM25", "RRF", "Rerank"], body))
    md += ["## 4. Ten worst test rows", "",
           "Lowest final recall@5; ties broken by worse mean RRF(100) rank. Turn-2 rows are marked (t2).", ""]
    body = [[r["id"] + (" (t2)" if r["group"] == "test_t2" else ""), r["query"].replace("|", "/"),
             ", ".join(f"{d['article']}" for d in r["relevant_detail"]),
             ", ".join(map(str, r["top5"])), f"{100 * recall(r, 'rerank', 5):.0f}%"]
            for r in worst_rows(rows)]
    md.append(table(["Row", "Query", "Relevant arts.", "Top-5 arts. returned", "Recall@5"], body))
    return "\n".join(md)


def main() -> None:
    queries = load_queries()
    p = build_pipeline()
    p.reranker.top_n = 20  # score every candidate; v1's top 10 = the first 10 of this list
    deep_dense = DenseRetriever(client=p.dense_retriever.client, embedder=p.dense_retriever.embedder, top_k=DEEP)
    deep_bm25 = BM25Retriever(client=p.bm25_retriever.client, top_k=DEEP)
    arts = article_stats(p.bm25_retriever.client)
    rows = [diagnose(q, p, deep_dense, deep_bm25, arts) for q in queries]
    summary = summarise(rows)

    # sanity: same final top-5 chunks as the M3a v1 run
    logged = {}
    for line in (ROOT / "eval_runs" / "m3" / "v1_test.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        logged[(rec["id"], str(rec["turn"]))] = [c["chunk_id"] for c in rec["top5"]]
    test = [r for r in rows if r["group"] != "gold"]
    same = sum(logged.get((r["id"], "1" if r["group"] == "test_t1" else "2")) == r["v1_top5_chunk_ids"] for r in test)
    checks = {
        "test_top5_chunks_match_m3a_run": f"{same}/{len(test)}",
        "deep_top20_equals_v1_top20": f"{sum(r['deep_prefix_matches_v1'] for r in rows)}/{len(rows)}",
        "gold_recall_at_5": round(summary["gold"]["recall"]["rerank"]["5"]["mean_fraction"], 4),
    }

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "diagnosis.json").write_text(json.dumps(
        {"checks": checks, "summary": summary, "worst_test_rows": [r["id"] for r in worst_rows(rows)],
         "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    report = OUT / "DIAGNOSIS.md"
    md = render(rows, summary)
    if report.exists():  # keep the hand-written observations across reruns
        _, mark, notes = report.read_text(encoding="utf-8").partition("\n## 5. Observations")
        md += mark + notes
    report.write_text(md, encoding="utf-8")
    print(json.dumps(checks))


if __name__ == "__main__":
    main()
