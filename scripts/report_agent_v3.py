"""Write the "## Pass 3" section of eval_runs/m6/TUNING_AGENT.md (no LLM calls, no services): prompt v3 and prompt v1
on Cloudflare (D58), next to pass 2 and to v1 on Groq (pass 1). Everything before the section is left as it is; text
from "### Pass 3 notes" on is kept across reruns.

  python scripts/run_agent.py report
"""
from __future__ import annotations

import collections
import statistics

from core.dataset_schema import action_class, article_number
from core.llm import neurons
from scripts.report_agent import ACTION_CLASS, table
from scripts.report_agent_v2 import cell, context_of, tokens
from scripts.run_agent import (NEAR_MISS, OUT, TUNE_PATH, TUNE_V2_PATH, TUNE_V3_PATH, TUNING, V1_CF_PATH,
                               format_rejected, tuning_rows)
from scripts.run_m5 import read_jsonl

REPORT = "TUNING_AGENT.md"
MARK, NOTES = "\n## Pass 3", "\n### Pass 3 notes"
MIN_CORRECT, MAX_NEAR_ASKED = 15, 1  # D54: D53's rule, unchanged
ASK = "ask_clarification"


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
    return f"Freeze v1 ({scores}). The loop runs it with `version=\"v1\"`; the default is still v3."


def row_neurons(rec: dict) -> float:
    return sum(neurons(c["prompt_tokens"], c["completion_tokens"]) for d in rec["decisions"] for c in d["calls"])


def checks(recs: list[dict]) -> list[list]:
    decisions = [d for r in recs for d in r["decisions"]]
    replies = [x for d in decisions for x in d["replies"]]
    calls = [c for d in decisions for c in d["calls"]]
    return [["replies", len(replies)],
            ["replies rejected for their format", sum(x["format_error"] for x in replies)],
            ["of which: no tool call", sum(any("got 0" in e for e in x["errors"]) for x in replies)],
            ["of which: rejected by the provider", sum(any("provider rejected" in e for e in x["errors"]) for x in replies)],
            ["rows with a format rejection", sum(map(format_rejected, recs))],
            ["retries", sum(r["retries"] for r in recs)],
            ["forced decisions", sum(r["forced"] for r in recs)],
            ["`fallback_form` rows", sum(r["fallback_form"] for r in recs)],
            ["invalid rows", sum(r["action"] == "invalid" for r in recs)],
            ["replies cut off (finish_reason `length`)", sum(c.get("finish_reason") == "length" for c in calls)]]


def repairs(recs: list[dict]) -> collections.Counter:
    """Every logged repair. `missing_fact_absent` (the field was not sent) is its own line."""
    return collections.Counter(x["rule"] for r in recs for d in r["decisions"] for x in d["validator"]["repairs"])


def form_lines(d: dict, form: str) -> list[str]:
    out = []
    for p in d["form"]:
        extra = f" Art. {p['article']}" if "article" in p else ""
        query = f" | search_query: {cell(p['search_query'])}" if "search_query" in p else ""
        out.append(f"  - {p['label']}{extra}: {cell(p['need'])}{query}")
    if not d["form"]:
        out.append("  - (no valid parts)")
    if form == "v3":
        out.append(f"  - missing_fact: {cell(d['missing_fact'] or '-')}")
    return out


def asked_fact(d: dict) -> str:
    """What the deciding step asked about: v3's missing_fact, v1's user_must_say part."""
    needs = [p["need"] for p in d["form"] if p["label"] == "user_must_say"]
    return "; ".join(needs) if needs else (d.get("missing_fact") or "-")


def write_report() -> None:
    rows = {q.id: q for q in tuning_rows(TUNING)}
    three, v1cf, two, one = ({r["id"]: r for r in read_jsonl(p)}
                             for p in (TUNE_V3_PATH, V1_CF_PATH, TUNE_V2_PATH, TUNE_PATH))
    runs = [("v3 CF", three, 3), ("v1 CF", v1cf, 3), ("v1 Groq (pass 1)", one, 1), ("v2 Groq (pass 2)", two, 2)]
    names = [n for n, _, _ in runs]
    ids = [i for i in TUNING if all(i in recs for _, recs, _ in runs)]
    done = len(ids) == len(TUNING)

    def expected(i):
        return action_class(rows[i].expected_action)

    def right(rec):
        return ACTION_CLASS[rec["action"]] == expected(rec["id"])

    def near(recs):
        return sum(recs[i]["action"] == ASK for i in NEAR_MISS if i in recs)

    labelled = [i for i in ids if rows[i].relevant_articles]
    total = sum(len(three[i]["relevant"]) for i in labelled)

    def found(recs, get):
        return sum(len(set(recs[i]["relevant"]) & set(get(recs[i]))) for i in labelled)

    def answered(recs, version):
        return sum(recs[i]["action"] == "answer" and bool(set(recs[i]["relevant"]) & set(context_of(recs[i], version)))
                   for i in labelled)

    correct = {n: sum(right(recs[i]) for i in ids) for n, recs, _ in runs}
    md = ["## Pass 3 (M6f: prompt v3, and prompt v1 rerun, on Cloudflare)", "",
          f"Cloudflare `@cf/openai/gpt-oss-20b`, effort low, `max_tokens` 4096, the same 20 dev rows in the same order, "
          f"decisions only. Rows run: v3 **{len(three)}/20**, v1 **{len(v1cf)}/20**. Both use the current code (D51, "
          "lenient schema, repairs including the D58 article repair, fallbacks, retry message). Passes 1 and 2 ran on "
          "Groq with older code, so a difference against them is not the prompt's alone.", "",
          "### D53 / D54 result", ""]
    md += table(["", "v3 CF", "v1 CF"], [
        ["actions correct (needs 15/20)", f"{correct['v3 CF']}/{len(ids)}", f"{correct['v1 CF']}/{len(ids)}"],
        ["asked on near-miss rows (at most 1)", f"{near(three)}/3", f"{near(v1cf)}/3"],
        ["answered with a labelled article", f"{answered(three, 3)}/{len(labelled)}", f"{answered(v1cf, 3)}/{len(labelled)}"]])
    result = verdict(correct["v3 CF"], near(three), done)
    md += [f"**v3: {result}.**", ""]
    if result == "FAIL":
        md += [f"**Which prompt to freeze (D54):** {freeze((correct['v1 CF'], answered(v1cf, 3)), (correct['v3 CF'], answered(three, 3)))}", ""]

    md += ["### Actions per category", ""]
    groups = [("answer_single", lambda q: q.expected_action == "answer_single"),
              ("answer_multi", lambda q: q.expected_action == "answer_multi"),
              ("clarify", lambda q: q.expected_action == "clarify"),
              ("decline", lambda q: q.expected_action == "decline"),
              ("of which near-miss", lambda q: q.id in NEAR_MISS), ("**all**", lambda q: True)]
    body = []
    for label, pick in groups:
        g = [i for i in ids if pick(rows[i])]
        body.append([label, *[f"{sum(right(recs[i]) for i in g)}/{len(g)}" for _, recs, _ in runs],
                     f"{sum(expected(i) == 'answer' for i in g)}/{len(g)}"])
    md += table(["category", *names, "always answer"], body)
    for name, recs, _ in runs[:2]:
        md += table([f"expected \\ {name}", "answer", "clarify", "decline", "invalid"],
                    [[e, *[sum(ACTION_CLASS[recs[i]["action"]] == a and expected(i) == e for i in ids)
                           for a in ("answer", "clarify", "decline", "invalid")]] for e in ("answer", "clarify", "decline")])

    md += ["### Rows where v3 and v1 differ (both on Cloudflare)", ""]
    changed = [[i, expected(i), v1cf[i]["action"], three[i]["action"], one[i]["action"], two[i]["action"],
                "v3 better" if right(three[i]) and not right(v1cf[i]) else
                "v1 better" if right(v1cf[i]) and not right(three[i]) else "both wrong"]
               for i in ids if three[i]["action"] != v1cf[i]["action"]]
    counts = {k: sum(c[6] == k for c in changed) for k in ("v3 better", "v1 better", "both wrong")}
    md += [f"v3 better {counts['v3 better']}, v1 better {counts['v1 better']}, different but both wrong "
           f"{counts['both wrong']}.", ""]
    md += table(["row", "expected", "v1 CF", "v3 CF", "v1 Groq", "v2 Groq", ""], changed)

    md += [f"### Relevant articles ({len(labelled)} answer rows, {total} labelled)", ""]
    md += table(["stage", *names], [
        ["after the first search", *[f"{found(r, lambda x: x['first_search_articles'])}/{total}" for _, r, _ in runs]],
        ["after all searches", *[f"{found(r, lambda x: x['shown_articles'])}/{total}" for _, r, _ in runs]],
        ["in the writer's context", *[f"{found(r, lambda x, v=v: context_of(x, v))}/{total}" for _, r, v in runs]],
        ["answered with a labelled article", *[f"{answered(r, v)}/{len(labelled)}" for _, r, v in runs]]])
    md += ["Pass 1's context is the covered articles only; the others are filled from System B's ranking (D51).", ""]

    md += ["### Checks, retries, repairs", ""]
    md += table(["count", "v3 CF", "v1 CF"],
                [[label, a, b] for (label, a), (_, b) in zip(checks([three[i] for i in ids]), checks([v1cf[i] for i in ids]))])
    r3, r1 = repairs([three[i] for i in ids]), repairs([v1cf[i] for i in ids])
    rules = sorted(set(r3) | set(r1) | {"missing_fact_absent"})
    md += table(["repair rule", "v3 CF", "v1 CF"], [[f"`{x}`", r3[x], r1[x] if x != "missing_fact_absent" else "n/a"]
                                                    for x in rules])

    md += ["### Every row where the agent asked for clarification", ""]
    asked = []
    for name, recs, _ in runs[:2]:
        for i in ids:
            if recs[i]["action"] == ASK:
                last = recs[i]["decisions"][-1]
                asked.append([name, i, expected(i), "yes" if i in NEAR_MISS else "", cell(asked_fact(last))])
    md += table(["run", "row", "expected", "near-miss", "missing fact"], asked)

    md += ["### Cost per question", "",
           "Neurons are computed from the reported tokens (18,182 per million input, 27,273 per million output).", ""]
    body = [[i, *[f"{recs[i]['api_calls']}" for _, recs, _ in runs[:2]],
             *[f"{tokens(recs[i]):,}" for _, recs, _ in runs[:2]],
             *[f"{row_neurons(recs[i]):.0f}" for _, recs, _ in runs[:2]]] for i in ids]
    md += table(["row", "calls v3", "calls v1", "tokens v3", "tokens v1", "neurons v3", "neurons v1"], body)
    md += table(["per question (mean)", *names], [
        ["decider calls", *[f"{statistics.mean(recs[i]['api_calls'] for i in ids):.2f}" for _, recs, _ in runs]],
        ["tokens", *[f"{statistics.mean(tokens(recs[i]) for i in ids):,.0f}" for _, recs, _ in runs]],
        ["neurons", *[f"{statistics.mean(row_neurons(recs[i]) for i in ids):.0f}" for _, recs, _ in runs[:2]], "-", "-"]])
    md += [f"Total neurons: v3 {sum(row_neurons(three[i]) for i in ids):,.0f}, v1 {sum(row_neurons(v1cf[i]) for i in ids):,.0f}.", ""]

    for name, recs, form in (("v3", three, "v3"), ("v1", v1cf, "v1")):
        md += [f"### Per row (prompt {name}, Cloudflare)", ""]
        for i in ids:
            r, q = recs[i], rows[i]
            arts = sorted({article_number(a) for a in q.relevant_articles})
            md += [f"#### {name} {i}: {'correct' if right(r) else 'WRONG'} (agent: {r['action']})", "",
                   f"Question: {q.question}", "",
                   f"Expected: {q.expected_action}, articles {arts or '-'}. Writer context: {context_of(r, 3) or '-'}. "
                   f"Calls {r['api_calls']}, tokens {tokens(r):,}, neurons {row_neurons(r):.0f}.", ""]
            for d in r["decisions"]:
                md.append(f"- **Step {d['n']}** (searches left {d['searches_left']}, new passages from Art. "
                          f"{', '.join(map(str, d['new_articles'])) or 'none'}): **{d['action']}**, "
                          f"validator {d['validator']['status']}")
                md += form_lines(d, form)
                if d["action"] == "search":
                    md.append(f"  - query raw: `{cell(d['raw_query'])}` / cleaned: `{cell(d['query'])}`")
                elif d["action"] != "answer" and d["text"]:
                    md.append(f"  - text: {cell(d['text'])}")
                if d["validator"]["repairs"]:
                    md.append(f"  - repairs: {', '.join(x['rule'] for x in d['validator']['repairs'])}")
                if d["validator"]["errors"]:
                    md.append(f"  - errors: {cell('; '.join(d['validator']['errors']))}")
            md.append("")

    path = OUT / REPORT
    previous = path.read_text(encoding="utf-8")
    previous, later_mark, later = previous.partition("\n## Pass 4")  # a later pass's section is kept
    head, _, tail = previous.partition(MARK)
    _, mark, notes = tail.partition(NOTES)
    text = head.rstrip("\n") + "\n\n" + "\n".join(md).rstrip("\n") + "\n" + mark + notes
    path.write_text(text.rstrip("\n") + "\n" + later_mark + later if later_mark else text, encoding="utf-8")
    print(f"wrote {path}: v3 {correct['v3 CF']}/{len(ids)}, v1 {correct['v1 CF']}/{len(ids)}, "
          f"near-miss asked v3 {near(three)}/3, D54: {result}")
