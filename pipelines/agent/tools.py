"""The agent's four tools (D11, D47). Every tool takes the coverage form `parts`.

The schema is deliberately lenient on types (`article` may arrive as text): the provider validates tool calls
against it and would reject the whole reply, while the code validator can repair and log it.
"""
from __future__ import annotations

SEARCH, ASK, DECLINE, ANSWER = "search", "ask_clarification", "decline", "answer"
LABELS_TURN1 = ("covered", "not_found", "user_must_say", "other_law")
LABELS_TURN2 = ("covered", "not_found", "other_law")  # D2: no second question
# Each tool's own text argument besides `parts`.
EXTRA_ARG = {SEARCH: "query", ASK: "question", DECLINE: "reason", ANSWER: None}


def allowed_tools(turn: int) -> tuple[str, ...]:
    """`search` is offered on every decision: the provider rejects a call to a tool that was not offered, and the
    validator could then not see the form. With no searches left the code forces the action the form implies."""
    names = [SEARCH, ASK, DECLINE, ANSWER]
    if turn == 2:
        names.remove(ASK)
    return tuple(names)


def allowed_labels(turn: int) -> tuple[str, ...]:
    return LABELS_TURN1 if turn == 1 else LABELS_TURN2


def tool_schemas(turn: int) -> list[dict]:
    parts = {"type": "array", "description": "The things a correct answer needs, one entry each.", "items": {
        "type": "object",
        "properties": {
            "need": {"type": "string", "description": "One thing a correct answer needs."},
            "label": {"type": "string", "enum": list(allowed_labels(turn))},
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
