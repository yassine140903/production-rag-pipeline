"""The agent's four tools (D11), with decision form v3 (D54). Every tool takes `parts`, and on turn 1 also
`missing_fact`.

The schema only tells the model the field names. The provider validates tool calls against it and rejects the whole
reply on a mismatch, so it has no enums, nothing required, extra fields allowed and no type that could refuse a reply.
Every check is in the code validator, which can repair and log.
"""
from __future__ import annotations

SEARCH, ASK, DECLINE, ANSWER = "search", "ask_clarification", "decline", "answer"
LABELS = ("covered", "not_found", "other_law")
# Each tool's own text argument besides the form.
EXTRA_ARG = {SEARCH: "query", ASK: "question", DECLINE: "reason", ANSWER: None}
_ANY = ["string", "number", "integer", "boolean", "object", "array", "null"]


def allowed_tools(turn: int) -> tuple[str, ...]:
    """`search` is offered on every decision: the provider rejects a call to a tool that was not offered, and the
    validator could then not see the form. With no searches left the code forces the action the form implies."""
    names = [SEARCH, ASK, DECLINE, ANSWER]
    if turn == 2:  # D2: no second question
        names.remove(ASK)
    return tuple(names)


def _field(description: str) -> dict:
    return {"type": list(_ANY), "description": description}


def form_properties(turn: int) -> dict:
    part = {"type": list(_ANY), "additionalProperties": True, "properties": {
        "need": _field("Text. One thing a correct answer needs."),
        "label": _field("Text: covered, not_found or other_law."),
        "article": _field("Article number, for a covered part."),
        "search_query": _field("Text. Search query, for a not_found part."),
    }}
    parts = {"type": list(_ANY), "items": part,
             "description": "A list of objects {need, label, article, search_query}, one per thing a correct answer needs."}
    props = {}
    if turn == 1:
        props["missing_fact"] = _field('Text. The missing fact in a few words, or "none".')
    props["parts"] = parts
    return props


def tool_schemas(turn: int) -> list[dict]:
    spec = {SEARCH: ("Search the GDPR again.", "Text. The search query."),
            ASK: ("Ask the user for the one missing fact.", "Text. The question to ask the user."),
            DECLINE: ("The GDPR articles cannot answer this.", "Text. Short reason."),
            ANSWER: ("Answer from the covered articles.", None)}
    tools = []
    for name in allowed_tools(turn):
        description, arg_text = spec[name]
        props = form_properties(turn)
        if arg_text:
            props[EXTRA_ARG[name]] = _field(arg_text)
        tools.append({"type": "function", "function": {"name": name, "description": description, "parameters": {
            "type": "object", "properties": props, "additionalProperties": True}}})
    return tools
