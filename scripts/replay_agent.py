"""M6b: replay tuning pass 1 without any LLM call (dev tuning rows only).

  1. The follow-up searches of the answer rows that searched again, in three query variants.
  2. The articles the writer would receive on the answer rows, three ways.

  python scripts/replay_agent.py      # needs Qdrant + Elasticsearch; prints markdown
Uses the forms saved in eval_runs/m6/agent_dev_v1.jsonl and the unchanged retrieval v2 + D50 mapping.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from pipelines.agent.loop import CHUNKS_PER_SEARCH, MAX_PARENTS, _new_chunks
from pipelines.agent.search import V2Search
from scripts.report_agent import table, writer_articles
from scripts.run_agent import TUNE_PATH, TUNING, tuning_rows
from scripts.run_m5 import build_v2, read_jsonl

REPLAY_ROWS = ("Q027", "Q037", "Q054", "Q080", "Q082")
_NAME_RE = re.compile(r"\b(?:General Data Protection Regulation|GDPR)\b", re.I)


def clean(query: str) -> str:
    """The query without the regulation's name."""
    return " ".join(_NAME_RE.sub(" ", query).split())


def merge_by_turns(lists: list[list], k: int = CHUNKS_PER_SEARCH) -> list:
    """First of each list, then second of each, ... without repeating a chunk, until k."""
    picked, seen = [], set()
    for rank in range(max((len(x) for x in lists), default=0)):
        for x in lists:
            if len(picked) < k and rank < len(x) and x[rank].chunk_id not in seen:
                seen.add(x[rank].chunk_id)
                picked.append(x[rank])
    return picked


def articles(chunks: list) -> list[int]:
    return list(dict.fromkeys(r.article_number for r in chunks))


def queries_of(decision: dict, variant: str) -> list[str]:
    if variant == "a":
        return [decision["query"]]
    if variant == "b":
        return [clean(decision["query"])]
    return [clean(p["search_query"]) for p in decision["form"] if p["label"] == "not_found"]


def replay(search, question: str, rec: dict, variant: str) -> tuple[list, list[str]]:
    """(all chunks shown, one line per query). Decisions and forms are those of pass 1."""
    shown = _new_chunks(search, question, [])
    log = []
    for d in rec["decisions"]:
        if d["action"] != "search":
            continue
        lists = []
        for query in queries_of(d, variant):
            got = _new_chunks(search, query, shown)
            lists.append(got)
            log.append(f"search {d['n']}: \"{query}\" -> {articles(got)}")
        new = merge_by_turns(lists)
        if variant == "c":
            log.append(f"search {d['n']}: merged -> {articles(new)}")
        shown = shown + new
    return shown, log


def fill(covered: list[int], ranking: list[int], k: int = MAX_PARENTS) -> list[int]:
    return list(dict.fromkeys(covered + ranking))[:k]


def main() -> None:
    v2 = build_v2()
    search = V2Search(v2)
    rows = {q.id: q for q in tuning_rows(TUNING)}
    recs = {r["id"]: r for r in read_jsonl(TUNE_PATH)}

    md = ["### 1. Follow-up searches replayed (5 rows)", ""]
    summary, detail, total = [], [], {"a": 0, "b": 0, "c": 0}
    n_rel = sum(len(recs[i]["relevant"]) for i in REPLAY_ROWS)
    for i in REPLAY_ROWS:
        rec, rel = recs[i], set(recs[i]["relevant"])
        cells = [i, sorted(rel)]
        for variant in "abc":
            shown, log = replay(search, rows[i].question, rec, variant)
            found = sorted(rel & set(articles(shown)))
            total[variant] += len(found)
            cells.append(f"{len(found)}/{len(rel)} {found}")
            detail += [f"- {i} ({variant}) " + line for line in log]
            if variant == "a" and articles(shown) != rec["shown_articles"]:
                raise SystemExit(f"{i}: replay {articles(shown)} differs from pass 1 {rec['shown_articles']}")
        first = sorted(rel & set(rec["first_search_articles"]))
        cells.insert(2, f"{len(first)}/{len(rel)} {first}")
        summary.append(cells)
    first_total = sum(len(set(recs[i]["relevant"]) & set(recs[i]["first_search_articles"])) for i in REPLAY_ROWS)
    summary.append(["**total**", "", f"{first_total}/{n_rel}", *[f"{total[v]}/{n_rel}" for v in "abc"]])
    md += ["Labelled articles shown after all searches. a = queries as sent (matches pass 1), b = without \"GDPR\" / "
           "\"General Data Protection Regulation\", c = each `not_found` part's own query, cleaned as in b, merged by turns "
           "into 5 new passages. Forms and the number of searches are pass 1's. No winner picked (5 rows).", "",
           *table(["row", "labelled", "first search only", "a", "b", "c"], summary),
           "Articles returned per query (new passages only):", "", *detail, ""]

    answer_ids = [i for i in TUNING if recs[i]["relevant"]]
    n_rel = sum(len(recs[i]["relevant"]) for i in answer_ids)
    per_row, sums = [], [0, 0, 0, 0]
    hits = [0, 0, 0, 0]
    for i in answer_ids:
        rec, rel = recs[i], set(recs[i]["relevant"])
        b_context = v2.retrieve(rows[i].question).context_articles()
        covered = writer_articles(rec)
        answered = rec["action"] == "answer"
        options = [b_context, covered, fill(covered, b_context) if answered else [], fill(covered, b_context)]
        cells = [i, sorted(rel), rec["action"]]
        for k, got in enumerate(options):
            n = len(rel & set(got))
            sums[k] += n
            hits[k] += bool(n)
            cells.append(f"{n}/{len(rel)} {got}")
        per_row.append(cells)
    answered_n = sum(recs[i]["action"] == "answer" for i in answer_ids)
    names = ["a: System B context", "b: agent covered only", "c: covered, then filled from B (answered rows)",
             "c': same, every row whatever the action"]
    md += [f"### 2. What the writer would receive ({len(answer_ids)} answer rows, {n_rel} labelled articles)", "",
           f"The agent answered {answered_n} of the {len(answer_ids)} rows; in b and c the others send nothing to the writer. "
           "a and c' ignore the agent's action.", "",
           *table(["variant", "labelled articles", "rows with at least one"],
                  [[name, f"{s}/{n_rel}", f"{h}/{len(answer_ids)}"] for name, s, h in zip(names, sums, hits)]),
           *table(["row", "labelled", "agent", "a", "b", "c", "c'"], per_row)]
    print("\n".join(md))


if __name__ == "__main__":
    main()
