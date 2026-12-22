"""Write eval_runs/m6/TUNING_AGENT.md from the tuning traces (no LLM calls, no services).
Text under "## Notes" is kept across reruns."""
from __future__ import annotations

import statistics

from core.dataset_schema import action_class, article_number
from scripts.run_agent import NEAR_MISS, OUT, TUNE_PATH, TUNING, tuning_rows
from scripts.run_m5 import read_jsonl

ACTION_CLASS = {"answer": "answer", "ask_clarification": "clarify", "decline": "decline", "invalid": "invalid"}
MAX_PARENTS = 5


def writer_articles(rec: dict) -> list[int]:
    """What would go to the writer: the covered parts' articles (max 5) when the agent answers, else nothing."""
    if rec["action"] != "answer":
        return []
    return list(dict.fromkeys(p["article"] for p in rec["parts"] if p["label"] == "covered"))[:MAX_PARENTS]


def answered_with_article(rec: dict) -> bool:
    """Answered AND at least one labelled article goes to the writer (answer rows)."""
    return rec["action"] == "answer" and bool(set(rec["relevant"]) & set(writer_articles(rec)))


def table(head: list, rows: list[list]) -> list[str]:
    return ["| " + " | ".join(map(str, head)) + " |", "|" + "---|" * len(head)] + \
           ["| " + " | ".join(map(str, r)) + " |" for r in rows] + [""]


def form_text(form: list[dict]) -> str:
    out = []
    for p in form:
        extra = f" Art. {p['article']}" if "article" in p else (f" [{p['search_query']}]" if "search_query" in p else "")
        out.append(f"{p['label']}{extra}: {p['need']}")
    return "; ".join(out).replace("|", "/").replace("\n", " ") or "(no valid form)"


def write_report() -> None:
    rows = {q.id: q for q in tuning_rows(TUNING)}
    recs = {r["id"]: r for r in read_jsonl(TUNE_PATH)}
    ran = [recs[i] for i in TUNING if i in recs]
    n_ran = len(ran)
    correct = {r["id"]: ACTION_CLASS[r["action"]] == action_class(rows[r["id"]].expected_action) for r in ran}

    md = ["# M6a: agent tuning pass 1 (dev, D48 tuning rows)", "",
          f"Hosted `openai/gpt-oss-20b`, effort low, prompt `agent_decider_v1.md`, turn 1, decisions only (no writer). "
          f"Passages by the D50 mapping. Rows run: **{n_ran}/{len(TUNING)}**." +
          ("" if n_ran == len(TUNING) else f" Not run yet: {', '.join(i for i in TUNING if i not in recs)}."), "",
          "## Action accuracy", ""]
    groups = [("answer_single", lambda q: q.expected_action == "answer_single"),
              ("answer_multi", lambda q: q.expected_action == "answer_multi"),
              ("clarify", lambda q: q.expected_action == "clarify"),
              ("decline", lambda q: q.expected_action == "decline"),
              ("of which near-miss", lambda q: q.id in NEAR_MISS), ("**all**", lambda q: True)]
    table_rows = []
    for label, pick in groups:
        ids = [r["id"] for r in ran if pick(rows[r["id"]])]
        total = sum(pick(q) for q in rows.values())
        table_rows.append([label, f"{sum(correct[i] for i in ids)}/{len(ids)}", total])
    md += table(["category", "correct / run", "in tuning set"], table_rows)
    answers = sum(action_class(rows[r["id"]].expected_action) == "answer" for r in ran)
    md += [f"\"Always answer\" scores **13/20** on the whole set and {answers}/{n_ran} on the rows run.", ""]
    md += table(["expected \\ agent", "answer", "clarify", "decline", "invalid"],
                [[exp, *[sum(ACTION_CLASS[r["action"]] == a and action_class(rows[r["id"]].expected_action) == exp
                             for r in ran) for a in ("answer", "clarify", "decline", "invalid")]]
                 for exp in ("answer", "clarify", "decline")])

    labelled = [r for r in ran if r["relevant"]]
    md += [f"**Answered AND at least one labelled article goes to the writer: {sum(map(answered_with_article, labelled))}"
           f"/{len(labelled)} answer rows** (action alone: {sum(r['action'] == 'answer' for r in labelled)}/{len(labelled)}).", ""]

    md += ["## Relevant articles found", ""]
    with_rel = [r for r in ran if r["relevant"]]
    stats = []
    for label, get in (("after the first search (5 chunks)", lambda r: r["first_search_articles"]),
                       ("after all searches", lambda r: r["shown_articles"]),
                       ("articles that would go to the writer", writer_articles)):
        found = [len(set(r["relevant"]) & set(get(r))) for r in with_rel]
        total = sum(len(r["relevant"]) for r in with_rel)
        if with_rel:
            stats.append([label, f"{sum(found)}/{total}",
                          f"{100 * statistics.mean(f / len(r['relevant']) for f, r in zip(found, with_rel)):.1f}%",
                          len(with_rel)])
    md += table(["stage", "found (pooled)", "mean recall per row", "rows with labelled articles"], stats)

    calls = [r["api_calls"] for r in ran]
    tokens = [sum(c["total_tokens"] or 0 for d in r["decisions"] for c in d["calls"]) for r in ran]
    md += ["## Retries, forced, invalid, cost", ""]
    if ran:
        md += table(["rows", "retries", "forced decisions", "invalid", "calls total", "calls per question",
                     "tokens total", "tokens per question"],
                    [[n_ran, sum(r["retries"] for r in ran), sum(r["forced"] for r in ran),
                      sum(r["action"] == "invalid" for r in ran), sum(calls), f"{statistics.mean(calls):.2f}",
                      f"{sum(tokens):,}", f"{statistics.mean(tokens):,.0f}"]])

    md += ["## Per row", ""]
    for r in ran:
        q = rows[r["id"]]
        n_tok = sum(c["total_tokens"] or 0 for d in r["decisions"] for c in d["calls"])
        arts = sorted({article_number(a) for a in q.relevant_articles})
        md += [f"### {r['id']}: {'correct' if correct[r['id']] else 'WRONG'} (agent: {r['action']})", "",
               f"Question: {q.question}", "",
               f"Expected: {q.expected_action}, articles {arts or '-'}. Calls {r['api_calls']}, tokens {n_tok:,}.", ""]
        md += table(["#", "searches left", "shown (new)", "form", "action", "query / text", "validator"],
                    [[d["n"], d["searches_left"], ", ".join(map(str, d["new_articles"])) or "none",
                      form_text(d["form"]), d["action"], (d["text"] or "-").replace("|", "/").replace("\n", " ")
                      if d["action"] != "answer" else "-",
                      d["validator"]["status"] + (": " + "; ".join(d["validator"]["errors"]).replace("|", "/")
                                                  if d["validator"]["errors"] else "")]
                     for d in r["decisions"]])

    path = OUT / "TUNING_AGENT.md"
    text = "\n".join(md)
    if path.exists():
        _, mark, notes = path.read_text(encoding="utf-8").partition("\n## Notes")
        text += mark + notes
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}")
