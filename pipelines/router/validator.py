"""Deterministic validator for a router decider's reply (D38). Plain Python, no LLM.

`validate_reply(result, allowed)` -> `Validation`:
  * exactly ONE action: one tool call (after repairs), its name in `allowed` (turn 2 has no `clarify`);
  * required args present and of the right type: `reason` non-empty string; `clarify` also needs a non-empty
    string `question`. Extra argument keys are ignored (recorded in `notes`), not an error.
  * safe repairs only, each logged with before/after: whitespace around names/strings, name case, arguments JSON
    wrapped in a code fence, and (when there is no tool call at all) a fenced JSON object in the reply text of the
    form {"name": ..., "arguments": {...}}. Nothing else is repaired.
An invalid reply is returned with an error message (used for the single retry); never raises, never calls a model.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

TOOL_ARGS: dict[str, dict[str, type]] = {
    "answer": {"reason": str},
    "clarify": {"reason": str, "question": str},
    "decline": {"reason": str},
}
ALLOWED_TURN1 = ("answer", "clarify", "decline")
ALLOWED_TURN2 = ("answer", "decline")
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.S | re.I)
_FENCE_ANYWHERE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S | re.I)


@dataclass
class Validation:
    valid: bool
    action: str | None = None
    args: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    repairs: list[dict[str, Any]] = field(default_factory=list)   # {"rule", "before", "after"}
    notes: list[str] = field(default_factory=list)

    @property
    def reason(self) -> str | None:
        return self.args.get("reason")

    @property
    def clarify_question(self) -> str | None:
        return self.args.get("question")


def _calls_from_result(result: Any, repairs: list) -> list[tuple[str, Any, str | None]]:
    """[(name, parsed arguments or None, parse error)] from the structured tool calls; falls back to a fenced
    JSON object in the text when there are no tool calls."""
    calls = []
    for tc in result.tool_calls:
        args, err = tc.arguments, tc.parse_error
        if args is None and tc.arguments_raw:
            m = _FENCE_RE.match(tc.arguments_raw)
            if m:
                try:
                    value = json.loads(m.group(1))
                except json.JSONDecodeError:
                    value = None
                if isinstance(value, dict):
                    repairs.append({"rule": "strip_code_fence_in_arguments", "before": tc.arguments_raw, "after": m.group(1)})
                    args, err = value, None
        calls.append((tc.name, args, err))
    if calls or not result.text:
        return calls
    m = _FENCE_ANYWHERE_RE.search(result.text)
    if m:
        try:
            value = json.loads(m.group(1))
        except json.JSONDecodeError:
            return calls
        if isinstance(value, dict) and isinstance(value.get("name"), str) and isinstance(value.get("arguments"), dict):
            repairs.append({"rule": "tool_call_in_fenced_text", "before": result.text, "after": m.group(1)})
            calls.append((value["name"], value["arguments"], None))
    return calls


def validate_reply(result: Any, allowed: tuple[str, ...]) -> Validation:
    repairs: list[dict[str, Any]] = []
    if getattr(result, "model_error", None):
        return Validation(False, error=f"the provider rejected the tool call: {result.model_error}")
    calls = _calls_from_result(result, repairs)
    if not calls:
        return Validation(False, error="no tool call: reply by calling exactly one tool "
                                       f"({', '.join(allowed)})", repairs=repairs)
    if len(calls) != 1:
        return Validation(False, error=f"exactly one tool call is required, got {len(calls)}: "
                                       f"{[c[0] for c in calls]}", repairs=repairs)
    name, args, parse_err = calls[0]
    clean = name.strip().lower()
    if clean != name:
        repairs.append({"rule": "normalise_tool_name", "before": name, "after": clean})
    if clean not in TOOL_ARGS:
        return Validation(False, error=f"unknown tool {name!r}; allowed: {', '.join(allowed)}", repairs=repairs)
    if clean not in allowed:
        return Validation(False, error=f"tool {clean!r} is not allowed in this turn; allowed: {', '.join(allowed)}",
                          repairs=repairs)
    if args is None:
        return Validation(False, error=f"the arguments are not a valid JSON object ({parse_err or 'missing'})",
                          repairs=repairs)
    fixed: dict[str, str] = {}
    notes: list[str] = []
    for key, typ in TOOL_ARGS[clean].items():
        if key not in args:
            return Validation(False, error=f"missing required argument {key!r} for {clean}", repairs=repairs)
        val = args[key]
        if not isinstance(val, typ):
            return Validation(False, error=f"argument {key!r} must be a string, got {type(val).__name__}", repairs=repairs)
        stripped = val.strip()
        if stripped != val:
            repairs.append({"rule": "strip_whitespace", "before": val, "after": stripped})
        if not stripped:
            return Validation(False, error=f"argument {key!r} must not be empty", repairs=repairs)
        fixed[key] = stripped
    extra = sorted(set(args) - set(TOOL_ARGS[clean]))
    if extra:
        notes.append(f"ignored extra arguments: {extra}")
    return Validation(True, action=clean, args=fixed, repairs=repairs, notes=notes)
