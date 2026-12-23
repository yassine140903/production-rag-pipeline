"""Write the "## Pass 4" section of eval_runs/m6/TUNING_AGENT.md (no LLM calls, no services): prompt v1 with pass 1's
tool schema on Cloudflare (D59), next to v1 Groq (pass 1), v1 with the lenient schema, v3 and "always answer".
Everything before the section is left as it is; text from "### Pass 4 notes" on is kept across reruns.

  python scripts/run_agent.py report
"""
from __future__ import annotations

import statistics

from core.dataset_schema import action_class, article_number
from scripts.report_agent import ACTION_CLASS, table
from scripts.report_agent_v2 import cell, context_of, tokens
from scripts.report_agent_v3 import ASK, asked_fact, checks, form_lines, repairs, row_neurons
from scripts.run_agent import (NEAR_MISS, OUT, TUNE_PATH, TUNE_V3_PATH, TUNING, V1_CF_PATH, V1_STRICT_PATH,
                               tuning_rows)
from scripts.run_m5 import read_jsonl

REPORT = "TUNING_AGENT.md"
MARK, NOTES = "\n## Pass 4", "\n### Pass 4 notes"
TO_BEAT = 9  # D59: v1 is frozen if it gets more actions right than v3 did


def write_report() -> None:
    rows = {q.id: q for q in tuning_rows(TUNING)}
    four, one, lenient, three = ({r["id"]: r for r in read_jsonl(p)}
                                 for p in (V1_STRICT_PATH, TUNE_PATH, V1_CF_PATH, TUNE_V3_PATH))
    runs = [("v1 strict CF (pass 4)", four, 3), ("v1 Groq (pass 1)", one, 1), ("v1 lenient CF", lenient, 3),
            ("v3 CF", three, 3)]
    names = [n for n, _, _ in runs]
    ids = [i for i in TUNING if all(i in recs for _, recs, _ in runs)]

    def expected(i):
        return action_class(rows[i].expected_action)

    def right(rec):
        return ACTION_CLASS[rec["action"]] == expected(rec["id"])

    always = sum(expected(i) == "answer" for i in ids)
    labelled = [i for i in ids if rows[i].relevant_articles]
    total = sum(len(four[i]["relevant"]) for i in labelled)

    def found(recs, get):
        return sum(len(set(recs[i]["relevant"]) & set(get(recs[i]))) for i in labelled)

    def answered(recs, version):
        return sum(recs[i]["action"] == "answer" and bool(set(recs[i]["relevant"]) & set(context_of(recs[i], version)))
                   for i in labelled)

    correct = {n: sum(right(recs[i]) for i in ids) for n, recs, _ in runs}
    near = {n: sum(recs[i]["action"] == ASK for i in NEAR_MISS) for n, recs, _ in runs}
    new = correct[names[0]]

    md = ["## Pass 4 (M6g: prompt v1 with pass 1's tool schema, on Cloudflare)", "",
          f"Cloudflare `@cf/openai/gpt-oss-20b`, the same 20 dev rows, decisions only, **run once**. Rows run: "
          f"**{len(four)}/20**. The schema shown to the model is pass 1's (checked: all 20 of pass 1's first requests are "
          "found in the LLM cache with it); Python parsing, repairs, fallbacks and the retry message are the current "
          "ones, and `search` is offered at every step.", "",
          "### D59 result", "",
          f"**{new}/{len(ids)} actions correct** against v3's {correct['v3 CF']}/{len(ids)}; asked on "
          f"**{near[names[0]]}/3 near-miss rows**. " +
          (f"More than {TO_BEAT}, so **v1 is frozen**." if new > TO_BEAT else f"Not more than {TO_BEAT}, so **v3 is frozen**."),
          ""]
    md += table(["", *names, "always answer"], [
        ["actions correct", *[f"{correct[n]}/{len(ids)}" for n in names], f"{always}/{len(ids)}"],
        ["asked on near-miss rows", *[f"{near[n]}/3" for n in names], "0/3"],
        ["answered with a labelled article", *[f"{answered(r, v)}/{len(labelled)}" for _, r, v in runs], "-"]])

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
    md += table(["expected \\ pass 4", "answer", "clarify", "decline", "invalid"],
                [[e, *[sum(ACTION_CLASS[four[i]["action"]] == a and expected(i) == e for i in ids)
                       for a in ("answer", "clarify", "decline", "invalid")]] for e in ("answer", "clarify", "decline")])

    md += ["### Rows where pass 4 differs from another run", ""]
    md += table(["row", "expected", *names],
                [[i, expected(i), *[recs[i]["action"] for _, recs, _ in runs]] for i in ids
                 if any(recs[i]["action"] != four[i]["action"] for _, recs, _ in runs)])

    md += [f"### Relevant articles ({len(labelled)} answer rows, {total} labelled)", ""]
    md += table(["stage", *names], [
        ["after the first search", *[f"{found(r, lambda x: x['first_search_articles'])}/{total}" for _, r, _ in runs]],
        ["after all searches", *[f"{found(r, lambda x: x['shown_articles'])}/{total}" for _, r, _ in runs]],
        ["in the writer's context", *[f"{found(r, lambda x, v=v: context_of(x, v))}/{total}" for _, r, v in runs]]])
    md += ["Pass 1's context is the covered articles only; the others are filled from System B's ranking (D51).", ""]

    cf = [(n, r) for n, r, _ in runs if n != "v1 Groq (pass 1)"]
    md += ["### Checks, retries, repairs", ""]
    columns = [checks([r[i] for i in ids]) for _, r in cf]
    md += table(["count", *[n for n, _ in cf]],
                [[columns[0][k][0], *[c[k][1] for c in columns]] for k in range(len(columns[0]))])
    counts = [repairs([r[i] for i in ids]) for _, r in cf]
    md += table(["repair rule", *[n for n, _ in cf]],
                [[f"`{x}`", *[c[x] for c in counts]] for x in sorted(set().union(*counts))])

    md += ["### Every row where pass 4 asked for clarification", ""]
    asked = [[i, expected(i), cell(asked_fact(four[i]["decisions"][-1]))] for i in ids if four[i]["action"] == ASK]
    md += table(["row", "expected", "missing fact"], asked) if asked else ["None.", ""]

    md += ["### Cost per question", ""]
    md += table(["per question (mean)", *names], [
        ["decider calls", *[f"{statistics.mean(r[i]['api_calls'] for i in ids):.2f}" for _, r, _ in runs]],
        ["tokens", *[f"{statistics.mean(tokens(r[i]) for i in ids):,.0f}" for _, r, _ in runs]],
        ["neurons", *["-" if n == "v1 Groq (pass 1)" else f"{statistics.mean(row_neurons(r[i]) for i in ids):.0f}"
                      for n, r, _ in runs]]])
    md += table(["row", "calls", "tokens", "neurons"],
                [[i, four[i]["api_calls"], f"{tokens(four[i]):,}", f"{row_neurons(four[i]):.0f}"] for i in ids])

    md += ["### Per row (pass 4)", ""]
    for i in ids:
        r, q = four[i], rows[i]
        arts = sorted({article_number(a) for a in q.relevant_articles})
        md += [f"#### v1 strict {i}: {'correct' if right(r) else 'WRONG'} (agent: {r['action']})", "",
               f"Question: {q.question}", "",
               f"Expected: {q.expected_action}, articles {arts or '-'}. Writer context: {context_of(r, 3) or '-'}. "
               f"Calls {r['api_calls']}, tokens {tokens(r):,}, neurons {row_neurons(r):.0f}.", ""]
        for d in r["decisions"]:
            md.append(f"- **Step {d['n']}** (searches left {d['searches_left']}, new passages from Art. "
                      f"{', '.join(map(str, d['new_articles'])) or 'none'}): **{d['action']}**, "
                      f"validator {d['validator']['status']}")
            md += form_lines(d, "v1")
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
    head, _, tail = previous.partition(MARK)
    _, mark, notes = tail.partition(NOTES)
    path.write_text(head.rstrip("\n") + "\n\n" + "\n".join(md).rstrip("\n") + "\n" + mark + notes, encoding="utf-8")
    print(f"wrote {path}: v1 strict {new}/{len(ids)}, near-miss asked {near[names[0]]}/3")
