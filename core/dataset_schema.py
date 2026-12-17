"""Dataset schema v2 for data/real_questions.json (D24-D27).

`Question` validates one row; `load_questions` loads a file and checks groups
(rows sharing a pair_id, and a derived row with its source, share a split).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

FRESH_POST = "fresh post (no row)"

# "15", "12(3)", "5(1)(c)": article 1-99, then any number of (n) / (a) groups.
ARTICLE_REF_RE = re.compile(r"^(?:[1-9]|[1-9][0-9])(?:\((?:[0-9]{1,2}|[a-z]{1,2})\))*$")
_ARTICLE_NUMBER_RE = re.compile(r"^\d+")

Action = Literal["answer_single", "answer_multi", "clarify", "decline"]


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
    false_premise: bool
    multi_intent: bool
    decline_type: Literal["out_of_corpus", "prediction", "non_legal", "specific_advice"] | None = None
    decline_difficulty: Literal["easy", "medium", "hard"] | None = None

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

        numbers = {article_number(r) for r in self.relevant_articles}
        if action == "answer_single" and len(numbers) != 1:
            raise ValueError(f"answer_single needs exactly 1 distinct article number, got {sorted(numbers)}")
        if action == "answer_multi" and len(numbers) < 2:
            raise ValueError(f"answer_multi needs at least 2 distinct article numbers, got {sorted(numbers)}")

        if action == "decline":
            if self.decline_type is None or self.decline_difficulty is None:
                raise ValueError("decline requires decline_type and decline_difficulty")
        elif self.decline_type is not None or self.decline_difficulty is not None:
            raise ValueError("decline_type and decline_difficulty must be None unless expected_action is decline")

        if action in ("answer_single", "answer_multi") and self.split == "test" and not self.key_facts:
            raise ValueError("answer rows in the test split need non-empty key_facts")
        return self


def check_groups(questions: list[Question]) -> None:
    """Rows sharing a pair_id, and a derived row with its source row, must share a split."""
    errors: list[str] = []
    by_id: dict[str, Question] = {}
    for q in questions:
        if q.id in by_id:
            errors.append(f"duplicate id {q.id}")
        by_id[q.id] = q

    pairs: dict[str, list[Question]] = defaultdict(list)
    for q in questions:
        if q.pair_id:
            pairs[q.pair_id].append(q)
        if q.derived_from and q.derived_from != FRESH_POST:
            src = by_id.get(q.derived_from)
            if src is None:
                errors.append(f"{q.id}: derived_from {q.derived_from!r} is not a row id in this file")
            elif src.split != q.split:
                errors.append(f"{q.id} (split={q.split}) is derived from {src.id} (split={src.split})")
    for pid, rows in pairs.items():
        if len({r.split for r in rows}) > 1:
            errors.append(f"pair {pid} spans splits: " + ", ".join(f"{r.id}={r.split}" for r in rows))
    if errors:
        raise ValueError("dataset group check failed:\n  " + "\n  ".join(errors))


def load_questions(path: str | Path = "data/real_questions.json") -> list[Question]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON list of question objects")
    questions = [Question.model_validate(row) for row in data]
    check_groups(questions)
    return questions
