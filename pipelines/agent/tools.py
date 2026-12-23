"""The agent's four tools (D11), with decision form v3 (D54). Every tool takes `parts`, and on turn 1 also
`missing_fact`.

The schema only tells the model the field names. The provider validates tool calls against it and rejects the whole
reply on a mismatch, so it has no enums, nothing required, extra fields allowed and no type that could refuse a reply.
Every check is in the code validator, which can repair and log.
"""
from __future__ import annotations

SEARCH, ASK, DECLINE, ANSWER = "search", "ask_clarification", "decline", "answer"
LABELS = ("covered", "not_found", "other_law")
# The v1 form, kept to rerun prompt v1 (D58): a `user_must_say` label instead of the `missing_fact` field.
LABELS_V1 = ("covered", "not_found", "user_must_say", "other_law")
VERSIONS = ("v3", "v1")


def labels_for(turn: int, version: str = "v3") -> tuple[str, ...]:
    if version not in VERSIONS:
        raise ValueError(f"unknown form version {version!r}")
    return LABELS_V1 if version == "v1" and turn == 1 else LABELS  # D2: no second question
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


def form_properties(turn: int, version: str = "v3") -> dict:
    labels = labels_for(turn, version)
    part = {"type": list(_ANY), "additionalProperties": True, "properties": {
        "need": _field("Text. One thing a correct answer needs."),
        "label": _field(f"Text: {', '.join(labels[:-1])} or {labels[-1]}."),
        "article": _field("Article number, for a covered part."),
        "search_query": _field("Text. Search query, for a not_found part."),
    }}
    parts = {"type": list(_ANY), "items": part,
             "description": "A list of objects {need, label, article, search_query}, one per thing a correct answer needs."}
    props = {}
    if turn == 1 and version == "v3":
        props["missing_fact"] = _field('Text. The missing fact in a few words, or "none".')
    props["parts"] = parts
    return props


def _v1_schema(turn: int) -> list[dict]:
    """The exact schema prompt v1 was shown in pass 1 (git dd63c13), strict types and required fields (D59). Only what
    the model sees: the validator stays lenient."""
    parts = {"type": "array", "description": "The things a correct answer needs, one entry each.", "items": {
        "type": "object",
        "properties": {
            "need": {"type": "string", "description": "One thing a correct answer needs."},
            "label": {"type": "string", "enum": list(labels_for(turn, "v1"))},
            "article": {"type": ["integer", "string", "null"], "description": "Article number; required when covered."},
            "search_query": {"type": ["string", "null"], "description": "Required when not_found and searches are left."},
        },
        "required": ["need", "label"]}}
    spec = {SEARCH: ("Search the GDPR again.", "The search query."),
            ASK: ("Ask the user for the one missing fact.", "The question to ask the user."),
            DECLINE: ("The GDPR articles cannot answer this.", "Short reason."),
            ANSWER: ("Answer from the covered articles.", None)}
    tools = []
    for name in allowed_tools(turn):
        description, arg_text = spec[name]
        props, required = {"parts": parts}, ["parts"]
        if arg_text:
            props[EXTRA_ARG[name]] = {"type": "string", "description": arg_text}
            required.append(EXTRA_ARG[name])
        tools.append({"type": "function", "function": {"name": name, "description": description,
                      "parameters": {"type": "object", "properties": props, "required": required}}})
    return tools


def tool_schemas(turn: int, version: str = "v3") -> list[dict]:
    if version == "v1":
        return _v1_schema(turn)
    spec = {SEARCH: ("Search the GDPR again.", "Text. The search query."),
            ASK: ("Ask the user for the one missing fact.", "Text. The question to ask the user."),
            DECLINE: ("The GDPR articles cannot answer this.", "Text. Short reason."),
            ANSWER: ("Answer from the covered articles.", None)}
    tools = []
    for name in allowed_tools(turn):
        description, arg_text = spec[name]
        props = form_properties(turn, version)
        if arg_text:
            props[EXTRA_ARG[name]] = _field(arg_text)
        tools.append({"type": "function", "function": {"name": name, "description": description, "parameters": {
            "type": "object", "properties": props, "additionalProperties": True}}})
    return tools
