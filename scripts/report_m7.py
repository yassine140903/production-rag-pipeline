"""Write eval_runs/m7/RESULTS.md and agent_traces.jsonl from the run files (no LLM calls, no services). Numbers only.

  python scripts/report_m7.py

Baseline = M3's v1 run, Better retrieval = M5 B, Router = M5 C2 (Cloudflare), Agent = eval_runs/m7/agent_test.jsonl.
Judge scores: eval_runs/m5/judge.jsonl (Baseline, Better retrieval) and eval_runs/m7/judge.jsonl (Router, Agent).
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dataset_schema import article_number, load_questions
from core.llm import neurons
from pipelines.evaluation import m5
from scripts.decider_rule import mcnemar_exact
from scripts.report_m5 import expected, frac, pct, table
from scripts.run_m5 import A_PATH, B_PATH, C2_DECISIONS, C2_PATH, DATASET, JUDGE_PATH, eligible, read_jsonl
from scripts.run_m7 import AGENT, ANSWERS, DECISIONS, JUDGE, OUT

SYSTEMS = (("A", "Baseline"), ("B", "Better retrieval"), ("C2", "Router"), ("D", "Agent"))
NAMES = dict(SYSTEMS)
ACTIONS = ("answer", "clarify", "decline", "invalid")
REASONS = ("another law", "out of searches", "fallback_form", "writer abstention", "other")
_ARTICLE = re.compile(r"GDPR Article (\d+)")


def decline_reason(rec: dict) -> str:
    """Why the agent's outcome on a row is decline (rec = its decision record)."""
    if rec["action"] == "answer":
        return "writer abstention"
    if rec["fallback_form"]:
        return "fallback_form"
    if any(p["label"] == "other_law" for p in rec["parts"]):
        return "another law"
    if rec["decisions"][-1]["searches_left"] == 0:
        return "out of searches"
    return "other"


def context_articles(system: str, rec: dict) -> set[int]:
    """Articles the writer was given. A row the Router or the Agent did not send to the writer has none."""
    if system == "C2" and rec["router_action"] != "answer":
        return set()
    return {int(a) for p in rec["parent_citations"] for a in _ARTICLE.findall(p)[:1]}


def better_worse(a: list, b: list) -> tuple[int, int, float]:
    """(rows where a > b, rows where a < b, exact two-sided p on the rows that differ)."""
    better = sum(x > y for x, y in zip(a, b))
    worse = sum(x < y for x, y in zip(a, b))
    return better, worse, mcnemar_exact(better, worse)["p"]


def main() -> None:
    by_id = {q.id: q for q in load_questions(DATASET)}
    key = lambda r: (r["id"], r["turn"])
    runs = {s: {key(r): r for r in read_jsonl(p)}
            for s, p in (("A", A_PATH), ("B", B_PATH), ("C2", C2_PATH), ("D", AGENT))}
    for s, recs in runs.items():
        if len(recs) != 62:
            raise SystemExit(f"STOP: {NAMES[s]} has {len(recs)}/62 rows.")
    keys = list(runs["D"])
    traces = {key(r): r for r in read_jsonl(DECISIONS)}
    answers = {key(r): r for r in read_jsonl(ANSWERS)}
    router = {key(r): r for r in read_jsonl(C2_DECISIONS)}
    judge = {(r["system"], r["id"], r["turn"]): r for r in read_jsonl(JUDGE_PATH) if r["system"] in ("A", "B")}
    judge.update({(r["system"], r["id"], r["turn"]): r for r in read_jsonl(JUDGE) if r["system"] in ("C2", "D")})

    exp = {k: expected(by_id[k[0]], k[1]) for k in keys}
    right = {s: {k: runs[s][k]["v1_action"] == exp[k] for k in keys} for s, _ in SYSTEMS}

    scores, unjudged = {}, {s: [] for s, _ in SYSTEMS}
    for s, _ in SYSTEMS:
        for k in keys:
            r, q = runs[s][k], by_id[k[0]]
            if not eligible(r, q):
                continue
            j = judge.get((s, *k))
            if r["v1_action"] == "answer" and (j is None or j["status"] != "ok"):
                unjudged[s].append(f"{k[0]} t{k[1]}")
                continue
            verdicts = [f["verdict"] for f in j["scores"]["key_facts"]] if r["v1_action"] == "answer" else None
            scores[(s, *k)] = m5.score_correctness(r["v1_action"], verdicts, len(q.key_facts))

    def rows_where(pick) -> list:
        return [k for k in keys if pick(by_id[k[0]], k[1])]

    turn1 = rows_where(lambda q, t: t == 1)
    answerable = rows_where(lambda q, t: t == 1 and q.expected_action.startswith("answer"))
    turn2 = rows_where(lambda q, t: t == 2)

    md = ["# M7: test run", "",
          "62 inputs: 55 turn-1 rows and 7 clarify turn-2 rows. Read by D61. Numbers only.", ""]

    # ------------------------------------------------------------------ main comparisons
    both = [k for k in answerable if ("D", *k) in scores and ("B", *k) in scores]
    d = [scores[("D", *k)]["present"] for k in both]
    b = [scores[("B", *k)]["present"] for k in both]
    facts = sum(scores[("B", *k)]["total"] for k in both)
    better, worse, p = better_worse(d, b)
    md += ["## Main comparison 1: key facts present, Agent against Better retrieval", "",
           *table(["n rows", "n facts", "Agent", "Better retrieval", "rows better", "rows worse", "rows equal",
                   "exact sign test p"],
                  [[len(both), facts, frac(sum(d), facts), frac(sum(b), facts), better, worse,
                    len(both) - better - worse, p]])]
    d = [right["D"][k] for k in turn1]
    c = [right["C2"][k] for k in turn1]
    better, worse, p = better_worse(d, c)
    md += ["## Main comparison 2: correct actions on turn 1, Agent against Router", "",
           *table(["n", "Agent", "Router", "always answer", "rows better", "rows worse", "exact McNemar p"],
                  [[len(turn1), frac(sum(d), len(d)), frac(sum(c), len(c)),
                    frac(sum(exp[k] == "answer" for k in turn1), len(turn1)), better, worse, p]])]

    # ------------------------------------------------------------------ actions
    def action_row(label: str, sel: list) -> list:
        return [label, len(sel), *[frac(sum(right[s][k] for k in sel), len(sel)) for s, _ in SYSTEMS],
                frac(sum(exp[k] == "answer" for k in sel), len(sel))]

    cats = [("answer_single", rows_where(lambda q, t: t == 1 and q.expected_action == "answer_single")),
            ("answer_multi", rows_where(lambda q, t: t == 1 and q.expected_action == "answer_multi")),
            ("clarify", rows_where(lambda q, t: t == 1 and q.expected_action == "clarify")),
            ("decline", rows_where(lambda q, t: t == 1 and q.expected_action == "decline")),
            ("all turn 1", turn1), ("turn 2", turn2)]
    head = [*NAMES.values(), "always answer"]
    md += ["## Actions per category (correct / n)", "",
           "Router and Agent actions are end to end: an `answer` the writer abstains on counts as `decline` (D8).", "",
           *table(["category", "n", *head], [action_row(c_, sel) for c_, sel in cats])]
    md += ["## Confusion matrices: expected (rows) against actual (columns)", ""]
    for s, name in SYSTEMS:
        for label, sel in (("turn 1", turn1), ("turn 2", turn2)):
            rows = []
            for e in ("answer", "clarify", "decline"):
                got = [runs[s][k]["v1_action"] for k in sel if exp[k] == e]
                if got:
                    rows.append([e, *[got.count(a) for a in ACTIONS], len(got)])
            md += [f"**{name}, {label}**", "", *table(["expected \\ actual", *ACTIONS, "n"], rows)]

    # ------------------------------------------------------------------ key facts
    md += ["## Key facts", "",
           "Headline: every answerable row, a row without an answer counts 0 facts (D46). Answered only: the rows the "
           "system answered. Score is 1-5.", ""]
    groups = [("turn 1, all answerable", answerable),
              ("turn 1, single", rows_where(lambda q, t: t == 1 and q.expected_action == "answer_single")),
              ("turn 1, multi", rows_where(lambda q, t: t == 1 and q.expected_action == "answer_multi")),
              ("turn 2, all", turn2),
              ("turn 2, natural", rows_where(lambda q, t: t == 2 and not q.derived_from)),
              ("turn 2, derived", rows_where(lambda q, t: t == 2 and bool(q.derived_from)))]
    rows = []
    for label, sel in groups:
        for s, name in SYSTEMS:
            got = [scores[(s, *k)] for k in sel if (s, *k) in scores]
            if not got:
                continue
            c_ = m5.summarise_correctness(got)
            cells = []
            for part in ("headline", "answered_only"):
                a = c_[part]
                cells += [frac(a["facts_present"], a["facts_total"]),
                          f"{a['mean_score']:.2f}" if a["n"] else "-", a["n"]]
            rows.append([label, name, *cells])
    md += table(["rows", "system", "headline facts", "headline score", "n",
                 "answered-only facts", "answered-only score", "n"], rows)
    if any(unjudged.values()):
        md += ["Answered rows without a usable judge score (left out above): "
               + "; ".join(f"{NAMES[s]}: {len(v)}" for s, v in unjudged.items() if v), ""]

    # ------------------------------------------------------------------ declines
    md += ["## Declines by difficulty (turn 1, correct / expected declines)", "",
           *table(["difficulty", "n", *head], [action_row(x, rows_where(
               lambda q, t: t == 1 and q.expected_action == "decline" and q.decline_difficulty == x))
               for x in ("easy", "medium", "hard")])]
    md += ["## Why the Agent declined (every row whose final action is decline)", ""]
    declined = [k for k in keys if runs["D"][k]["v1_action"] == "decline"]
    rows = []
    for reason in REASONS:
        sel = [k for k in declined if decline_reason(traces[k]) == reason]
        ok = sum(exp[k] == "decline" for k in sel)
        rows.append([reason, len(sel), ok, len(sel) - ok])
    md += table(["reason", "n", "decline expected", "decline not expected"], rows)
    invalid = sum(runs["D"][k]["v1_action"] == "invalid" for k in keys)
    md += [f"Agent rows: {len(keys)}; `invalid`: {invalid}; with `fallback_form`: "
           f"{sum(traces[k]['fallback_form'] for k in keys)}; forced: {sum(traces[k]['forced'] > 0 for k in keys)}; "
           f"with a retry: {sum(traces[k]['retries'] > 0 for k in keys)}.", ""]

    # ------------------------------------------------------------------ clarify
    md += ["## Clarify, natural and derived (correct action / n)", ""]
    rows = []
    for label, derived in (("natural", False), ("derived", True)):
        for turn in (1, 2):
            rows.append(action_row(f"{label}, turn {turn}", rows_where(
                lambda q, t: t == turn and q.expected_action == "clarify" and bool(q.derived_from) == derived)))
    md += table(["rows", "n", *head], rows)

    # ------------------------------------------------------------------ labelled articles
    md += ["## Labelled articles (found / labelled)", "",
           "A row that was not sent to the writer counts 0 in the writer's context.", ""]
    rows = []
    for label, sel in (("turn 1, answerable", answerable), ("turn 2", turn2)):
        relevant = {k: {article_number(a) for a in by_id[k[0]].relevant_articles} for k in sel}
        total = sum(len(v) for v in relevant.values())
        found = lambda get: frac(sum(len(relevant[k] & set(get(k))) for k in sel), total)
        for s, name in SYSTEMS:
            first = found(lambda k: traces[k]["first_search_articles"]) if s == "D" else "-"
            every = found(lambda k: traces[k]["shown_articles"]) if s == "D" else "-"
            rows.append([label, name, len(sel), first, every, found(lambda k: context_articles(s, runs[s][k]))])
    md += table(["rows", "system", "n rows", "after the first search", "after all searches", "in the writer's context"],
                rows)

    # ------------------------------------------------------------------ cost
    def cost(s: str, k: tuple) -> list[tuple[str, int, int, float]]:
        """(role, calls, tokens, latency) of one question."""
        out = []
        if s in ("A", "B"):
            u = runs[s][k].get("usage")
            if u:
                out.append(("writer", 1, u["total_tokens"], runs[s][k]["latency_s"]))
        elif s == "C2":
            r = router[k]
            out.append(("decider", r["n_calls"], r["total_tokens"], r["latency_s"]))
            if runs[s][k]["router_action"] == "answer" and runs["B"][k].get("usage"):
                out.append(("writer", 1, runs["B"][k]["usage"]["total_tokens"], runs["B"][k]["latency_s"]))
        else:
            for c_ in (c for dec in traces[k]["decisions"] for c in dec["calls"]):
                out.append(("decider", 1, c_["total_tokens"] or 0, c_["latency_s"]))
            if k in answers:
                out.append(("writer", 1, answers[k]["usage"]["total_tokens"], answers[k]["latency_s"]))
        return out

    md += ["## Calls, tokens and latency per question", "",
           "LLM calls only (no judge, no retrieval or pacing time). A call replayed from the cache, or a Router row "
           "reusing Better retrieval's answer, carries the original call's tokens and latency.", ""]
    rows = []
    for s, name in SYSTEMS:
        per = [cost(s, k) for k in keys]
        calls = [sum(x[1] for x in q) for q in per]
        tokens = [sum(x[2] for x in q) for q in per]
        latency = [sum(x[3] for x in q) for q in per]
        by_role = [sum(x[1] for q in per for x in q if x[0] == role) for role in ("decider", "writer")]
        rows.append([name, len(per), f"{statistics.mean(calls):.2f}", *by_role, f"{statistics.mean(tokens):,.0f}",
                     f"{sum(tokens):,}", f"{statistics.median(latency):.2f}", f"{pct(latency, 0.95):.2f}"])
    md += table(["system", "n", "calls per question", "decider calls", "writer calls", "tokens per question",
                 "tokens total", "p50 s", "p95 s"], rows)
    agent_neurons = sum(neurons(c_["prompt_tokens"], c_["completion_tokens"])
                        for t in traces.values() for dec in t["decisions"] for c_ in dec["calls"])
    router_neurons = sum(neurons(r["prompt_tokens"], r["completion_tokens"]) for r in router.values())
    md += [f"Decider neurons, from the recorded tokens: Router {router_neurons:,.0f}, Agent {agent_neurons:,.0f}. "
           f"Agent writer answers served from the cache: {sum(bool(a['cache_hit']) for a in answers.values())}"
           f"/{len(answers)}.", ""]

    # ------------------------------------------------------------------ faithfulness
    md += ["## Faithfulness (secondary, D44)", "",
           "Judge-author agreement on pass/fail: κ = 0.194 (n=25); the judge is more lenient than the author. Not used "
           "to claim that one system beats another.", ""]
    rows = []
    for s, name in SYSTEMS:
        for turn, sel in ((1, answerable), (2, turn2)):
            v = [judge[(s, *k)]["scores"]["faithfulness"]["score"] for k in sel
                 if runs[s][k]["v1_action"] == "answer" and (s, *k) in scores]
            if v:
                rows.append([name, turn, f"{statistics.mean(v):.2f}", frac(sum(x >= 4 for x in v), len(v)), len(v)])
    md += table(["system", "turn", "mean 1-5", "pass (>= 4)", "n"], rows)
    md += ["## Traces", "", "`agent_traces.jsonl`: one line per input with the Agent's full decision record, writer "
           "input and answer, key facts and judge verdicts.", ""]

    with (OUT / "agent_traces.jsonl").open("w", encoding="utf-8") as f:
        for k in keys:
            q, j = by_id[k[0]], judge.get(("D", *k))
            f.write(json.dumps({**traces[k], "outcome": runs["D"][k]["v1_action"], "expected": exp[k],
                                "answer": runs["D"][k]["answer"], "key_facts": q.key_facts,
                                "judge": j["scores"] if j and runs["D"][k]["answer"] else None},
                               ensure_ascii=False) + "\n")
    (OUT / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {OUT / 'RESULTS.md'} and agent_traces.jsonl")


if __name__ == "__main__":
    main()
