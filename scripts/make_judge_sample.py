"""D9 judge sample (40 answers) and the blind rating sheet (M3a, Tasks 2-3). No LLM call, no judge output used.

  python scripts/make_judge_sample.py            # reads eval_runs/m3/v1_test.jsonl
Writes .local/m3/judge_sample.json (ids + turn + pool: Yassine must NOT open it before rating) and
.local/m3/rating_sheet.csv (random order, no pool information, no ids). Context = the full parent-article text exactly as passed to the writer (no truncation).

Pool (D9a): v1 answers (v1_action == answer) on answerable test rows: turn 1 of answer_single/answer_multi,
and turn 2 of clarify rows whose turn2_action is answer. "Likely bad" (D9) = answer_multi (for turn 2:
two or more distinct relevant article numbers) OR retrieval miss (some relevant article number is not among
the first 5 distinct retrieved articles) OR top reranker score < -0.5. 20 from the bad pool, 20 from the
rest, seed 20261220. A short group is taken whole and the other group fills up.
"""
from __future__ import annotations

import csv
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.dataset_schema import Question, article_number, load_questions

RUN = Path("eval_runs/m3/v1_test.jsonl")
SAMPLE = Path(".local/m3/judge_sample.json")
SHEET = Path(".local/m3/rating_sheet.csv")
SAMPLE_SEED, SHEET_SEED = 20261220, 20261221
N_BAD, N_REST = 20, 20
RERANK_BAD = -0.5
REPORT_CONTEXT_OVER = 4000  # no truncation anywhere: only used to REPORT how many sample rows have a longer context
EXCEL_CELL_LIMIT = 32_767
_SEP = "\n\n---\n\n"


def relevant_numbers(q: Question) -> set[int]:
    return {article_number(a) for a in q.relevant_articles}


def in_pool(rec: dict, q: Question) -> bool:
    if rec["v1_action"] != "answer":
        return False
    if rec["turn"] == 1:
        return q.expected_action in ("answer_single", "answer_multi")
    return q.expected_action == "clarify" and q.turn2_action == "answer"


def is_likely_bad(rec: dict, q: Question) -> tuple[bool, list[str]]:
    rel = relevant_numbers(q)
    why = []
    if len(rel) >= 2:
        why.append("multi")
    if rel and not rel <= set(rec["retrieved_articles"][:5]):
        why.append("retrieval_miss")
    if rec["top_reranker_score"] < RERANK_BAD:
        why.append("low_rerank")
    return bool(why), why


def select_sample(records: list[dict], by_id: dict[str, Question], seed: int = SAMPLE_SEED) -> dict:
    pool = sorted((r for r in records if in_pool(r, by_id[r["id"]])), key=lambda r: (r["id"], r["turn"]))
    bad, rest = [], []
    for r in pool:
        flag, why = is_likely_bad(r, by_id[r["id"]])
        (bad if flag else rest).append((r, why))
    rng = random.Random(seed)
    take_bad = rng.sample(bad, min(N_BAD, len(bad)))
    take_rest = rng.sample(rest, min(N_REST, len(rest)))
    # a short group is taken whole; the other group fills the gap from its leftovers (seeded)
    short_bad, short_rest = N_BAD - len(take_bad), N_REST - len(take_rest)
    left_rest = [x for x in rest if x not in take_rest]
    left_bad = [x for x in bad if x not in take_bad]
    if short_bad > 0:
        take_rest = take_rest + rng.sample(left_rest, min(short_bad, len(left_rest)))
    if short_rest > 0:
        take_bad = take_bad + rng.sample(left_bad, min(short_rest, len(left_bad)))
    items = ([{"id": r["id"], "turn": r["turn"], "pool": "likely_bad", "why": why} for r, why in take_bad]
             + [{"id": r["id"], "turn": r["turn"], "pool": "rest", "why": why} for r, why in take_rest])
    return {"seed": seed, "pool_size": len(pool), "likely_bad_available": len(bad), "rest_available": len(rest),
            "taken_likely_bad": len(take_bad), "taken_rest": len(take_rest), "total": len(items), "items": items}


def context_length_report(sample: dict, records: dict) -> dict:
    """How many of the sampled rows have a context over REPORT_CONTEXT_OVER chars (whole context, and any single
    parent article), plus the longest context and how many exceed the Excel/Sheets cell limit."""
    lens, longest_article = [], []
    for it in sample["items"]:
        ctx = records[(it["id"], it["turn"])]["context"]
        lens.append(len(ctx))
        longest_article.append(max(len(sec.partition("\n")[2]) for sec in ctx.split(_SEP)))
    return {"n": len(lens), "context_over_4000_chars": sum(n > REPORT_CONTEXT_OVER for n in lens),
            "any_parent_article_over_4000_chars": sum(n > REPORT_CONTEXT_OVER for n in longest_article),
            "max_context_chars": max(lens) if lens else 0,
            "over_cell_limit_32767": sum(n > EXCEL_CELL_LIMIT for n in lens)}


def numbered_items(sample: dict, seed: int = SHEET_SEED) -> list[dict]:
    """The 40 sample items in the blind (shuffled) order; sample_no = position + 1. Shared by the rating sheet and
    the judge runner so both use the same numbering."""
    items = list(sample["items"])
    random.Random(seed).shuffle(items)
    return items


def rating_rows(sample: dict, records: dict, by_id: dict[str, Question], seed: int = SHEET_SEED) -> list[dict]:
    """One row per sample item: question, numbered key facts, full context, answer, then the blank rating columns:
    faithfulness_1to5, kf1_verdict ... kfN_verdict (N = most key facts in any sampled row), notes."""
    items = numbered_items(sample, seed)
    n_cols = max(len(by_id[it["id"]].key_facts) for it in items)
    rows = []
    for n, it in enumerate(items, 1):
        rec, q = records[(it["id"], it["turn"])], by_id[it["id"]]
        row = {"sample_no": n, "question": rec["question_sent"],
               "relevant_articles": ", ".join(q.relevant_articles),
               "key_facts": "\n".join(f"{i}. {f}" for i, f in enumerate(q.key_facts, 1)),
               "context_given_to_writer": rec["context"], "answer": rec["answer"], "faithfulness_1to5": ""}
        for i in range(1, n_cols + 1):
            row[f"kf{i}_verdict"] = ""
        row["notes"] = ""
        rows.append(row)
    return rows


VERDICT_HELP = ("faithfulness_1to5: 1-5. kfN_verdict (one per numbered key fact; leave unused columns empty): "
                "present | missing_or_wrong | contradicted. present = the answer states the fact incl. its condition; "
                "missing_or_wrong = not stated / only part / something different; contradicted = states the opposite.")


def main() -> None:
    questions = load_questions("data/real_questions.json")
    by_id = {q.id: q for q in questions}
    records = [json.loads(l) for l in RUN.read_text(encoding="utf-8").splitlines() if l.strip()]
    sample = select_sample(records, by_id)
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_text(json.dumps(sample, indent=2), encoding="utf-8")
    by_key = {(r["id"], r["turn"]): r for r in records}
    rows = rating_rows(sample, by_key, by_id)
    ctx_report = context_length_report(sample, by_key)
    (SHEET.parent / "rating_sheet_README.txt").write_text(VERDICT_HELP + "\n", encoding="utf-8")
    with SHEET.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print({k: v for k, v in sample.items() if k != "items"}, "\ncontext lengths (full text, no truncation):", ctx_report)


if __name__ == "__main__":
    main()
