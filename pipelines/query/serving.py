"""Which system `POST /query` serves (D62): a startup setting."""
from __future__ import annotations

QUERY_SYSTEM_ENV = "QUERY_SYSTEM"
BETTER_RETRIEVAL = "better_retrieval"
BASELINE = "baseline"
SYSTEMS = (BETTER_RETRIEVAL, BASELINE)


def served_system(value: str | None) -> str:
    """Unset or empty = Better retrieval. Anything else unknown stops startup."""
    name = (value or "").strip() or BETTER_RETRIEVAL
    if name not in SYSTEMS:
        raise ValueError(f"{QUERY_SYSTEM_ENV}={value!r} is not a known system. Use one of: {', '.join(SYSTEMS)}.")
    return name
