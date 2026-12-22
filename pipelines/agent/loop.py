"""The agent loop (D1, D45, D47, D49): code searches first, then at most 3 decisions, so at most 2 more searches.

The loop takes its dependencies as arguments so it runs unchanged with mocks, a local decider or the hosted one:
  search       object with `ranked(query)` (whole reranked pool), `paragraphs(query, article)` (that article's paragraph
               chunks, best first) and `context(parents) -> str`
  decide_llm   (messages, tools) -> LLMResult
  write_llm    (messages) -> LLMResult
A daily limit or transport error raises out of `run_agent`; a rerun replays finished calls from the LLM cache.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import openai

from core.llm import LLMResult, Usage
from pipelines.agent.tools import ANSWER, ASK, DECLINE, SEARCH, tool_schemas
from pipelines.agent.validator import Check, validate
from pipelines.evaluation.v1_runner import turn2_question, v1_action, writer_messages
from pipelines.retrieval_v2.passages import map_to_paragraphs
from pipelines.router.router import format_passages

PROMPTS = {1: Path("prompts/agent_decider_v1.md"), 2: Path("prompts/agent_decider_v1_turn2.md")}
MAX_DECISIONS = 3
CHUNKS_PER_SEARCH = 5
MAX_PARENTS = 5
NO_NEW = "No new passages found."
PARTIAL_SENTENCE = "Not covered by the GDPR articles I found: {parts}."


def load_system_prompt(turn: int) -> str:
    return PROMPTS[turn].read_text(encoding="utf-8").strip()


def prompt_sha256(turn: int) -> str:
    """Of the text with LF line endings, so a Windows checkout does not change it."""
    return hashlib.sha256(PROMPTS[turn].read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def build_messages(turn: int, question: str, missing_info: str | None, shown: list, searches_left: int,
                   no_new: bool = False, searches: list[tuple[str, bool]] | None = None) -> list[dict]:
    """`searches` = every earlier query of this question, the code's first one included, with whether it found new
    passages (D50)."""
    user = f"Question:\n{question}\n\n"
    if turn == 2:
        user += f"You asked the user for more information. Their reply:\n{missing_info}\n\n"
    passages = format_passages([{"citation": r.citation, "text": r.text} for r in shown]) or "(none)"
    user += f"Passages:\n{passages}\n\n"
    if no_new:
        user += f"Your last search: {NO_NEW}\n\n"
    if searches:
        lines = "\n".join(f"- {query} ({'found new passages' if found else 'no new passages'})" for query, found in searches)
        user += f"Earlier searches:\n{lines}\n\n"
    user += f"Searches left: {searches_left}"
    return [{"role": "system", "content": load_system_prompt(turn)}, {"role": "user", "content": user}]


def _articles(chunks: list) -> list[int]:
    return list(dict.fromkeys(r.article_number for r in chunks))


def _new_chunks(search: Any, query: str, shown: list) -> list:
    """Paragraph chunks of this search that were not shown yet (D50 mapping)."""
    picked, _ = map_to_paragraphs(search.ranked(query), lambda article: search.paragraphs(query, article),
                                  {r.chunk_id for r in shown}, CHUNKS_PER_SEARCH)
    return picked


def _call_record(res: LLMResult) -> dict:
    u = res.usage
    return {"prompt_tokens": u.prompt_tokens, "completion_tokens": u.completion_tokens,
            "reasoning_tokens": u.reasoning_tokens, "total_tokens": u.total_tokens,
            "latency_s": round(res.latency_s, 3), "cache_hit": res.cache_hit, "model": res.model}


def _call(decide_llm: Callable, messages: list[dict], tools: list[dict]) -> LLMResult:
    """A provider that refuses a malformed tool call with a 400 is a model failure, not a crash."""
    try:
        return decide_llm(messages, tools)
    except openai.BadRequestError as e:
        if "tool" not in str(e).lower():
            raise
        return LLMResult(text=None, tool_calls=[], raw={}, usage=Usage(), latency_s=0.0, cache_hit=False,
                         provider="?", model="?", model_error=str(e)[:300])


def _retry_messages(messages: list[dict], res: LLMResult, errors: list[str]) -> list[dict]:
    shown = res.text or "; ".join(f"{t.name}({t.arguments_raw})" for t in res.tool_calls) or "(no reply)"
    return messages + [{"role": "assistant", "content": shown},
                       {"role": "user", "content": f"Your reply was not valid: {'; '.join(errors)}. "
                                                   "Make exactly one tool call."}]


def _forced_text(action: str, parts: list[dict]) -> str | None:
    """D49: a forced search uses the first not_found part's query; a forced question or decline uses the part's need."""
    def first(*labels):
        return next(p for p in parts if p["label"] in labels)
    if action == SEARCH:
        return first("not_found")["search_query"]
    if action == ASK:
        return first("user_must_say")["need"]
    if action == DECLINE:
        return next((p["need"] for label in ("other_law", "not_found") for p in parts if p["label"] == label), None)
    return None


@dataclass
class AgentResult:
    action: str                               # answer | ask_clarification | decline | invalid (the agent's choice)
    outcome: str                              # answer | clarify | decline | invalid (D8: a writer abstention = decline)
    text: str | None = None                   # question / decline reason / answer
    parts: list[dict] = field(default_factory=list)
    writer_articles: list[int] = field(default_factory=list)
    first_search_articles: list[int] = field(default_factory=list)
    shown_articles: list[int] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    writer: dict | None = None
    api_calls: int = 0                        # decider calls incl. the retry (writer not counted)
    retries: int = 0
    forced: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def run_agent(question: str, search: Any, decide_llm: Callable, write_llm: Callable, turn: int = 1,
              missing_info: str | None = None) -> AgentResult:
    if turn == 2 and not missing_info:
        raise ValueError("turn 2 needs missing_info")
    full_question = turn2_question(question, missing_info) if turn == 2 else question
    shown = _new_chunks(search, full_question, [])
    out = AgentResult(action="invalid", outcome="invalid", first_search_articles=_articles(shown))
    chunks_new, no_new = shown, False
    searches: list[tuple[str, bool]] = [(full_question, bool(shown))]  # the code's first search is listed too
    for n in range(1, MAX_DECISIONS + 1):
        left = MAX_DECISIONS - n
        messages = build_messages(turn, question, missing_info, shown, left, no_new, searches)
        tools = tool_schemas(turn)
        res = _call(decide_llm, messages, tools)
        calls = [_call_record(res)]
        check: Check = validate(res, turn, left, set(_articles(shown)))
        errors, repairs = [], list(check.repairs)
        status = "ok"
        if not check.ok:
            errors += check.errors
            if out.retries == 0 and not check.force_now:  # one retry per question
                out.retries = 1
                res = _call(decide_llm, _retry_messages(messages, res, check.errors), tools)
                calls.append(_call_record(res))
                check = validate(res, turn, left, set(_articles(shown)))
                repairs += check.repairs
                status = "retried"
                if not check.ok:
                    errors += check.errors
        out.api_calls += len(calls)
        if not check.form_ok:
            status, action, text = "invalid", "invalid", None
        elif check.ok:
            action, text = check.implied, check.text
        else:
            status, action = "forced", check.implied
            text = _forced_text(action, check.parts)
            out.forced += 1
        record = {"n": n, "searches_left": left, "form": check.parts, "tool": check.tool, "action": action,
                  "query": text if action == SEARCH else None, "text": text,
                  "new_articles": _articles(chunks_new), "new_chunk_ids": [r.chunk_id for r in chunks_new],
                  "shown_articles": _articles(shown),
                  "validator": {"status": status, "errors": errors, "repairs": repairs}, "calls": calls}
        out.decisions.append(record)
        out.parts = check.parts
        out.shown_articles = _articles(shown)
        if action == SEARCH:
            chunks_new = _new_chunks(search, text, shown)
            no_new = not chunks_new
            searches.append((text, not no_new))
            shown = shown + chunks_new
            continue
        out.action, out.text = action, text
        out.outcome = {ASK: "clarify", DECLINE: "decline", ANSWER: "answer"}.get(action, "invalid")
        if action == ANSWER:
            _write(out, full_question, search, shown, write_llm)
        return out
    raise AssertionError("unreachable: the last decision cannot search")


def _write(out: AgentResult, full_question: str, search: Any, shown: list, write_llm: Callable) -> None:
    """Full parent articles cited in the covered parts (max 5), the unchanged v1 writer prompt."""
    cited = list(dict.fromkeys(p["article"] for p in out.parts if p["label"] == "covered"))[:MAX_PARENTS]
    parents = []
    for article in cited:
        best = next(r for r in shown if r.article_number == article)
        parents.append((best.parent_id, 0.0, best))
    context = search.context(parents)
    messages = writer_messages(full_question, context)
    res = write_llm(messages)
    if res.text is None or not res.text.strip():
        raise RuntimeError(f"empty writer output ({res.model_error or res.finish_reason})")
    answer = res.text
    missing = [p["need"].rstrip(". ") for p in out.parts if p["label"] == "not_found"]
    if missing:
        answer += "\n\n" + PARTIAL_SENTENCE.format(parts="; ".join(missing))
    out.writer_articles = cited
    out.writer = {**_call_record(res), "context": context,
                  "prompt_hash": hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()[:16]}
    out.text, out.outcome = answer, v1_action(res.text)
