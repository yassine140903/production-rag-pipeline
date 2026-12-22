"""Write eval_runs/m5/BASELINES.md from the run files (no LLM calls, no services).

  python scripts/report_m5.py

A = eval_runs/m3/v1_test.jsonl, B = v1_r2_test.jsonl, C = router_r2_test.jsonl, judge scores = judge.jsonl.
A system whose run file is incomplete is reported as "not run". Text under "## Notes" is kept across reruns.
"""
from __future__ import annotations

import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dataset_schema import article_number, load_questions
from pipelines.evaluation import m5
from scripts.run_m5 import (A_PATH, B_PATH, C_DECISIONS, C_PATH, DATASET, C2_DECISIONS, C2_PATH, JUDGE_PATH, OUT, eligible,
                           read_jsonl, work_items)
from scripts.tune_retrieval_v2 import score_row, summarise

NAMES = {"A": "A: v1 as shipped", "B": "B: v1 + retrieval v2", "C": "C: router on retrieval v2 (input defect, rerun pending)",
         "C2": "C2: router on retrieval v2, D50 passages"}
ACTIONS = ("answer", "clarify", "decline", "invalid")
_ARTICLE = re.compile(r"GDPR Article (\d+)")


def table(head: list, rows: list[list]) -> list[str]:
    return ["| " + " | ".join(map(str, head)) + " |", "|" + "---|" * len(head)] + \
           ["| " + " | ".join(map(str, r)) + " |" for r in rows] + [""]


def expected(q, turn: int) -> str:
    if turn == 2:
        return q.turn2_action
    return "answer" if q.expected_action.startswith("answer") else q.expected_action


def frac(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "n=0"


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, max(0, round(p * len(s) + 0.5) - 1))]


def main() -> None:
    by_id = {q.id: q for q in load_questions(DATASET)}
    runs = {}
    all_keys = [(q.id, t) for q, t, _ in work_items(list(by_id.values()))]
    judged_keys = [(q.id, t) for q, t, _ in work_items(list(by_id.values()))
                   if eligible({"turn": t}, q)]
    for system, path in (("A", A_PATH), ("B", B_PATH), ("C", C_PATH), ("C2", C2_PATH)):
        recs = {(r["id"], r["turn"]): r for r in read_jsonl(path)}
        # A system is reported once every judged row is there; other missing rows shrink n and are listed.
        if all(k in recs for k in judged_keys):
            runs[system] = recs
    judge = {(r["system"], r["id"], r["turn"]): r for r in read_jsonl(JUDGE_PATH)}
    missing = [NAMES[s] for s in NAMES if s not in runs and s != "C2"]
    if "C2" in runs:
        NAMES["C"] = "C: router on retrieval v2 (input defect, replaced by C2)"

    # correctness per answerable row; None = answered but no usable judge score (excluded and counted)
    scores: dict = {}
    unjudged: dict = {s: [] for s in runs}
    for s, recs in runs.items():
        for key, r in recs.items():
            q = by_id[r["id"]]
            if not eligible(r, q):
                continue
            j = judge.get((s, *key))
            if r["v1_action"] == "answer" and (j is None or j["status"] != "ok"):
                unjudged[s].append(f"{key[0]} t{key[1]}")
                continue
            verdicts = [f["verdict"] for f in j["scores"]["key_facts"]] if r["v1_action"] == "answer" else None
            scores[(s, *key)] = m5.score_correctness(r["v1_action"], verdicts, len(q.key_facts))

    md = ["# M5: baselines on test", ""]
    if missing:
        md += [f"**Incomplete: not run yet: {', '.join(missing)}.**", ""]

    for s, recs in runs.items():
        gone = [f"{i} t{t}" for i, t in all_keys if (i, t) not in recs]
        if gone:
            md += [f"**{NAMES[s]}: {len(recs)}/62 rows; missing (writer call pending): {', '.join(gone)}.**", ""]

    md += ["## Actions", ""]
    if "C" in runs:
        abstained = sum(r["router_action"] == "answer" and r["v1_action"] == "decline" for r in runs["C"].values())
        md += ["C's actions are end-to-end, not the router's choice alone: when the router chose \"answer\" and the writer "
               f"abstained, the row counts as `decline` ({abstained} of C's {len(runs['C'])} rows).", ""]
    for turn, label in ((1, "Turn 1"), (2, "Clarify turn 2")):
        md += [f"### {label}: confusion matrix, expected (rows) vs actual (columns)", ""]
        for s, recs in runs.items():
            rows = []
            for exp in ("answer", "clarify", "decline"):
                got = [r["v1_action"] for r in recs.values() if r["turn"] == turn and expected(by_id[r["id"]], turn) == exp]
                if got:
                    rows.append([exp, *[got.count(a) for a in ACTIONS], len(got)])
            md += [f"**{NAMES[s]}**", "", *table(["expected \\ actual", *ACTIONS, "n"], rows)]

    def acc(recs, pick) -> str:
        sel = [r for r in recs.values() if pick(by_id[r["id"]], r["turn"])]
        return frac(sum(r["v1_action"] == expected(by_id[r["id"]], r["turn"]) for r in sel), len(sel))

    cats = [("answer_single", lambda q, t: t == 1 and q.expected_action == "answer_single"),
            ("answer_multi", lambda q, t: t == 1 and q.expected_action == "answer_multi"),
            ("clarify", lambda q, t: t == 1 and q.expected_action == "clarify"),
            ("decline", lambda q, t: t == 1 and q.expected_action == "decline"),
            ("all turn 1", lambda q, t: t == 1), ("clarify turn 2", lambda q, t: t == 2)]
    md += ["## Action accuracy per category", "",
           *table(["category", *[NAMES[s] for s in runs]], [[c, *[acc(runs[s], f) for s in runs]] for c, f in cats])]

    md += ["## Declines by difficulty (turn 1, correct / expected declines)", "",
           *table(["difficulty", *[NAMES[s] for s in runs]],
                  [[d, *[acc(runs[s], lambda q, t: t == 1 and q.expected_action == "decline" and q.decline_difficulty == d)
                         for s in runs]] for d in ("easy", "medium", "hard")])]
    md += ["## Clarify: natural vs derived (correct action)", ""]
    rows = []
    for label, derived in (("natural", False), ("derived", True)):
        for turn in (1, 2):
            rows.append([f"{label}, turn {turn}",
                         *[acc(runs[s], lambda q, t: t == turn and q.expected_action == "clarify"
                               and bool(q.derived_from) == derived) for s in runs]])
    md += table(["rows", *[NAMES[s] for s in runs]], rows)

    md += ["## Correctness (headline metric, D44)", "",
           "Headline: every answerable row; a row without an answer counts 0 key facts (D46). "
           "\"Answered only\" covers the rows the system answered. Score is 1-5 (D9c).", ""]
    groups = [("Turn 1, all answerable", 1, ("answer_single", "answer_multi")), ("Turn 1, single", 1, ("answer_single",)),
              ("Turn 1, multi", 1, ("answer_multi",)), ("Clarify turn 2", 2, ("clarify",))]
    rows = []
    for label, turn, cats_ in groups:
        for s in runs:
            sel = [v for (sys_, i, t), v in scores.items() if sys_ == s and t == turn and by_id[i].expected_action in cats_]
            if not sel:
                continue
            c = m5.summarise_correctness(sel)
            cells = []
            for part in ("headline", "answered_only"):
                a = c[part]
                cells += [f"{a['mean_score']:.2f}" if a["n"] else "-", frac(a["facts_present"], a["facts_total"]), a["n"]]
            rows.append([label, NAMES[s], *cells])
    md += table(["rows", "system", "headline score", "headline key facts", "n",
                 "answered-only score", "answered-only key facts", "n"], rows)
    if any(unjudged.values()):
        md += [f"Answered rows without a usable judge score (excluded from correctness): {unjudged}", ""]

    md += ["## Faithfulness (answered answerable rows)", "",
           "Judge-vs-author agreement on pass/fail is κ = 0.194 (n=25), close to none, and the judge is more lenient than "
           "the author, so these scores are probably too high. They are never used to claim one system beats another (D44).", ""]
    rows = []
    for s in runs:
        for turn in (1, 2):
            v = [j["scores"]["faithfulness"]["score"] for (sys_, i, t), j in judge.items()
                 if sys_ == s and t == turn and j["status"] == "ok"]
            if v:
                rows.append([NAMES[s], turn, f"{statistics.mean(v):.2f}", frac(sum(x >= 4 for x in v), len(v)), len(v)])
    md += table(["system", "turn", "mean 1-5", "pass (>= 4)", "n"], rows)

    md += ["## Retrieval (answerable rows; C retrieves exactly as B)", ""]
    rows = []
    for turn in (1, 2):
        for s in runs:
            per = []
            for r in runs[s].values():
                q = by_id[r["id"]]
                if r["turn"] != turn or not eligible(r, q):
                    continue
                row = {"id": q.id, "multi": len(q.relevant_articles) > 1 if turn == 2 else q.expected_action == "answer_multi",
                       "relevant": sorted({article_number(a) for a in q.relevant_articles})}
                context = [int(a) for p in r["parent_citations"] for a in _ARTICLE.findall(p)[:1]]
                per.append(score_row(row, r["retrieved_articles"][:5], context))
            m = summarise(per)
            rows.append([turn, NAMES[s], f"{100 * m['writer_context_recall']:.1f}%", f"{100 * m['recall5']:.1f}%",
                         f"{m['all_found_top5_multi']}/{m['n_multi']}", f"{m['all_found_context_multi']}/{m['n_multi']}",
                         m["n_rows"]])
    md += table(["turn", "system", "writer-context recall", "Recall@5", "all-found@5 (multi)",
                 "all-found in context (multi)", "n"], rows)

    md += ["## Rows where headline correctness changed, A -> B", ""]
    if "B" in runs:
        rows = []
        for (s, i, t), a in sorted(scores.items()):
            b = scores.get(("B", i, t))
            if s != "A" or b is None or (a["score"], a["present"]) == (b["score"], b["present"]):
                continue
            way = "up" if (b["score"], b["present"]) > (a["score"], a["present"]) else "down"
            show = lambda x: f"{x['present']}/{x['total']} facts, score {x['score']}" + ("" if x["answered"] else " (no answer)")
            rows.append([i, t, way, show(a), show(b)])
        md += [f"Up: {sum(r[2] == 'up' for r in rows)}, down: {sum(r[2] == 'down' for r in rows)}.", "",
               *table(["id", "turn", "direction", "A", "B"], rows)]
    else:
        md += ["B not run.", ""]

    md += ["## Requests, tokens and latency per role", "",
           "Counted from the run records, so cached replays show the original call's tokens and latency.", ""]
    rows = []

    def add(role: str, calls: list[tuple[int, int, float]]) -> None:
        if calls:
            lat = [c[2] for c in calls]
            rows.append([role, sum(c[0] for c in calls), f"{sum(c[1] for c in calls):,}",
                         f"{statistics.median(lat):.2f}", f"{pct(lat, 0.95):.2f}", len(calls)])

    for s in ("A", "B"):
        add(f"writer ({s})", [(1, r["usage"]["total_tokens"], r["latency_s"]) for r in runs.get(s, {}).values() if r.get("usage")])
    if "C2" in runs:
        add("decider (C2)", [(r["n_calls"], r["total_tokens"], r["latency_s"]) for r in read_jsonl(C2_DECISIONS)])
    if "C" in runs:
        add("decider (C)", [(r["n_calls"], r["total_tokens"], r["latency_s"]) for r in read_jsonl(C_DECISIONS)])
        rows.append(["writer (C)", 0, "0", "-", "-", "reuses B"])
    for s in runs:
        add(f"judge ({s})", [(1 + bool(j["repaired"]), j["usage"]["total_tokens"], j["latency_s"])
                             for (sys_, _, _), j in judge.items() if sys_ == s and not j["reused_from"]])
    if "C" in runs:
        rows.append(["judge (C)", 0, "0", "-", "-", "identical to B: reused"])
    md += table(["role", "requests", "tokens", "p50 s", "p95 s", "n records"], rows)

    path = OUT / "BASELINES.md"
    text = "\n".join(md)
    if path.exists():
        _, mark, notes = path.read_text(encoding="utf-8").partition("\n## Notes")
        text += mark + notes
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
