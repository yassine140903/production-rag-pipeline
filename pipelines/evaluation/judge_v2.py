"""Judge harness v2 (M3a, D28): ONE call returns a faithfulness score and one verdict per key fact; the
code derives correctness (any `contradicted` -> 1, else 1 + 4 x present/total, rounded half up). Same prompt
and same parser for both candidates (Groq qwen/qwen3.8-27b = role `judge_groq`, Gemma 4 31B via the Gemini API =
role `judge_gemini`). Every call goes through core.llm (cache on).

* `parse_judge_output(text, n_facts)` strips <thought>/<think> blocks and code fences, takes the LAST balanced
  JSON object that validates: faithfulness score an integer 1-5 and exactly one verdict per fact_no 1..n_facts. A failure is returned, never scored.
* One repair retry (the bad reply is shown back, asking for the JSON only; that call is not cached).
  If it fails too the row is `parse_failed`. Row results are not cached, only successful raw LLM replies.
* `attempts` = real HTTP attempts for the row (core.llm.request_count delta): 503s/429s are retried with
  exponential backoff inside core.llm (Gemma gets 10 tries, ~5 min of backoff).
* A daily limit (DailyLimitReached) or a transport failure after the retries stops the batch cleanly and
  reports how many rows finished; nothing is retried in a loop here.
* Each result records provider, model and serving_host.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from core import llm, serving
from core.config import get_role
from core.llm import DailyLimitReached, TransportError, call_llm

PROMPT_PATH = Path("prompts/judge_v2.md")
JUDGE_ROLES = ("judge_groq", "judge_gemini")
ROLE_MAX_TRIES = {"judge_gemini": 10, "judge_groq": 3}  # Gemma free tier: ~2 of 3 attempts return 503 (capacity), see M3a smoke
VERDICTS = ("present", "missing_or_wrong", "contradicted")
_BLOCK_RE = re.compile(r"<(thought|think|thinking)>.*?</\1>", re.S | re.I)
_FENCE_RE = re.compile(r"```(?:json)?", re.I)

REPAIR_INSTRUCTION = ("Your reply could not be read as the required JSON. Reply again with ONE JSON object only, exactly "
                      '{"faithfulness": {"reason": "...", "score": <1-5>}, "key_facts": [{"fact_no": 1, "reason": "...", '
                      '"verdict": "present|missing_or_wrong|contradicted"}, ...]} with one entry for every numbered key fact, '
                      "and nothing else.")


def load_prompt(path: str | Path = PROMPT_PATH) -> tuple[str, str]:
    """(system template, user template) from the markdown file."""
    text = Path(path).read_text(encoding="utf-8")
    parts = re.split(r"^## (SYSTEM|USER)\s*$", text, flags=re.M)
    sections = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    if "SYSTEM" not in sections or "USER" not in sections:
        raise ValueError(f"{path}: needs '## SYSTEM' and '## USER' sections")
    return sections["SYSTEM"], sections["USER"]


def build_messages(question: str, context: str, key_facts: list[str], answer: str,
                   prompt_path: str | Path = PROMPT_PATH) -> list[dict]:
    system, user = load_prompt(prompt_path)
    facts = "\n".join(f"{i}. {f}" for i, f in enumerate(key_facts, 1)) or "(none)"
    for k, v in (("{{question}}", question), ("{{context}}", context), ("{{key_facts}}", facts), ("{{answer}}", answer)):
        user = user.replace(k, v)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _json_objects(text: str) -> Iterable[str]:
    """Every balanced top-level {...} substring of `text` (string-aware), in order."""
    depth, start, in_str, esc = 0, None, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"' and depth > 0:
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                yield text[start:i + 1]
                start = None


def derive_correctness(verdicts: list[str]) -> dict:
    """Correctness 1-5 from per-fact verdicts: any `contradicted` -> 1, else 1 + 4 x present/total rounded half up."""
    total = len(verdicts)
    present = sum(v == "present" for v in verdicts)
    if total == 0:
        raise ValueError("no key facts")
    score = 1 if "contradicted" in verdicts else int(1 + 4 * present / total + 0.5)
    return {"score": score, "present": present, "total": total, "contradicted": "contradicted" in verdicts}


def _validate(obj: Any, n_facts: int) -> dict | str:
    if not isinstance(obj, dict):
        return "not a JSON object"
    f = obj.get("faithfulness")
    if not isinstance(f, dict):
        return "missing or malformed 'faithfulness'"
    score = f.get("score")
    if isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
        return f"'faithfulness.score' must be an integer 1-5, got {score!r}"
    facts = obj.get("key_facts")
    if not isinstance(facts, list):
        return "missing or malformed 'key_facts'"
    by_no: dict[int, dict] = {}
    for item in facts:
        if not isinstance(item, dict):
            return "a key_facts entry is not an object"
        no, verdict = item.get("fact_no"), item.get("verdict")
        if isinstance(no, bool) or not isinstance(no, int):
            return f"fact_no must be an integer, got {no!r}"
        if verdict not in VERDICTS:
            return f"fact {no}: verdict must be one of {', '.join(VERDICTS)}, got {verdict!r}"
        if no in by_no:
            return f"fact_no {no} appears twice"
        by_no[no] = {"fact_no": no, "reason": str(item.get("reason", "")), "verdict": verdict}
    if sorted(by_no) != list(range(1, n_facts + 1)):
        return f"expected exactly fact_no 1..{n_facts}, got {sorted(by_no)}"
    verdicts = [by_no[i]["verdict"] for i in range(1, n_facts + 1)]
    return {"faithfulness": {"reason": str(f.get("reason", "")), "score": score},
            "key_facts": [by_no[i] for i in range(1, n_facts + 1)], "correctness": derive_correctness(verdicts)}


def parse_judge_output(text: str | None, n_facts: int) -> tuple[dict | None, str | None]:
    """(result, None) or (None, error). The last JSON object that validates wins. `result` has the
    faithfulness score, the raw per-fact verdicts and the derived correctness."""
    if text is None or not text.strip():
        return None, "empty reply"
    if n_facts < 1:
        return None, "no key facts to judge"
    cleaned = _FENCE_RE.sub("", _BLOCK_RE.sub("", text))
    last_err = "no JSON object found"
    result = None
    for chunk in _json_objects(cleaned):
        try:
            v = _validate(json.loads(chunk), n_facts)
        except json.JSONDecodeError as e:
            last_err = f"invalid JSON: {e.msg}"
            continue
        if isinstance(v, dict):
            result = v
        else:
            last_err = v
    return (result, None) if result else (None, last_err)


@dataclass
class JudgeResult:
    role: str
    status: str                      # "ok" | "parse_failed"
    scores: dict | None
    error: str | None
    repaired: bool
    attempts: int                    # real HTTP attempts for this row (0 = cache hit)
    cache_hit: bool
    model: str | None
    provider: str | None
    serving_host: dict | None
    usage: dict | None
    latency_s: float
    wall_s: float                    # wall time of the whole row incl. backoff waits and the repair call
    raw_text: str | None = None
    raw_text_repair: str | None = None


def _serving_host(role: str) -> dict:
    return serving.serving_record(get_role(role).resolved_base_url(), probe_ollama=False)["serving_host"]


def judge_row(role: str, question: str, context: str, key_facts: list[str], answer: str,
              prompt_path: str | Path = PROMPT_PATH) -> JudgeResult:
    """Judge one answer. Raises DailyLimitReached / TransportError (use `judge_batch` to stop cleanly)."""
    messages = build_messages(question, context, key_facts, answer, prompt_path)
    max_tries = ROLE_MAX_TRIES.get(role, 3)
    before = llm.request_count
    t_row = time.perf_counter()
    res = call_llm(role, messages, temperature=0, max_tries=max_tries)
    scores, err = parse_judge_output(res.text, len(key_facts))
    repaired, raw2, latency, usage = False, None, res.latency_s, res.usage.to_dict()
    if scores is None:
        repair_msgs = messages + [{"role": "assistant", "content": res.text or ""},
                                  {"role": "user", "content": REPAIR_INSTRUCTION}]
        res2 = call_llm(role, repair_msgs, temperature=0, max_tries=max_tries, bypass_cache=True)
        raw2, latency = res2.text, latency + res2.latency_s
        scores, err2 = parse_judge_output(res2.text, len(key_facts))
        if scores is not None:
            repaired, err = True, None
        else:
            err = f"{err}; repair: {err2}"
    return JudgeResult(role=role, status="ok" if scores else "parse_failed", scores=scores, error=err,
                       repaired=repaired, attempts=llm.request_count - before, cache_hit=res.cache_hit,
                       model=res.model, provider=res.provider, serving_host=_serving_host(role), usage=usage,
                       latency_s=round(latency, 3), wall_s=round(time.perf_counter() - t_row, 3), raw_text=res.text, raw_text_repair=raw2)


@dataclass
class BatchOutcome:
    results: list[tuple[Any, JudgeResult]] = field(default_factory=list)
    stopped: str | None = None       # reason, or None when every row was processed

    @property
    def finished(self) -> int:
        return len(self.results)


def judge_batch(role: str, rows: list[dict], prompt_path: str | Path = PROMPT_PATH) -> BatchOutcome:
    """rows: dicts with key, question, context, key_facts, answer. Stops at the first daily limit or
    transport failure and says how many rows finished."""
    out = BatchOutcome()
    for row in rows:
        try:
            r = judge_row(role, row["question"], row["context"], row["key_facts"], row["answer"], prompt_path)
        except DailyLimitReached as e:
            out.stopped = f"daily limit reached ({e}); {out.finished}/{len(rows)} rows finished"
            break
        except TransportError as e:
            out.stopped = f"transport failure ({e}); {out.finished}/{len(rows)} rows finished"
            break
        out.results.append((row.get("key"), r))
    return out
