"""Deterministic validator for one agent decision (D49, D54). Plain Python, no LLM. Extends the router's (D38).

  * the FORM: `parts` (non-empty; each a `need` and a label covered / not_found / other_law; covered needs the number
    of an article that was shown) and, on turn 1, `missing_fact` (text). Anything else wrong with them is repaired
    and logged, or the reply is broken.
  * the ACTION: the tool must be the one the form implies. An empty text argument is filled in from the form.
With `lenient=True` (the question's one retry is used) a covered article that was never shown turns its part into
not_found instead of failing the reply.
`format_error` marks replies rejected for their shape, not for what the model decided (the format check reads it).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from pipelines.agent.tools import ANSWER, ASK, DECLINE, EXTRA_ARG, SEARCH, allowed_tools, labels_for
from pipelines.router.validator import _calls_from_result

NONE = "none"
# D58: one reference = a number with optional sub-parts ("Art. 37", "37.1", "37(1)", "Article 37, paragraph 1").
_REF = (r"(?:(?:GDPR\s+)?Art(?:icles?|\.)?\s*)?(\d{1,2})(?!\d)"
        r"(?:\.\d{1,2}(?!\d)|\s*\([0-9a-z]{1,4}\)"
        r"|\s*,?\s*(?:paragraphs\s*\(?\d{1,2}\)?(?:\s*(?:,|and|-|to)\s*\(?\d{1,2}\)?)*"
        r"|(?:sub-?paragraph|paragraph|para\.?|point|letter)\s*\(?(?:\d{1,2}|[a-z])\)?(?![a-z0-9])))*")
_REF_RE = re.compile(_REF, re.I)
_ARTICLES_RE = re.compile(rf"\s*(?:GDPR\s+)?{_REF}(?:\s*(?:,|;|/|&|\band\b)\s*{_REF})*(?:\s+(?:of\s+(?:the\s+)?)?GDPR)?\s*\.?\s*", re.I)


def _article_from_text(value: str) -> int | None:
    """The one article a text names; None if it is not a reference or names two different articles."""
    if not _ARTICLES_RE.fullmatch(value):
        return None
    numbers = {int(n) for n in _REF_RE.findall(value)}
    return numbers.pop() if len(numbers) == 1 else None
_NONE_RE = re.compile(r"(?:none|n/?a|null|nil|nothing|no|not applicable|no missing fact)(?:\s*[-:;,.(\u2013\u2014].*)?", re.S)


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
    missing_fact: str | None = None            # turn 1: the fact or "none"
    format_error: bool = False
    reason: str | None = None                  # the first error as one short sentence, for the retry message


def implied_action(parts: list[dict], searches_left: int, missing_fact: str | None = None) -> str:
    labels = {p["label"] for p in parts}
    if "other_law" in labels:
        return DECLINE
    if "user_must_say" in labels:  # form v1
        return ASK
    if missing_fact and missing_fact != NONE:
        return ASK
    if "not_found" in labels:
        if searches_left > 0:
            return SEARCH
        return ANSWER if "covered" in labels else DECLINE
    return ANSWER


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _first(parts: list[dict], label: str) -> dict | None:
    return next((p for p in parts if p["label"] == label), None)


def action_text(action: str, parts: list[dict], missing_fact: str | None) -> str | None:
    """The action's text built from the form: for an empty argument, a forced action or a fallback."""
    if action == SEARCH:
        part = _first(parts, "not_found")
        return part and (part.get("search_query") or part["need"])
    if action == ASK:
        part = _first(parts, "user_must_say")
        fact = part["need"] if part else missing_fact
        return fact and f"Could you tell me this: {fact.rstrip(' .?')}?"
    if action == DECLINE:
        part = _first(parts, "other_law") or _first(parts, "not_found")
        return part and part["need"]
    return None


def _article(value: Any, repairs: list) -> int | None:
    if isinstance(value, list) and len(value) == 1:
        repairs.append({"rule": "article_from_list", "before": value, "after": value[0]})
        value = value[0]
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        repairs.append({"rule": "article_number_from_decimal", "before": value, "after": int(value)})
        return int(value)
    if isinstance(value, str) and (number := _article_from_text(value)) is not None:
        repairs.append({"rule": "article_number_from_text", "before": value, "after": number})
        return number
    return None


def _missing_fact(args: dict, repairs: list) -> str:
    """D54: absent, empty or any way of writing "none" reads as "none"."""
    if "missing_fact" not in args:
        repairs.append({"rule": "missing_fact_absent"})
        return NONE
    value = args["missing_fact"]
    if isinstance(value, dict):  # the v2 form's object
        repairs.append({"rule": "missing_fact_from_object", "before": value})
        value = value.get("fact")
    elif isinstance(value, list):
        repairs.append({"rule": "missing_fact_from_list", "before": value})
        value = "; ".join(v for v in value if isinstance(v, str))
    if not isinstance(value, str) or not value.strip(" \"'."):
        repairs.append({"rule": "missing_fact_empty", "before": value})
        return NONE
    if _NONE_RE.fullmatch(value.strip(" \"'").casefold()):
        if value.strip() != NONE:
            repairs.append({"rule": "missing_fact_none_variant", "before": value})
        return NONE
    return value.strip()


def _parts(raw: Any, passages: list, lenient: bool, errors: list, reasons: list,
           repairs: list, labels: tuple[str, ...]) -> tuple[list[dict], bool]:
    """(normalised parts, whether an error is about the reply's shape)."""
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, (list, dict)):
            repairs.append({"rule": "parts_from_text", "before": raw})
            raw = parsed
    if isinstance(raw, dict):
        repairs.append({"rule": "parts_from_object", "before": raw})
        raw = [raw]
    if not isinstance(raw, list) or not raw:
        errors.append("`parts` must be a non-empty list")
        reasons.append("the list of parts was missing or empty")
        return [], True
    out, bad_shape = [], False
    shown = {r.article_number for r in passages}
    for i, p in enumerate(raw, 1):
        if not isinstance(p, dict):
            errors.append(f"part {i} is not an object")
            reasons.append(f"part {i} did not have the named fields")
            bad_shape = True
            continue
        label = p.get("label")
        clean = re.sub(r"[\s-]+", "_", label.strip().lower()) if isinstance(label, str) else label
        if clean not in labels:
            errors.append(f"part {i}: label {label!r} is not allowed; use one of {', '.join(labels)}")
            reasons.append(f"part {i} needs the label {', '.join(labels[:-1])} or {labels[-1]}")
            bad_shape = True
            continue
        if clean != label:
            repairs.append({"rule": "normalise_label", "before": label, "after": clean})
        query, need = _text(p.get("search_query")), _text(p.get("need"))
        if not need:
            if not query:
                errors.append(f"part {i}: `need` must be a non-empty text")
                reasons.append(f"part {i} did not say what is needed")
                bad_shape = True
                continue
            repairs.append({"rule": "need_from_search_query", "part": i, "after": query})
            need = query
        part: dict = {"need": need, "label": clean}
        if clean == "covered":
            article = _article(p.get("article"), repairs)
            if article is None or article not in shown:
                if not lenient:
                    errors.append(f"part {i}: a covered part needs its article number" if article is None else
                                  f"part {i}: Article {article} was not shown to you; shown: {sorted(shown)}")
                    bad_shape |= article is None
                    reasons.append(f"part {i} is covered but has no article number" if article is None else
                                   f"part {i} cites Article {article}, which was not shown to you")
                    continue
                repairs.append({"rule": "covered_not_shown", "part": i, "article": p.get("article")})
                part["label"] = "not_found"
                if query:
                    part["search_query"] = query
            else:
                part["article"] = article
        elif clean == "not_found" and query:
            part["search_query"] = query
        out.append(part)
    return out, bad_shape


def validate(result: Any, turn: int, searches_left: int, passages: list, lenient: bool = False,
             version: str = "v3") -> Check:
    """`passages` = every chunk shown so far."""
    repairs: list[dict] = []

    def broken(message: str, reason: str, tool: str | None = None) -> Check:
        return Check(False, False, tool=tool, errors=[message], repairs=repairs, format_error=True, reason=reason)

    if getattr(result, "model_error", None):
        return broken(f"the provider rejected the tool call: {result.model_error}", "the tool call was malformed")
    calls = _calls_from_result(result, repairs)
    if len(calls) != 1:
        return broken(f"exactly one tool call is required, got {len(calls)}",
                      "it had more than one tool call" if calls else "it had no tool call")
    name, args, parse_err = calls[0]
    tool = name.strip().lower()
    if tool != name:
        repairs.append({"rule": "normalise_tool_name", "before": name, "after": tool})
    if args is None:
        return broken(f"the arguments are not a valid JSON object ({parse_err or 'missing'})",
                      "the tool arguments could not be read", tool)
    errors: list[str] = []
    reasons: list[str] = []
    parts, bad_shape = _parts(args.get("parts"), passages, lenient, errors, reasons, repairs,
                             labels_for(turn, version))
    missing = _missing_fact(args, repairs) if turn == 1 and version == "v3" else None
    form = dict(parts=parts, tool=tool, repairs=repairs, missing_fact=missing)
    if errors:
        return Check(False, False, errors=errors, format_error=bad_shape, reason=reasons[0], **form)

    implied = implied_action(parts, searches_left, missing)
    allowed = allowed_tools(turn)
    exhausted = tool == SEARCH and searches_left <= 0
    if exhausted:
        errors.append(f"no searches left; your form requires `{implied}`")
        reasons.append(f"there are no searches left, so your form calls for {implied}")
    elif tool not in allowed:
        errors.append(f"tool {tool!r} is not available now; available: {', '.join(allowed)}")
        reasons.append(f"that tool is not available now, and your form calls for {implied}")
    elif tool != implied:
        errors.append(f"your form requires `{implied}`, but you called `{tool}`")
        reasons.append(f"your form calls for {implied}, not {tool}")
    key = EXTRA_ARG.get(tool)
    text = _text(args.get(key)) if key else None
    if not errors and key and text is None:
        text = action_text(implied, parts, missing)
        repairs.append({"rule": f"empty_{key}", "before": args.get(key), "after": text})
    return Check(True, not errors, implied=implied, text=text, errors=errors, force_now=exhausted,
                 reason=reasons[0] if reasons else None, **form)
