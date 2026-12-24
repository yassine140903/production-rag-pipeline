"""Serving one agent turn (D55). No web framework here; `api/agent.py` maps this to HTTP.

Stateless (D2): on the second turn the client sends the original question, the agent's question and the user's reply.
An invalid agent result is answered by Better retrieval (D38's serving fallback, D62), marked `fallback`. A Groq limit
is reported, not worked around: there is no local fallback for now. So is an unavailable search index.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from core import config as C
from core.llm import DailyLimitReached, TransportError, call_llm
from pipelines.agent import loop
from pipelines.agent.search import V2Search
from pipelines.evaluation.v1_runner import turn2_question, v1_action
from pipelines.query.errors import SEARCH_ERRORS, retry_after_s
from pipelines.retrieval_v2.assembly import build_v2

logger = logging.getLogger(__name__)

TRACE_DIR = Path("data/traces/agent")
FALLBACK_MODEL = C.get_role("writer").resolved_model()  # the fallback is Better retrieval (D62)
_NUMBER = r"\d{1,2}(?:\([0-9a-z]{1,2}\))*"
# "Article 6", "Art. 7(3)", "Articles 5, 6 and 17(1)"
_CITED_RE = re.compile(rf"\bArt(?:icles?\b|\.)\s*({_NUMBER}(?:\s*(?:,|and\b|or\b|&)\s*{_NUMBER})*)", re.I)
TYPES = {"answer": "answer", "clarify": "clarification", "decline": "decline"}


class Unavailable(RuntimeError):
    """The request cannot be served now (HTTP 503)."""

    def __init__(self, message: str, retry_after_s: int | None = None):
        super().__init__(message)
        self.retry_after_s = retry_after_s
        self.trace_id: str | None = None


def cited_articles(text: str, given: list[int] | None = None) -> list[int]:
    """Article numbers the answer names, in order of first mention. `given` = the writer's context: an article it was
    not given (a cross-reference inside another article's text) is not a citation. The writer does not always use the
    [Source: ...] form, so every mention counts."""
    found = []
    for group in _CITED_RE.findall(text):
        found += [int(n) for n in re.findall(r"\d+", re.sub(r"\([^)]*\)", "", group))]
    return [n for n in dict.fromkeys(found) if given is None or n in given]


def search_queries(first: str, result: loop.AgentResult) -> list[str]:
    """The code's first search, then each one the decider asked for (as recorded in the trace)."""
    return [first] + [d["query"] for d in result.decisions if d["query"] is not None]


def build_search() -> V2Search:
    """The frozen retrieval v2 (pipelines.retrieval_v2.assembly)."""
    return V2Search(build_v2())


def hosted_decider(messages: list[dict], tools: list[dict]):
    return call_llm("decider_hosted", messages, tools=tools)


def hosted_writer(messages: list[dict]):
    return call_llm("writer", messages)


class AgentService:
    """`fallback(question) -> answer text` is Better retrieval. The search is built on first use."""

    def __init__(self, fallback: Callable[[str], str], search_factory: Callable[[], Any] = build_search,
                 decide_llm: Callable = hosted_decider, write_llm: Callable = hosted_writer,
                 trace_dir: Path = TRACE_DIR):
        self.fallback, self.search_factory = fallback, search_factory
        self.decide_llm, self.write_llm, self.trace_dir = decide_llm, write_llm, trace_dir
        self._search: Any = None
        self._lock = threading.Lock()

    def search(self) -> Any:
        with self._lock:
            if self._search is None:
                self._search = self.search_factory()
            return self._search

    def run(self, question: str, asked: str | None = None, reply: str | None = None) -> dict:
        turn = 2 if reply is not None else 1
        trace: dict = {"trace_id": uuid.uuid4().hex, "ts": time.time(), "turn": turn,
                       "request": {"question": question, "asked": asked, "reply": reply},
                       "form_version": C.AGENT_FORM_VERSION,
                       "prompt_sha256": loop.prompt_sha256(turn, C.AGENT_FORM_VERSION)}
        start = time.perf_counter()
        try:
            response = self._serve(question, turn, asked, reply, trace)
            trace["response"] = response
            return response
        except DailyLimitReached as e:
            raise self._unavailable(trace, e, "The model provider's daily limit is reached.", retry_after_s(e)) from e
        except TransportError as e:
            message = ("The model provider's rate limit is reached." if e.status == 429
                       else "The model service is not responding.")
            raise self._unavailable(trace, e, message) from e
        except SEARCH_ERRORS as e:
            logger.error("the search index is unavailable: %s", e)
            raise self._unavailable(trace, e, "The search index is not available.") from e
        except Unavailable as e:
            trace["error"], e.trace_id = f"{e}", trace["trace_id"]
            raise
        except Exception as e:
            trace["error"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            trace["duration_s"] = round(time.perf_counter() - start, 3)
            self._save(trace)

    def _unavailable(self, trace: dict, cause: Exception, message: str, retry_after_s: int | None = None) -> Unavailable:
        if retry_after_s is not None:
            message += f" Try again in {retry_after_s} seconds."
        else:
            message += " Try again later."
        trace["error"] = f"{type(cause).__name__}: {cause}"
        out = Unavailable(message, retry_after_s)
        out.trace_id = trace["trace_id"]
        return out

    def _serve(self, question: str, turn: int, asked: str | None, reply: str | None, trace: dict) -> dict:
        try:
            search = self.search()
        except Exception as e:
            logger.exception("retrieval v2 could not be built")
            raise Unavailable("The retrieval service is not available.") from e
        full_question = turn2_question(question, f"{asked} {reply}") if turn == 2 else question
        result = None
        try:
            result = loop.run_agent(question, search, self.decide_llm, self.write_llm, turn=turn,
                                    missing_info=reply, asked=asked)
            trace["agent"] = result.to_dict()
        except (DailyLimitReached, TransportError):
            raise
        except RuntimeError as e:  # the writer returned nothing
            trace["agent_error"] = f"{type(e).__name__}: {e}"

        models = {"decider": None, "writer": None, "fallback": None}
        if result and result.decisions:
            models["decider"] = result.decisions[-1]["calls"][-1]["model"]
        if result and result.writer:
            models["writer"] = result.writer["model"]

        if result is None or result.outcome == "invalid":
            try:
                text = self.fallback(full_question)
            except Exception as e:
                logger.exception("the fallback failed")
                trace["fallback_error"] = f"{type(e).__name__}: {e}"
                raise Unavailable("The agent could not answer and the fallback failed. Try again later.") from e
            models["fallback"] = FALLBACK_MODEL
            kind, fallback, parts_not_found = TYPES[v1_action(text)], True, []
        else:
            text, kind, fallback = result.text, TYPES[result.outcome], False
            parts_not_found = result.parts_not_found
        given = None if fallback else result.writer_articles  # the fallback's context articles are not reported back
        return {"type": kind, "text": text, "cited_articles": cited_articles(text, given) if kind == "answer" else [],
                "parts_not_found": parts_not_found, "models": models,
                "searches": result.searches if result else 0, "fallback": fallback, "trace_id": trace["trace_id"],
                "search_queries": search_queries(full_question, result) if result else []}

    def _save(self, trace: dict) -> None:
        try:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
            path = self.trace_dir / f"{trace['trace_id']}.json"
            path.write_text(json.dumps(trace, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        except OSError:
            logger.exception("trace %s could not be saved", trace["trace_id"])
