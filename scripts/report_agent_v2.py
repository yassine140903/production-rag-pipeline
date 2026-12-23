"""Write the "## Pass 2" section of eval_runs/m6/TUNING_AGENT.md (no LLM calls, no services). Everything before it (pass 1
and its replay) is left as it is; text from "### Pass 2 notes" on is kept across reruns.

  python scripts/run_agent.py report
"""
from __future__ import annotations

import statistics

from core.dataset_schema import action_class, article_number
from scripts.report_agent import ACTION_CLASS, table, writer_articles
from scripts.run_agent import NEAR_MISS, OUT, TUNE_PATH, TUNE_V2_PATH, TUNING, tuning_rows
from scripts.run_m5 import read_jsonl

MARK, NOTES = "\n## Pass 2", "\n### Pass 2 notes"
MIN_CORRECT, MAX_NEAR_ASKED = 15, 1  # D53
ALWAYS_ANSWER = "13/20"


def context_of(rec: dict, version: int) -> list[int]:
    """Articles of the writer's context. Pass 1: the covered parts only; pass 2: D51 (recorded by the loop)."""
    if version == 1:
        return writer_articles(rec)
    return rec["writer_articles"] if rec["action"] == "answer" else []


def cell(value) -> str:
    return str(value).replace("|", "/").replace("\n", " ")


def tokens(rec: dict) -> int:
    return sum(c["total_tokens"] or 0 for d in rec["decisions"] for c in d["calls"])


def checks(recs: list[dict]) -> list[list]:
    replies = [x for r in recs for d in r["decisions"] for x in d["replies"]]
    notes = [n["rule"] for r in recs for d in r["decisions"] for n in d["notes"]]
    rejected = lambda *words: sum(any(w in e for w in words for e in x["errors"]) for x in replies)
    cut = sum(c.get("finish_reason") == "length" for r in recs for d in r["decisions"] for c in d["calls"])
    return [["replies rejected for a failed quote (then retried)", rejected("quote", "was not shown")],
            ["`quote_failed` (part turned into not_found after the retry)", notes.count("quote_failed")],
            ["replies rejected for a failed clue (then retried)", rejected("clue` was not found")],
            ["`clue_failed` (clue read as none after the retry)", notes.count("clue_failed")],
            ["`quote_long` (over 25 words, accepted)", notes.count("quote_long")],
            ["retries", sum(r["retries"] for r in recs)], ["forced decisions", sum(r["forced"] for r in recs)],
            ["invalid rows", sum(r["action"] == "invalid" for r in recs)],
            ["replies cut off (finish_reason `length`)", cut]]


def form_lines(d: dict) -> list[str]:
    out = []
    for p in d["form"]:
        if p["label"] == "covered":
            out.append(f"  - covered Art. {p['article']}: {cell(p['need'])} | quote: \"{cell(p['quote'])}\"")
        else:
            out.append(f"  - not_found: {cell(p['need'])} | search_query: {cell(p.get('search_query') or '-')}")
    if not d["form"]:
        out.append("  - (no valid parts)")
    law, fact = d["other_law"], d["missing_fact"]
    out.append(f"  - other_law: {law['effect']}" + (f" ({cell(law['name'])})" if law["name"] else "") if law
               else "  - other_law: -")
    if not fact:
        out.append("  - missing_fact: -")
    elif fact["fact"] == "none":
        out.append("  - missing_fact: none")
    else:
        out.append(f"  - missing_fact: {cell(fact['fact'])} | a: {cell(fact['answer_a'])} | b: {cell(fact['answer_b'])} "
                   f"| differ: {str(fact['answers_differ']).lower()} | clue: {cell(fact['clue'])}")
    return out


def write_report() -> None:
    rows = {q.id: q for q in tuning_rows(TUNING)}
    one = {r["id"]: r for r in read_jsonl(TUNE_PATH)}
    two = {r["id"]: r for r in read_jsonl(TUNE_V2_PATH)}
    ran = [two[i] for i in TUNING if i in two]
    n = len(ran)

    def expected(i):
        return action_class(rows[i].expected_action)

    def right(rec):
        return ACTION_CLASS[rec["action"]] == expected(rec["id"])

    correct = sum(map(right, ran))
    near_asked = sum(two[i]["action"] == "ask_clarification" for i in NEAR_MISS if i in two)
    done = n == len(TUNING)
    verdict = ("PASS" if correct >= MIN_CORRECT and near_asked <= MAX_NEAR_ASKED else "FAIL") if done else "not decided"

    md = ["## Pass 2 (M6c: prompt `agent_decider_v2.md`, form v2)", "",
          f"Hosted `openai/gpt-oss-20b`, effort low, the same 20 rows in the same order, decisions only. Rows run: "
          f"**{n}/{len(TUNING)}**" + ("." if done else f"; not run: {', '.join(i for i in TUNING if i not in two)}."),
          "Pass 2 changes the prompt, the form and the code together (D51, D52, M6b), so no difference can be credited to "
          "the prompt alone.", "",
          "### D53 result", "",
          f"**{correct}/{n} actions correct** (needs at least {MIN_CORRECT}/20); clarification asked on "
          f"**{near_asked}/3 near-miss rows** (at most {MAX_NEAR_ASKED}). **{verdict}.**", "",
          "### Actions per category", ""]
    groups = [("answer_single", lambda q: q.expected_action == "answer_single"),
              ("answer_multi", lambda q: q.expected_action == "answer_multi"),
              ("clarify", lambda q: q.expected_action == "clarify"),
              ("decline", lambda q: q.expected_action == "decline"),
              ("of which near-miss", lambda q: q.id in NEAR_MISS), ("**all**", lambda q: True)]
    body = []
    for label, pick in groups:
        ids = [i for i in TUNING if pick(rows[i])]
        always = sum(expected(i) == "answer" for i in ids)
        body.append([label, f"{sum(right(two[i]) for i in ids if i in two)}/{sum(i in two for i in ids)}",
                     f"{sum(right(one[i]) for i in ids)}/{len(ids)}", f"{always}/{len(ids)}"])
    md += table(["category", "pass 2", "pass 1", "always answer"], body)
    md += table(["expected \\ pass 2", "answer", "clarify", "decline", "invalid"],
                [[e, *[sum(ACTION_CLASS[r["action"]] == a and expected(r["id"]) == e for r in ran)
                       for a in ("answer", "clarify", "decline", "invalid")]] for e in ("answer", "clarify", "decline")])

    md += ["### Rows that changed from pass 1", ""]
    changed = [[r["id"], expected(r["id"]), one[r["id"]]["action"], r["action"],
                "better" if right(r) and not right(one[r["id"]]) else
                "worse" if right(one[r["id"]]) and not right(r) else "both wrong"]
               for r in ran if r["action"] != one[r["id"]]["action"]]
    counts = {k: sum(c[4] == k for c in changed) for k in ("better", "worse", "both wrong")}
    md += [f"Better {counts['better']}, worse {counts['worse']}, changed but wrong both times {counts['both wrong']}.", ""]
    md += table(["row", "expected", "pass 1", "pass 2", ""], changed)

    labelled = [r for r in ran if r["relevant"]]
    total = sum(len(r["relevant"]) for r in labelled)
    before = [one[r["id"]] for r in labelled]

    def found(recs, get):
        return f"{sum(len(set(r['relevant']) & set(get(r))) for r in recs)}/{total}"

    md += [f"### Relevant articles ({len(labelled)} answer rows, {total} labelled)", ""]
    md += table(["stage", "pass 2", "pass 1"],
                [[label, found(labelled, get2), found(before, get1)] for label, get2, get1 in (
                    ("after the first search", lambda r: r["first_search_articles"], lambda r: r["first_search_articles"]),
                    ("after all searches", lambda r: r["shown_articles"], lambda r: r["shown_articles"]),
                    ("in the writer's context", lambda r: context_of(r, 2), lambda r: context_of(r, 1)))])

    def with_article(recs, version):
        return sum(r["action"] == "answer" and bool(set(r["relevant"]) & set(context_of(r, version))) for r in recs)

    md += [f"**Answered with at least one labelled article in the writer's context: {with_article(labelled, 2)}/"
           f"{len(labelled)}** (pass 1: {with_article(before, 1)}/{len(before)}). Pass 2's context is filled from System "
           "B's ranking (D51), pass 1's was the covered articles only.", "",
           "### Checks, retries and cost", ""]
    md += table(["count", "pass 2"], checks(ran))
    old = [one[r["id"]] for r in ran]
    if ran:
        md += table(["per question", "pass 2", "pass 1 (same rows)"],
                    [["decider calls", f"{statistics.mean(r['api_calls'] for r in ran):.2f}",
                      f"{statistics.mean(r['api_calls'] for r in old):.2f}"],
                     ["tokens", f"{statistics.mean(map(tokens, ran)):,.0f}", f"{statistics.mean(map(tokens, old)):,.0f}"],
                     ["total calls", sum(r["api_calls"] for r in ran), sum(r["api_calls"] for r in old)],
                     ["total tokens", f"{sum(map(tokens, ran)):,}", f"{sum(map(tokens, old)):,}"]])

    md += ["### Per row (pass 2)", ""]
    for r in ran:
        q = rows[r["id"]]
        arts = sorted({article_number(a) for a in q.relevant_articles})
        md += [f"#### {r['id']}: {'correct' if right(r) else 'WRONG'} (agent: {r['action']})", "",
               f"Question: {q.question}", "",
               f"Expected: {q.expected_action}, articles {arts or '-'}. Writer context: {context_of(r, 2) or '-'}. "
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
            if d["validator"]["errors"]:
                md.append(f"  - errors: {cell('; '.join(d['validator']['errors']))}")
        md.append("")

    path = OUT / "TUNING_AGENT.md"
    previous = path.read_text(encoding="utf-8")
    previous, later_mark, later = previous.partition("\n## Pass 3")  # a later pass's section is kept
    head, _, tail = previous.partition(MARK)
    _, mark, notes = tail.partition(NOTES)
    text = head.rstrip("\n") + "\n\n" + "\n".join(md).rstrip("\n") + "\n" + mark + notes
    if later_mark:
        text = text.rstrip("\n") + "\n" + later_mark + later
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}: {correct}/{n} correct, near-miss asked {near_asked}/3, D53 {verdict}")
