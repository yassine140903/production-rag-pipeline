"""Export the labelling-sheet CSV to data/real_questions.json through core/dataset_schema.py (M2 close).

Usage: python scripts/export_real_questions.py [sheet.csv] [out.json]
Public JSON gets: question = paraphrase (never the original title, D22); not candidate_articles or notes.
Those go to .local/labelling_notes.csv (id, uk_flag, candidate_articles, notes).
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.dataset_schema import Question, load_questions  # noqa: E402

HEADER_ROW = 8  # 1-based row of the sheet that holds the column names; rows above are counters

# decline_type / decline_difficulty for the 12 test declines (author's decision, 20 Dec 2026).
# Q044 and Q047 are also non_legal: second type kept in .local/labelling_notes.csv only.
DECLINE_LABELS = {
    "Q007": ("out_of_corpus", "medium"), "Q022": ("prediction", "easy"), "Q025": ("non_legal", "easy"),
    "Q035": ("out_of_corpus", "hard"), "Q041": ("out_of_corpus", "medium"), "Q044": ("out_of_corpus", "medium"),
    "Q045": ("out_of_corpus", "medium"), "Q047": ("out_of_corpus", "medium"), "Q051": ("out_of_corpus", "hard"),
    "Q053": ("out_of_corpus", "medium"), "Q065": ("out_of_corpus", "hard"), "Q067": ("out_of_corpus", "hard"),
}
TURN2_DECLINE = {"Q043"}  # D35 refinement: the only clarify -> decline row

_PART = re.compile(r"^([a-z]:)\s*(?:\d+\)\s*)?(.*)$")
_NUM = re.compile(r"^\d+\)\s*")


def parse_key_facts(text: str, multi_intent: bool) -> list[str]:
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        m = _PART.match(line)
        out.append(f"{m.group(1)} {m.group(2)}" if (m and multi_intent) else _NUM.sub("", line))
    return out


def read_sheet(path: Path) -> list[dict]:
    rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8-sig"), newline="")))
    header = rows[HEADER_ROW - 1]
    return [dict(zip(header, r)) for r in rows[HEADER_ROW:] if r and r[0].strip()]


def to_row(d: dict) -> dict:
    mi = "TAG multi_intent" in d["notes"]
    split = d["split"].strip()
    dtype, ddiff = DECLINE_LABELS.get(d["id"], (None, None)) if d["first_guess"] == "decline" else (None, None)
    return dict(
        id=d["id"], question=d["paraphrase"].strip(), expected_action=d["first_guess"].strip(),
        relevant_articles=[x.strip() for x in d["relevant_articles"].lstrip("'").split(",") if x.strip()],
        key_facts=parse_key_facts(d["key_facts"], mi), missing_info=d["missing_info"].strip() or None,
        source_url=d["source_url"].strip(), intent_id=d["intent_id"].strip() or None, split=split,
        pair_id=d["pair_id"].strip() or None, derived_from=d["derived_from"].strip() or None,
        uk_flag=d["uk_flag"].strip() == "UK?", false_premise=None, multi_intent=mi,
        decline_type=dtype, decline_difficulty=ddiff,
        turn2_action=("decline" if d["id"] in TURN2_DECLINE else None),
    )


def main(sheet: str = "data/raw/real_questions_sheet.csv", out: str = "data/real_questions.json") -> None:
    data = read_sheet(Path(sheet))
    rows = [to_row(d) for d in data]
    notes = Path(".local/labelling_notes.csv")
    with notes.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "uk_flag", "candidate_articles", "notes"])
        for d in data:
            w.writerow([d["id"], d["uk_flag"], d["candidate_articles (Claude, unverified)"], d["notes"]])
    # validate first (turn2_action defaults are applied by the model), then dump the validated form
    questions = [Question.model_validate(r) for r in rows]
    dumped = [q.model_dump() for q in questions]
    Path(out).write_text(json.dumps(dumped, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    load_questions(out)  # full loader incl. group rules
    print(f"wrote {len(dumped)} rows to {out}; notes to {notes}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
