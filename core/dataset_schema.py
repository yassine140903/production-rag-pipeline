"""Dataset schema v2 for data/real_questions.json (D24-D27).

`Question` validates one row; `load_questions` loads a file, validates EVERY row and the groups, and
raises one `DatasetError` that lists each problem as `<row id>: <field>: <message>`.
Group rules: rows sharing a pair_id, and a derived row with its source, share a split; a pair is
exactly two rows with different action class: answer (single/multi) / clarify / decline (D25).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

FRESH_POST = "fresh post (no row)"

# "15", "12(3)", "5(1)(c)": article 1-99, then any number of (n) / (a) groups.
ARTICLE_REF_RE = re.compile(r"^(?:[1-9]|[1-9][0-9])(?:\((?:[0-9]{1,2}|[a-z]{1,2})\))*$")
_ARTICLE_NUMBER_RE = re.compile(r"^\d+")
# Multi-intent rows (D18): each key_fact is labelled per part, "a: ...", "b: ...", then further letters.
_PART_LABEL_RE = re.compile(r"^[a-z]:")


class DatasetError(ValueError):
    """The dataset has problems; `problems` holds one `<row id>: <field>: <message>` line each."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__(f"dataset validation failed ({len(problems)} problem(s)):\n  " + "\n  ".join(problems))

Action = Literal["answer_single", "answer_multi", "clarify", "decline"]


def action_class(action: str) -> str:
    """answer_single / answer_multi -> 'answer'; clarify and decline are their own class (D25 pairs flip the class)."""
    return "answer" if action in ("answer_single", "answer_multi") else action


def article_number(ref: str) -> int:
    """'5(1)(c)' -> 5."""
    return int(_ARTICLE_NUMBER_RE.match(ref).group())


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    expected_action: Action
    relevant_articles: list[str]
    key_facts: list[str]
    missing_info: str | None = None
    source_url: str
    intent_id: str | None = None
    split: Literal["test", "dev"]
    pair_id: str | None = None
    derived_from: str | None = None
    uk_flag: bool
    false_premise: bool | None = None  # None = not labelled
    multi_intent: bool
    decline_type: Literal["out_of_corpus", "prediction", "non_legal", "specific_advice"] | None = None
    decline_difficulty: Literal["easy", "medium", "hard"] | None = None
    # Clarify rows only: what the expected turn-2 action is (D2/D35). relevant_articles and key_facts of a
    # clarify row describe turn 2. Defaults to "answer" on clarify rows; None on every other row.
    turn2_action: Literal["answer", "decline"] | None = None

    @field_validator("id", "question")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("must not be empty")
        return v

    @field_validator("relevant_articles")
    @classmethod
    def _article_refs(cls, refs: list[str]) -> list[str]:
        bad = [r for r in refs if not ARTICLE_REF_RE.match(r)]
        if bad:
            raise ValueError(f"invalid article reference(s) {bad}: expected e.g. '15', '12(3)', '5(1)(c)' (articles 1-99)")
        return refs

    @field_validator("source_url")
    @classmethod
    def _url(cls, v: str) -> str:
        if not re.match(r"^https?://\S+$", v):
            raise ValueError("source_url must be an http(s) URL")
        return v

    @model_validator(mode="after")
    def _cross_field_rules(self) -> "Question":
        action = self.expected_action

        if action == "clarify":
            if not (self.missing_info and self.missing_info.strip()):
                raise ValueError("clarify requires a non-empty missing_info")
        elif self.missing_info is not None:
            raise ValueError("missing_info must be None unless expected_action is clarify")

        if action == "clarify":
            if self.turn2_action is None:
                self.turn2_action = "answer"
            if self.turn2_action == "decline" and self.relevant_articles:
                raise ValueError("a clarify row whose turn 2 is a decline needs empty relevant_articles")
        elif self.turn2_action is not None:
            raise ValueError("turn2_action must be None unless expected_action is clarify")

        # Dev rows carry light labels only until dev labelling (before M6): empty relevant_articles is
        # allowed there; once articles are given, the same single/multi rule applies.
        numbers = {article_number(r) for r in self.relevant_articles}
        if self.split == "test" or self.relevant_articles:
            if action == "answer_single" and len(numbers) != 1:
                raise ValueError(f"answer_single needs exactly 1 distinct article number, got {sorted(numbers)}")
            if action == "answer_multi" and len(numbers) < 2:
                raise ValueError(f"answer_multi needs at least 2 distinct article numbers, got {sorted(numbers)}")

        if action == "decline":
            if self.split == "test" and (self.decline_type is None or self.decline_difficulty is None):
                raise ValueError("decline requires decline_type and decline_difficulty")
        elif self.decline_type is not None or self.decline_difficulty is not None:
            raise ValueError("decline_type and decline_difficulty must be None unless expected_action is decline")

        if action in ("answer_single", "answer_multi") and self.split == "test" and not self.key_facts:
            raise ValueError("answer rows in the test split need non-empty key_facts")

        if self.multi_intent and self.split == "test":
            unlabelled = [f for f in self.key_facts if not _PART_LABEL_RE.match(f)]
            if unlabelled:
                raise ValueError("multi_intent rows in the test split need every key_fact labelled per part "
                                 f"('a: ...', 'b: ...'); unlabelled: {unlabelled}")
        return self


def group_problems(questions: list[Question]) -> list[str]:
    """Group-level problems as `<row id or pair>: <field>: <message>` lines (empty list = fine)."""
    problems: list[str] = []
    by_id: dict[str, Question] = {}
    for q in questions:
        if q.id in by_id:
            problems.append(f"{q.id}: id: duplicate id {q.id}")
        by_id[q.id] = q

    pairs: dict[str, list[Question]] = defaultdict(list)
    for q in questions:
        if q.pair_id:
            pairs[q.pair_id].append(q)
        if q.derived_from and q.derived_from != FRESH_POST:
            src = by_id.get(q.derived_from)
            if src is None:
                problems.append(f"{q.id}: derived_from: {q.derived_from!r} is not a row id in this file")
            elif src.split != q.split:
                problems.append(f"{q.id}: split: split={q.split} but derived from {src.id} (split={src.split})")
    for pid, rows in pairs.items():
        label = f"pair {pid}"
        if len(rows) != 2:
            problems.append(f"{label}: pair_id: a pair is exactly two rows (D25), found {len(rows)}: "
                            + ", ".join(r.id for r in rows))
            continue
        if len({r.split for r in rows}) > 1:
            problems.append(f"{label}: split: pair spans splits: " + ", ".join(f"{r.id}={r.split}" for r in rows))
        classes = [action_class(r.expected_action) for r in rows]
        if classes[0] == classes[1]:
            problems.append(f"{label}: expected_action: {rows[0].id} ({rows[0].expected_action}) and {rows[1].id} "
                            f"({rows[1].expected_action}) are both '{classes[0]}'; a pair must flip the action "
                            f"class (answer / clarify / decline, D25)")
    return problems


def check_groups(questions: list[Question]) -> None:
    """Raise DatasetError if rows sharing a pair_id, or a derived row and its source, break the group rules."""
    problems = group_problems(questions)
    if problems:
        raise DatasetError(problems)


def _row_problems(index: int, row: object) -> tuple[Question | None, list[str]]:
    rid = row.get("id") if isinstance(row, dict) else None
    label = rid if isinstance(rid, str) and rid.strip() else f"row {index + 1}"
    if not isinstance(row, dict):
        return None, [f"{label}: (row): expected a JSON object, got {type(row).__name__}"]
    try:
        return Question.model_validate(row), []
    except ValidationError as e:
        out = []
        for err in e.errors():
            field = ".".join(str(x) for x in err["loc"]) or "(row)"
            msg = str(err["msg"]).removeprefix("Value error, ")
            out.append(f"{label}: {field}: {msg}")
        return None, out


def load_questions(path: str | Path = "data/real_questions.json") -> list[Question]:
    """Load and validate every row, then the groups of the valid rows; ONE DatasetError lists everything."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON list of question objects")
    questions: list[Question] = []
    problems: list[str] = []
    for i, row in enumerate(data):
        q, errs = _row_problems(i, row)
        if q is not None:
            questions.append(q)
        problems += errs
    problems += group_problems(questions)
    if problems:
        raise DatasetError(problems)
    return questions
