"""The agent loop (D1, D45, D49, D51, D54): code searches first, then at most 3 decisions, so at most 2 more searches.

The loop takes its dependencies as arguments so it runs unchanged with mocks, a local decider or the hosted one:
  search       object with `ranked(query)` (whole reranked pool), `paragraphs(query, article)` (that article's paragraph
               chunks, best first), `system_b(query)` (System B's ranked parents) and `context(parents) -> str`
  decide_llm   (messages, tools) -> LLMResult
  write_llm    (messages) -> LLMResult
One retry per question. A reply still broken after it falls back to the last valid form of the question, read with
no searches left (`fallback_form`); with no earlier valid form the result is `invalid`.
A daily limit or transport error raises out of `run_agent`; a rerun replays finished calls from the LLM cache.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import openai

from core import config
from core.llm import LLMResult, Usage
from pipelines.agent.tools import ANSWER, ASK, DECLINE, SEARCH, tool_schemas
from pipelines.agent.validator import Check, action_text, implied_action, validate
from pipelines.evaluation.v1_runner import turn2_question, v1_action, writer_messages
from pipelines.retrieval_v2.passages import map_to_paragraphs
from pipelines.router.router import format_passages

PROMPTS = {1: Path("prompts/agent_decider_v3.md"), 2: Path("prompts/agent_decider_v3_turn2.md")}
PROMPTS_V1 = {1: Path("prompts/agent_decider_v1.md"), 2: Path("prompts/agent_decider_v1_turn2.md")}  # D58 rerun
MAX_DECISIONS = 3
CHUNKS_PER_SEARCH = 5
MAX_PARENTS = 5
NO_NEW = "No new passages found."
RETRY_MESSAGE = ("Your last reply could not be used: {error}. Reply with exactly one tool call that fixes this. "
                 "Do not write any text.")  # frozen 23 Dec 2026; the same for every row and both turns


_NAME_RE = re.compile(r"\b(?:General\s+Data\s+Protection\s+Regulation|GDPR)\b(?:['\u2019]s\b)?", re.I)


def clean_query(query: str) -> str:
    """D51: a follow-up query without the regulation's name, spaces tidied. Kept as is if nothing would be left."""
    out = " ".join(_NAME_RE.sub(" ", query).split())
    out = " ".join(out.replace("( )", " ").replace("()", " ").split())
    return out if re.search(r"\w", out) else query


def _prompt_path(turn: int, version: str) -> Path:
    return {"v3": PROMPTS, "v1": PROMPTS_V1}[version][turn]


def load_system_prompt(turn: int, version: str = "v3") -> str:
    return _prompt_path(turn, version).read_text(encoding="utf-8").strip()


def prompt_sha256(turn: int, version: str = "v3") -> str:
    """Of the text with LF line endings, so a Windows checkout does not change it."""
    return hashlib.sha256(_prompt_path(turn, version).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def build_messages(turn: int, question: str, missing_info: str | None, shown: list, searches_left: int,
                   no_new: bool = False, searches: list[tuple[str, bool]] | None = None,
                   asked: str | None = None, version: str = "v3") -> list[dict]:
    """`searches` = every earlier query of this question, the code's first one included, with whether it found new
    passages (D50). `asked` = on turn 2, the question the agent asked (the endpoint has it; eval rows do not)."""
    user = f"Question:\n{question}\n\n"
    if turn == 2:
        if asked:
            user += f"You asked the user: {asked}\nTheir reply:\n{missing_info}\n\n"
        else:
            user += f"You asked the user for more information. Their reply:\n{missing_info}\n\n"
    passages = format_passages([{"citation": r.citation, "text": r.text} for r in shown]) or "(none)"
    user += f"Passages:\n{passages}\n\n"
    if no_new:
        user += f"Your last search: {NO_NEW}\n\n"
    if searches:
        lines = "\n".join(f"- {query} ({'found new passages' if found else 'no new passages'})" for query, found in searches)
        user += f"Earlier searches:\n{lines}\n\n"
    user += f"Searches left: {searches_left}"
    return [{"role": "system", "content": load_system_prompt(turn, version)}, {"role": "user", "content": user}]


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
            "latency_s": round(res.latency_s, 3), "cache_hit": res.cache_hit, "model": res.model,
            "finish_reason": res.finish_reason}


def _call(decide_llm: Callable, messages: list[dict], tools: list[dict]) -> LLMResult:
    """A provider that refuses a malformed tool call with a 400 is a model failure, not a crash."""
    try:
        return decide_llm(messages, tools)
    except openai.BadRequestError as e:
        if "tool" not in str(e).lower():
            raise
        return LLMResult(text=None, tool_calls=[], raw={}, usage=Usage(), latency_s=0.0, cache_hit=False,
                         provider="?", model="?", model_error=str(e)[:300])


def _retry_messages(messages: list[dict], reason: str) -> list[dict]:
    """The same input plus one message. The refused reply is not shown back: the local model copied it as text."""
    return messages + [{"role": "user", "content": RETRY_MESSAGE.format(error=reason)}]


def _reply(res: LLMResult, check: Check) -> dict:
    """The raw form of one reply, rejected ones included."""
    args = [t.arguments if t.arguments is not None else t.arguments_raw for t in res.tool_calls]
    return {"tool": check.tool, "args": args[0] if len(args) == 1 else (args or res.text), "errors": check.errors,
            "repairs": check.repairs, "format_error": check.format_error}


@dataclass
class AgentResult:
    action: str                               # answer | ask_clarification | decline | invalid (the agent's choice)
    outcome: str                              # answer | clarify | decline | invalid (D8: a writer abstention = decline)
    text: str | None = None                   # question / decline reason / answer
    parts: list[dict] = field(default_factory=list)
    missing_fact: str | None = None
    parts_not_found: list[str] = field(default_factory=list)  # D56: reported beside the answer, not inside it
    fallback_form: bool = False
    searches: int = 0                         # searches run, the code's first one included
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
              missing_info: str | None = None, asked: str | None = None, version: str | None = None) -> AgentResult:
    """`version` = prompt and form; None = the frozen one (D59)."""
    version = version or config.AGENT_FORM_VERSION
    if turn == 2 and not missing_info:
        raise ValueError("turn 2 needs missing_info")
    full_question = question
    if turn == 2:
        full_question = turn2_question(question, f"{asked} {missing_info}" if asked else missing_info)
    shown = _new_chunks(search, full_question, [])
    out = AgentResult(action="invalid", outcome="invalid", first_search_articles=_articles(shown))
    chunks_new, no_new = shown, False
    searches: list[tuple[str, bool]] = [(full_question, bool(shown))]  # the code's first search is listed too
    last_valid: Check | None = None
    for n in range(1, MAX_DECISIONS + 1):
        left = MAX_DECISIONS - n
        messages = build_messages(turn, question, missing_info, shown, left, no_new, searches, asked, version)
        tools = tool_schemas(turn, version)
        res = _call(decide_llm, messages, tools)
        calls = [_call_record(res)]
        check = validate(res, turn, left, shown, lenient=out.retries > 0, version=version)
        replies = [_reply(res, check)]
        status = "ok"
        if check.form_ok:
            last_valid = check
        if not check.ok and out.retries == 0 and not check.force_now:  # one retry per question
            out.retries = 1
            res = _call(decide_llm, _retry_messages(messages, check.reason), tools)
            calls.append(_call_record(res))
            check = validate(res, turn, left, shown, lenient=True, version=version)
            replies.append(_reply(res, check))
            status = "retried"
            if check.form_ok:
                last_valid = check
        errors = [e for x in replies for e in x["errors"]]
        repairs = [r for x in replies for r in x["repairs"]]
        out.api_calls += len(calls)
        form = check
        if check.form_ok and check.ok:
            action, text = check.implied, check.text
        elif check.form_ok:
            status, action = "forced", check.implied
            text = action_text(action, check.parts, check.missing_fact)
            out.forced += 1
        elif last_valid is not None:
            status, form, out.fallback_form = "fallback_form", last_valid, True
            action = implied_action(form.parts, 0, form.missing_fact)
            text = action_text(action, form.parts, form.missing_fact)
        else:
            status, action, text = "invalid", "invalid", None
        query = clean_query(text) if action == SEARCH else None
        record = {"n": n, "searches_left": left, "form": form.parts, "missing_fact": form.missing_fact,
                  "replies": replies, "tool": check.tool, "action": action, "query": query,
                  "raw_query": text if action == SEARCH else None, "text": text,
                  "new_articles": _articles(chunks_new), "new_chunk_ids": [r.chunk_id for r in chunks_new],
                  "shown_articles": _articles(shown),
                  "validator": {"status": status, "errors": errors, "repairs": repairs}, "calls": calls}
        out.decisions.append(record)
        out.parts, out.missing_fact = form.parts, form.missing_fact
        out.parts_not_found = [p["need"] for p in form.parts if p["label"] == "not_found"]
        out.shown_articles, out.searches = _articles(shown), len(searches)
        if action == SEARCH:
            chunks_new = _new_chunks(search, query, shown)
            no_new = not chunks_new
            searches.append((query, not no_new))
            shown = shown + chunks_new
            continue
        out.action, out.text = action, text
        out.outcome = {ASK: "clarify", DECLINE: "decline", ANSWER: "answer"}.get(action, "invalid")
        if action == ANSWER:
            _write(out, full_question, search, shown, write_llm)
        return out
    raise AssertionError("unreachable: the last decision cannot search")


def _write(out: AgentResult, full_question: str, search: Any, shown: list, write_llm: Callable) -> None:
    """D51: full parent articles, the covered ones first, then System B's article ranking for the same input, max 5.
    The v1 writer prompt is unchanged, and the answer is the writer's text as is (D56)."""
    parents, cited = [], []
    for article in dict.fromkeys(p["article"] for p in out.parts if p["label"] == "covered"):
        best = next(r for r in shown if r.article_number == article)
        parents.append((best.parent_id, 0.0, best))
        cited.append(article)
    for parent in search.system_b(full_question):
        if parent[2].article_number not in cited:
            parents.append(parent)
            cited.append(parent[2].article_number)
    parents, cited = parents[:MAX_PARENTS], cited[:MAX_PARENTS]
    context = search.context(parents)
    messages = writer_messages(full_question, context)
    res = write_llm(messages)
    if res.text is None or not res.text.strip():
        raise RuntimeError(f"empty writer output ({res.model_error or res.finish_reason})")
    out.writer_articles = cited
    out.writer = {**_call_record(res), "context": context,
                  "prompt_hash": hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()[:16]}
    out.text, out.outcome = res.text, v1_action(res.text)
