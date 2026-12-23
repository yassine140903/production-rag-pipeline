"""Write eval_runs/m6/TUNING_AGENT_PASS3.md (no LLM calls, no services). TUNING_AGENT.md (passes 1 and 2) is not
touched. Text from "## Notes" on is kept across reruns.

  python scripts/run_agent.py report
"""
from __future__ import annotations

import collections
import statistics

from core.dataset_schema import action_class, article_number
from scripts.report_agent import ACTION_CLASS, table
from scripts.report_agent_v2 import cell, context_of, tokens
from scripts.run_agent import NEAR_MISS, OUT, TUNE_PATH, TUNE_V2_PATH, TUNE_V3_PATH, TUNING, format_rejected, tuning_rows
from scripts.run_m5 import read_jsonl

REPORT = "TUNING_AGENT_PASS3.md"
NOTES = "\n## Notes"
MIN_CORRECT, MAX_NEAR_ASKED = 15, 1  # D54: D53's rule, unchanged


def verdict(correct: int, near_asked: int, complete: bool) -> str:
    if not complete:
        return "not decided: the pass is not complete"
    return "PASS" if correct >= MIN_CORRECT and near_asked <= MAX_NEAR_ASKED else "FAIL"


def freeze(v1: tuple[int, int], v3: tuple[int, int]) -> str:
    """D54 when v3 fails. Each argument = (actions correct, rows answered with a labelled article in the writer's
    context); more correct actions wins, a tie goes to the second number."""
    scores = f"v1 {v1[0]} correct / {v1[1]} with an article, v3 {v3[0]} / {v3[1]}"
    if v1 == v3:
        return f"Tied on both counts ({scores}): D54 does not settle it."
    if v3 > v1:
        return f"Freeze v3 ({scores})."
    return f"Freeze v1 ({scores}). Its form (with `user_must_say`) is no longer in the code and must be restored."


def checks(recs: list[dict]) -> list[list]:
    decisions = [d for r in recs for d in r["decisions"]]
    replies = [x for d in decisions for x in d["replies"]]
    calls = [c for d in decisions for c in d["calls"]]
    return [["replies rejected for their format", sum(x["format_error"] for x in replies)],
            ["of which rejected by the provider", sum(any("provider rejected" in e for e in x["errors"]) for x in replies)],
            ["rows with a format rejection", sum(map(format_rejected, recs))],
            ["retries", sum(r["retries"] for r in recs)],
            ["forced decisions", sum(r["forced"] for r in recs)],
            ["`fallback_form` rows", sum(r["fallback_form"] for r in recs)],
            ["invalid rows", sum(r["action"] == "invalid" for r in recs)],
            ["replies cut off (finish_reason `length`)", sum(c.get("finish_reason") == "length" for c in calls)]]


def repairs(recs: list[dict]) -> list[list]:
    """Every logged repair. `missing_fact_absent` (the field was not sent) is its own line."""
    found = collections.Counter(x["rule"] for r in recs for d in r["decisions"] for x in d["validator"]["repairs"])
    found.setdefault("missing_fact_absent", 0)
    return [[f"`{rule}`", n] for rule, n in sorted(found.items())]


def form_lines(d: dict) -> list[str]:
    out = []
    for p in d["form"]:
        extra = f" Art. {p['article']}" if "article" in p else ""
        query = f" | search_query: {cell(p['search_query'])}" if "search_query" in p else ""
        out.append(f"  - {p['label']}{extra}: {cell(p['need'])}{query}")
    if not d["form"]:
        out.append("  - (no valid parts)")
    out.append(f"  - missing_fact: {cell(d['missing_fact'] or '-')}")
    return out


def write_report() -> None:
    rows = {q.id: q for q in tuning_rows(TUNING)}
    one, two, three = ({r["id"]: r for r in read_jsonl(p)} for p in (TUNE_PATH, TUNE_V2_PATH, TUNE_V3_PATH))
    ran = [three[i] for i in TUNING if i in three]
    n, done = len(ran), len(ran) == len(TUNING)

    def expected(i):
        return action_class(rows[i].expected_action)

    def right(rec):
        return ACTION_CLASS[rec["action"]] == expected(rec["id"])

    correct = sum(map(right, ran))
    near_asked = sum(three[i]["action"] == "ask_clarification" for i in NEAR_MISS if i in three)

    md = ["# M6d: agent tuning pass 3 (prompt `agent_decider_v3.md`, form v3)", "",
          f"Hosted `openai/gpt-oss-20b`, effort low, the same 20 dev rows in the same order, decisions only. Rows run: "
          f"**{n}/{len(TUNING)}**" + ("." if done else f"; not run: {', '.join(i for i in TUNING if i not in three)}."),
          "Pass 3 changes the prompt, the form and the code together, so no difference can be credited to the prompt "
          "alone.", "",
          "## D54 result", "",
          f"**{correct}/{n} actions correct**; clarification asked on **{near_asked}/3 near-miss rows**. "
          f"**{verdict(correct, near_asked, done)}** (D54: at least {MIN_CORRECT}/20 and at most {MAX_NEAR_ASKED} "
          "near-miss asked).", "",
          "## Actions per category", ""]
    groups = [("answer_single", lambda q: q.expected_action == "answer_single"),
              ("answer_multi", lambda q: q.expected_action == "answer_multi"),
              ("clarify", lambda q: q.expected_action == "clarify"),
              ("decline", lambda q: q.expected_action == "decline"),
              ("of which near-miss", lambda q: q.id in NEAR_MISS), ("**all**", lambda q: True)]
    body = []
    for label, pick in groups:
        ids = [i for i in TUNING if pick(rows[i])]
        body.append([label, f"{sum(right(three[i]) for i in ids if i in three)}/{sum(i in three for i in ids)}",
                     f"{sum(right(two[i]) for i in ids)}/{len(ids)}", f"{sum(right(one[i]) for i in ids)}/{len(ids)}",
                     f"{sum(expected(i) == 'answer' for i in ids)}/{len(ids)}"])
    md += table(["category", "pass 3", "pass 2", "pass 1", "always answer"], body)
    md += table(["expected \\ pass 3", "answer", "clarify", "decline", "invalid"],
                [[e, *[sum(ACTION_CLASS[r["action"]] == a and expected(r["id"]) == e for r in ran)
                       for a in ("answer", "clarify", "decline", "invalid")]] for e in ("answer", "clarify", "decline")])

    md += ["## Rows that changed from pass 2", ""]
    changed = [[r["id"], expected(r["id"]), one[r["id"]]["action"], two[r["id"]]["action"], r["action"],
                "better" if right(r) and not right(two[r["id"]]) else
                "worse" if right(two[r["id"]]) and not right(r) else "both wrong"]
               for r in ran if r["action"] != two[r["id"]]["action"]]
    counts = {k: sum(c[5] == k for c in changed) for k in ("better", "worse", "both wrong")}
    md += [f"Better {counts['better']}, worse {counts['worse']}, changed but wrong both times {counts['both wrong']}.", ""]
    md += table(["row", "expected", "pass 1", "pass 2", "pass 3", "against pass 2"], changed)

    labelled = [r for r in ran if r["relevant"]]
    total = sum(len(r["relevant"]) for r in labelled)
    passes = [(labelled, 3), ([two[r["id"]] for r in labelled], 2), ([one[r["id"]] for r in labelled], 1)]

    def found(recs, get):
        return f"{sum(len(set(r['relevant']) & set(get(r))) for r in recs)}/{total}"

    md += [f"## Relevant articles ({len(labelled)} answer rows, {total} labelled)", ""]
    md += table(["stage", "pass 3", "pass 2", "pass 1"], [
        ["after the first search", *[found(recs, lambda r: r["first_search_articles"]) for recs, _ in passes]],
        ["after all searches", *[found(recs, lambda r: r["shown_articles"]) for recs, _ in passes]],
        ["in the writer's context", *[found(recs, lambda r, v=v: context_of(r, v)) for recs, v in passes]]])
    answered = [sum(r["action"] == "answer" and bool(set(r["relevant"]) & set(context_of(r, v))) for r in recs)
                for recs, v in passes]
    md += [f"**Answered with at least one labelled article in the writer's context: {answered[0]}/{len(labelled)}** "
           f"(pass 2: {answered[1]}/{len(labelled)}; pass 1: {answered[2]}/{len(labelled)}). Passes 2 and 3 fill the "
           "context from System B's ranking (D51); pass 1 used the covered articles only.", "",
           "## Checks, retries and cost", ""]
    md += table(["count", "pass 3"], checks(ran))
    if ran:
        sets = [ran, [two[r["id"]] for r in ran], [one[r["id"]] for r in ran]]
        md += table(["per question", "pass 3", "pass 2 (same rows)", "pass 1 (same rows)"], [
            ["decider calls", *[f"{statistics.mean(r['api_calls'] for r in s):.2f}" for s in sets]],
            ["tokens", *[f"{statistics.mean(map(tokens, s)):,.0f}" for s in sets]],
            ["total calls", *[sum(r["api_calls"] for r in s) for s in sets]],
            ["total tokens", *[f"{sum(map(tokens, s)):,}" for s in sets]]])
    md += ["## Repairs", ""]
    md += table(["rule", "times"], repairs(ran))

    md += ["## Per row (pass 3)", ""]
    for r in ran:
        q = rows[r["id"]]
        arts = sorted({article_number(a) for a in q.relevant_articles})
        md += [f"### {r['id']}: {'correct' if right(r) else 'WRONG'} (agent: {r['action']})", "",
               f"Question: {q.question}", "",
               f"Expected: {q.expected_action}, articles {arts or '-'}. Writer context: {context_of(r, 3) or '-'}. "
               f"Calls {r['api_calls']}, tokens {tokens(r):,}.", ""]
        for d in r["decisions"]:
            md.append(f"- **Step {d['n']}** (searches left {d['searches_left']}, new passages from Art. "
                      f"{', '.join(map(str, d['new_articles'])) or 'none'}): **{d['action']}**, "
                      f"validator {d['validator']['status']}")
            md += form_lines(d)
            if d["action"] == "search":
                md.append(f"  - query raw: `{cell(d['raw_query'])}` / cleaned: `{cell(d['query'])}`")
            elif d["action"] != "answer" and d["text"]:
                md.append(f"  - text: {cell(d['text'])}")
            if d["validator"]["repairs"]:
                md.append(f"  - repairs: {', '.join(x['rule'] for x in d['validator']['repairs'])}")
            if d["validator"]["errors"]:
                md.append(f"  - errors: {cell('; '.join(d['validator']['errors']))}")
        md.append("")

    if verdict(correct, near_asked, done) == "FAIL":
        v1 = (sum(right(one[i]) for i in TUNING), answered[2])
        at = md.index("## Actions per category")
        md[at:at] = [f"**Which prompt to freeze (D54):** {freeze(v1, (correct, answered[0]))}", ""]

    path = OUT / REPORT
    previous = path.read_text(encoding="utf-8") if path.exists() else ""
    _, mark, notes = previous.partition(NOTES)
    path.write_text("\n".join(md).rstrip("\n") + "\n" + mark + notes, encoding="utf-8")
    print(f"wrote {path}: {correct}/{n} correct, near-miss asked {near_asked}/3, D54: {verdict(correct, near_asked, done)}")
