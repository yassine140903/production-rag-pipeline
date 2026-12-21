"""Router decision (D5, D38): ONE decider call picks answer / clarify / decline from the question and v1's top-5
chunks. The prompt (`prompts/router_v1.md`) is FROZEN: it is loaded verbatim and its sha256 is recorded with every
decision. Both deciders (hosted gpt-oss-20b, local Nemotron) get the same messages and the same validator policy.

`decide(role, turn, question, passages, missing_info=None)` -> `Decision`. Flow: call -> validate -> (invalid) ONE retry
with the validator's error message -> still invalid -> `fallback` (counts as wrong in the evaluation). Status:
first_try (valid, no repair), repaired (valid on the first reply after safe repairs), retried (valid only on the
second reply), fallback. Infra errors (core.llm TransportError / DailyLimitReached) propagate: they are never scored.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.llm import LLMResult, call_llm
from pipelines.router.validator import ALLOWED_TURN1, ALLOWED_TURN2, Validation, validate_reply

PROMPT_PATH = Path("prompts/router_v1.md")
SECTIONS = ("SYSTEM", "USER_TURN1", "USER_TURN2", "TOOLS")


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required}}}


_REASON = {"type": "string", "description": "Short reason, at most 40 words."}
TOOLS = {
    "answer": _fn("answer", "The GDPR text can answer this question (also when the answer depends on a condition).",
                  {"reason": _REASON}, ["reason"]),
    "clarify": _fn("clarify", "One missing fact would change the answer and nothing in the question hints at it: ask the user for it.",
                   {"reason": _REASON, "question": {"type": "string", "description": "The one question to ask the user."}},
                   ["reason", "question"]),
    "decline": _fn("decline", "The rule that decides the answer is outside the GDPR text, or the question is not a legal question.",
                   {"reason": _REASON}, ["reason"]),
}


def tools_for_turn(turn: int) -> list[dict]:
    names = ALLOWED_TURN1 if turn == 1 else ALLOWED_TURN2   # turn 2: the clarify tool is not sent
    return [TOOLS[n] for n in names]


def load_prompt(path: str | Path = PROMPT_PATH) -> dict[str, str]:
    text = Path(path).read_text(encoding="utf-8")
    parts = re.split(r"^### (SYSTEM|USER_TURN1|USER_TURN2|TOOLS)\s*$", text, flags=re.M)
    sections = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    missing = [s for s in SECTIONS if s not in sections]
    if missing:
        raise ValueError(f"{path}: missing section(s) {missing}")
    return sections


def prompt_sha256(path: str | Path = PROMPT_PATH) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def format_passages(chunks: list[dict]) -> str:
    """chunks: [{"citation", "text"}] in rank order -> the {{passages}} block (article number via the citation)."""
    return "\n\n".join(f"[{c['citation']}]\n{c['text']}" for c in chunks)


def build_messages(turn: int, question: str, passages: str, missing_info: str | None = None,
                   path: str | Path = PROMPT_PATH) -> list[dict]:
    p = load_prompt(path)
    if turn == 1:
        user = p["USER_TURN1"]
    elif turn == 2:
        if not missing_info:
            raise ValueError("turn 2 needs missing_info")
        user = p["USER_TURN2"].replace("{{missing_info}}", missing_info)
    else:
        raise ValueError(f"turn must be 1 or 2, got {turn}")
    user = user.replace("{{question}}", question).replace("{{passages}}", passages)
    return [{"role": "system", "content": p["SYSTEM"]}, {"role": "user", "content": user}]


@dataclass
class Decision:
    status: str                          # first_try | repaired | retried | fallback
    action: str | None                   # answer | clarify | decline | None (fallback)
    reason: str | None = None
    clarify_question: str | None = None
    repairs: list[dict] = field(default_factory=list)       # all repairs, both attempts
    errors: list[str] = field(default_factory=list)         # validator errors that triggered the retry / fallback
    attempts: list[LLMResult] = field(default_factory=list)  # the raw results, 1 or 2
    notes: list[str] = field(default_factory=list)


def _retry_messages(messages: list[dict], first: LLMResult, error: str, allowed: tuple[str, ...]) -> list[dict]:
    shown = first.text or "; ".join(f"{tc.name}({tc.arguments_raw})" for tc in first.tool_calls) or "(no reply)"
    return messages + [
        {"role": "assistant", "content": shown},
        {"role": "user", "content": f"Your reply was not valid: {error}. Call exactly one tool, one of: "
                                    f"{', '.join(allowed)}, with all required arguments."}]


def decide(role: str, turn: int, question: str, passages: str, missing_info: str | None = None,
           **overrides: Any) -> Decision:
    allowed = ALLOWED_TURN1 if turn == 1 else ALLOWED_TURN2
    messages = build_messages(turn, question, passages, missing_info)
    tools = tools_for_turn(turn)
    first = call_llm(role, messages, tools=tools, **overrides)
    v1: Validation = validate_reply(first, allowed)
    if v1.valid:
        return Decision("repaired" if v1.repairs else "first_try", v1.action, v1.reason, v1.clarify_question,
                        v1.repairs, [], [first], v1.notes)
    second = call_llm(role, _retry_messages(messages, first, v1.error or "invalid", allowed), tools=tools, **overrides)
    v2 = validate_reply(second, allowed)
    repairs = v1.repairs + v2.repairs
    if v2.valid:
        return Decision("retried", v2.action, v2.reason, v2.clarify_question, repairs, [v1.error or "invalid"],
                        [first, second], v2.notes)
    return Decision("fallback", None, None, None, repairs, [v1.error or "invalid", v2.error or "invalid"],
                    [first, second])
