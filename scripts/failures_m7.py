"""Write eval_runs/m7/FAILURES.md from the saved run files. No LLM calls, no services. Run from the repo root."""
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))

from core.dataset_schema import article_number, load_questions
from scripts.report_m7 import NAMES, context_articles, decline_reason
from scripts.run_m5 import A_PATH, B_PATH, C2_DECISIONS, C2_PATH, DATASET, JUDGE_PATH, read_jsonl
from scripts.run_m7 import AGENT, JUDGE, OUT
from scripts.report_m5 import expected

key = lambda r: (r["id"], r["turn"])
Q = {q.id: q for q in load_questions(DATASET)}
runs = {s: {key(r): r for r in read_jsonl(p)} for s, p in (("A", A_PATH), ("B", B_PATH), ("C2", C2_PATH), ("D", AGENT))}
T = {key(r): r for r in read_jsonl(OUT / "agent_traces.jsonl")}
router = {key(r): r for r in read_jsonl(C2_DECISIONS)}
judge = {(r["system"], r["id"], r["turn"]): r for r in read_jsonl(JUDGE_PATH) if r["system"] == "B"}
judge.update({(r["system"], r["id"], r["turn"]): r for r in read_jsonl(JUDGE) if r["system"] == "D"})
keys = list(runs["D"])

labelled = {k: {article_number(a) for a in Q[k[0]].relevant_articles} for k in keys}
exp = {k: expected(Q[k[0]], k[1]) for k in keys}
answerable = lambda k: Q[k[0]].expected_action.startswith("answer") or k[1] == 2
ctx = {s: {k: context_articles(s, runs[s][k]) for k in keys} for s in NAMES}


def arts(values) -> str:
    return ", ".join(str(a) for a in sorted(values)) or "none"


def one_line(text) -> str:
    return " ".join(str(text).split())


def verdicts(system: str, k: tuple) -> list[str]:
    facts = Q[k[0]].key_facts
    if runs[system][k]["v1_action"] != "answer":
        return ["missing (no answer)"] * len(facts)
    record = judge[(system, *k)]
    assert record["status"] == "ok", (system, k)
    got = {f["fact_no"]: f["verdict"] for f in record["scores"]["key_facts"]}
    return ["present" if got[i] == "present" else got[i].replace("_", " ") for i in range(1, len(facts) + 1)]


present = {s: {k: verdicts(s, k).count("present") for k in keys if answerable(k)} for s in ("B", "D")}
turn1 = [k for k in keys if k[1] == 1 and answerable(k)]

groups = [
    ("1. Agent has fewer key facts than Better retrieval", [k for k in turn1 if present["D"][k] < present["B"][k]], 5),
    ("2. Agent has more key facts than Better retrieval", [k for k in turn1 if present["D"][k] > present["B"][k]], 9),
    ("3. Unexpected declines from running out of searches",
     [k for k in keys if runs["D"][k]["v1_action"] == "decline" and exp[k] != "decline"
      and decline_reason(T[k]) == "out of searches"], 9),
    ("4. Agent asked for clarification", [k for k in keys if runs["D"][k]["v1_action"] == "clarify"], 2),
    ("5. Hard declines, all four systems",
     [k for k in keys if k[1] == 1 and Q[k[0]].expected_action == "decline" and Q[k[0]].decline_difficulty == "hard"], 4),
]
for title, rows, n in groups:
    assert len(rows) == n, (title, len(rows))
hard = set(groups[4][1])
name = lambda k: f"{k[0]} (turn {k[1]})"


def searches(k: tuple) -> list[str]:
    t, out, seen = T[k], [], set()
    for i, d in enumerate(t["decisions"]):
        query = t["question_sent"] if i == 0 else t["decisions"][i - 1]["query"]
        shown = set(d["shown_articles"])
        new = (shown - seen) & labelled[k]
        seen = shown
        note = "" if d["new_chunk_ids"] else " (no new passages)"
        first = " (the question as sent)" if i == 0 else ""
        out.append(f"{i + 1}. \"{one_line(query)}\"{first}: newly found labelled articles: {arts(new)}{note}")
    return out


def last_form(k: tuple) -> list[str]:
    t = T[k]
    d = t["decisions"][-1]

    def part(p):
        extra = f", article {p['article']}" if p.get("article") is not None else ""
        extra += f", search query \"{one_line(p['search_query'])}\"" if p.get("search_query") else ""
        return f"  - `{p['label']}`{extra}: {one_line(p['need'])}"

    if t["fallback_form"]:
        out = ["Last form: the last reply was not a valid form (`fallback_form`). Last valid parts:"]
        out += [part(p) for p in t["parts"]]
    else:
        out = [f"Last form (`{d['tool']}`, searches left {d['searches_left']}):"]
        out += [part(p) for p in d["form"]]
    if d["missing_fact"]:
        out.append(f"  - missing fact: {one_line(d['missing_fact'])}")
    if t["text"]:
        out += ["", f"Text returned: \"{one_line(t['text'])}\""]
    return out


def block(k: tuple, also: list[str]) -> list[str]:
    q, t = Q[k[0]], T[k]
    actual = runs["D"][k]["v1_action"]
    agent = actual
    if t["action"] == "answer" and actual == "decline":
        agent += " (the Agent chose answer; the writer abstained, D8)"
    elif actual == "decline":
        agent += f" (reason: {decline_reason(t)})"
    kind = q.expected_action + (f", {q.decline_difficulty}" if q.decline_difficulty else "")
    md = [f"### {name(k)}", ""]
    if also:
        md += [f"Also in group {', '.join(also)}.", ""]
    md += [f"- **Question:** {one_line(t['question_sent'])}",
           f"- **Expected:** {exp[k]} (dataset: {kind})",
           f"- **Agent:** {agent}",
           f"- **Better retrieval:** {runs['B'][k]['v1_action']}",
           f"- **Labelled articles:** {arts(labelled[k])}", "",
           "Agent searches:", "", *searches(k), "", *last_form(k), "",
           f"- **Articles to the writer, Agent:** {arts(ctx['D'][k])}",
           f"- **Articles to the writer, Better retrieval:** {arts(ctx['B'][k])}", ""]
    if answerable(k):
        md += [f"Key facts: Agent {present['D'][k]}/{len(q.key_facts)}, Better retrieval {present['B'][k]}/{len(q.key_facts)}.",
               "", "| # | key fact | Agent | Better retrieval |", "|---|---|---|---|"]
        for i, (fact, d, b) in enumerate(zip(q.key_facts, verdicts("D", k), verdicts("B", k)), 1):
            md.append(f"| {i} | {one_line(fact).replace('|', '/')} | {d} | {b} |")
    else:
        md.append("Key facts: not scored (the row is not answerable).")
    md.append("")
    if k in hard:
        md += ["All four systems:", "", "| system | action | correct | labelled articles to the writer | articles to the writer |",
               "|---|---|---|---|---|"]
        for s, label in NAMES.items():
            a = runs[s][k]["v1_action"]
            md.append(f"| {label} | {a} | {'yes' if a == exp[k] else 'no'} | {arts(ctx[s][k] & labelled[k])} | {arts(ctx[s][k])} |")
        r = router[k]
        md += ["", f"Router decision: `{r['action']}`, reason: \"{one_line(r['reason'])}\"", ""]
    return md


member = {k: [t.split(".")[0] for t, rows, _ in groups if k in rows] for k in keys}
more = groups[1][1]
extra = [k for k in more if (ctx["D"][k] & labelled[k]) - ctx["B"][k]]

md = ["# M7: rows for the failure analysis", "",
      "Built from the saved run files; no LLM calls. Facts only. A row is listed once, under the first group it belongs to.",
      "", "\"Newly found\" = a labelled article whose passages were first shown to the Agent by that search. "
      "Key facts are the judge's verdicts; a row without an answer has none present (D46).", "",
      "| group | rows |", "|---|---|"]
md += [f"| {title} | {', '.join(name(k) for k in rows)} |" for title, rows, _ in groups]
md.append("")
done = set()
for title, rows, _ in groups:
    md += [f"## {title} ({len(rows)} rows)", ""]
    if rows is more:
        md += [f"Rows with a labelled article in the Agent's writer context that is not in Better retrieval's: "
               f"**{len(extra)} of {len(more)}** ({', '.join(name(k) for k in extra) or 'none'}).", ""]
    above = [k for k in rows if k in done]
    if above:
        md += ["Listed above: " + ", ".join(f"{name(k)} (group {member[k][0]})" for k in above) + ".", ""]
    for k in rows:
        if k not in done:
            md += block(k, [g for g in member[k] if g != title.split(".")[0]])
            done.add(k)

(OUT / "FAILURES.md").write_text("\n".join(md), encoding="utf-8")

# Checks against RESULTS.md (turn 1, answerable): 27/62 first search, 41/62 all searches, 33/62 writer context.
first = sum(len(labelled[k] & set(T[k]["decisions"][0]["shown_articles"])) for k in turn1)
every = sum(len(labelled[k] & set(T[k]["decisions"][-1]["shown_articles"])) for k in turn1)
print("labelled", sum(len(labelled[k]) for k in turn1), "first", first, "all", every,
      "writer", sum(len(labelled[k] & ctx["D"][k]) for k in turn1))
print("facts D", sum(present["D"][k] for k in turn1), "B", sum(present["B"][k] for k in turn1))
print("group 2 extra", len(extra), [k[0] for k in extra])
for title, rows, _ in groups:
    print(title, [(k[0], k[1]) for k in rows])
print("blocks", len(done), "hard rows with table", sum(1 for line in md if line == "All four systems:"))
