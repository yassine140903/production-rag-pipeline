"""Deterministic validator for one agent decision (D47, D49). Plain Python, no LLM. Extends the router's (D38).

Two levels:
  * the FORM (`parts`): non-empty list, allowed labels, every covered article was shown, search_query present on
    not_found parts while searches are left. An invalid form cannot be forced.
  * the ACTION: the tool must be the one the form implies and carry its own text argument. If the form is valid and
    the action is wrong, the code can take the implied action (`forced`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pipelines.agent.tools import ANSWER, ASK, DECLINE, EXTRA_ARG, SEARCH, allowed_labels, allowed_tools
from pipelines.router.validator import _calls_from_result

_ARTICLE_RE = re.compile(r"^\s*(?:GDPR\s+)?(?:Art(?:icle|\.)?\s*)?(\d{1,2})\s*(?:\([0-9a-z]{1,2}\))*\s*$", re.I)


@dataclass
class Check:
    form_ok: bool
    ok: bool                                   # form and action both fine
    parts: list[dict] = field(default_factory=list)   # normalised
    tool: str | None = None                    # what the model called
    implied: str | None = None                 # what the form implies (None if the form is invalid)
    text: str | None = None                    # the tool's own argument (query / question / reason)
    errors: list[str] = field(default_factory=list)
    repairs: list[dict] = field(default_factory=list)
    force_now: bool = False                    # `search` with no searches left: force at once, no retry


def implied_action(parts: list[dict], searches_left: int) -> str:
    labels = {p["label"] for p in parts}
    if "other_law" in labels:
        return DECLINE
    if "user_must_say" in labels:
        return ASK
    if "not_found" in labels:
        if searches_left > 0:
            return SEARCH
        return ANSWER if "covered" in labels else DECLINE
    return ANSWER


def _article(value: Any, repairs: list) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and (m := _ARTICLE_RE.match(value)):
        repairs.append({"rule": "article_number_from_text", "before": value, "after": int(m.group(1))})
        return int(m.group(1))
    return None


def _parts(raw: Any, turn: int, searches_left: int, shown: set[int], errors: list, repairs: list) -> list[dict]:
    if not isinstance(raw, list) or not raw:
        errors.append("`parts` must be a non-empty list")
        return []
    labels, out = allowed_labels(turn), []
    for i, p in enumerate(raw, 1):
        if not isinstance(p, dict):
            errors.append(f"part {i} is not an object")
            continue
        need = p.get("need")
        if not isinstance(need, str) or not need.strip():
            errors.append(f"part {i}: `need` must be a non-empty string")
            continue
        label = p.get("label")
        clean = label.strip().lower() if isinstance(label, str) else label
        if clean not in labels:
            errors.append(f"part {i}: label {label!r} is not allowed; use one of {', '.join(labels)}")
            continue
        part: dict = {"need": need.strip(), "label": clean}
        if clean == "covered":
            article = _article(p.get("article"), repairs)
            if article is None:
                errors.append(f"part {i}: a covered part needs its article number")
                continue
            if article not in shown:
                errors.append(f"part {i}: Article {article} was not shown to you; shown: {sorted(shown)}")
                continue
            part["article"] = article
        if clean == "not_found":
            query = p.get("search_query")
            if isinstance(query, str) and query.strip():
                part["search_query"] = query.strip()
            elif searches_left > 0:
                errors.append(f"part {i}: a not_found part needs a search_query")
                continue
        out.append(part)
    return out


def validate(result: Any, turn: int, searches_left: int, shown: set[int]) -> Check:
    repairs: list[dict] = []
    if getattr(result, "model_error", None):
        return Check(False, False, errors=[f"the provider rejected the tool call: {result.model_error}"])
    calls = _calls_from_result(result, repairs)
    if len(calls) != 1:
        return Check(False, False, errors=[f"exactly one tool call is required, got {len(calls)}"], repairs=repairs)
    name, args, parse_err = calls[0]
    tool = name.strip().lower()
    if tool != name:
        repairs.append({"rule": "normalise_tool_name", "before": name, "after": tool})
    if args is None:
        return Check(False, False, tool=tool, repairs=repairs,
                     errors=[f"the arguments are not a valid JSON object ({parse_err or 'missing'})"])
    errors: list[str] = []
    parts = _parts(args.get("parts"), turn, searches_left, shown, errors, repairs)
    if errors:
        return Check(False, False, parts=parts, tool=tool, errors=errors, repairs=repairs)

    implied = implied_action(parts, searches_left)
    allowed = allowed_tools(turn)
    key = EXTRA_ARG.get(tool)
    value = args.get(key) if key else None
    text = value.strip() if isinstance(value, str) and value.strip() else None
    exhausted = tool == SEARCH and searches_left <= 0
    if exhausted:
        errors.append(f"no searches left; your labels require `{implied}`")
    elif tool not in allowed:
        errors.append(f"tool {tool!r} is not available now; available: {', '.join(allowed)}")
    elif tool != implied:
        errors.append(f"your labels require `{implied}`, but you called `{tool}`")
    elif key and text is None:
        errors.append(f"`{tool}` needs a non-empty `{key}`")
    return Check(True, not errors, parts, tool, implied, text, errors, repairs, force_now=exhausted)
