"""Generation quality metrics using LLM-as-judge."""

import json
import re
from typing import Callable

from core.config import FROZEN_JUDGE_ROLE
from core.llm import LLMResult, call_llm
from pipelines.evaluation.judge_v2 import _json_objects

Judge = Callable[[list], LLMResult]  # messages -> reply

FAITHFULNESS_PROMPT = """You are an impartial judge evaluating whether an AI-generated answer is faithful to the provided context.

Faithfulness means the answer ONLY contains claims that are supported by the context. An answer that adds information not in the context is NOT faithful, even if that information is correct.

Context:
{context}

Answer:
{answer}

Rate the faithfulness of the answer on a scale of 1 to 5:
1 - Completely unfaithful, most claims are not in the context
2 - Mostly unfaithful, several unsupported claims
3 - Mixed, some claims supported, some not
4 - Mostly faithful, minor unsupported details
5 - Fully faithful, every claim is supported by the context

Respond with ONLY a JSON object: {{"score": <int>, "reason": "<brief explanation>"}}"""


CORRECTNESS_PROMPT = """You are an impartial judge evaluating whether an AI-generated answer is correct compared to a reference answer.

Correctness means the answer captures the same key information as the reference. It does not need to be word-for-word identical, but it should not miss important points or contain factual errors relative to the reference.

Reference answer:
{reference}

Generated answer:
{answer}

Rate the correctness of the answer on a scale of 1 to 5:
1 - Completely incorrect, misses all key points
2 - Mostly incorrect, captures very little
3 - Partially correct, misses significant points
4 - Mostly correct, minor omissions
5 - Fully correct, captures all key information

Respond with ONLY a JSON object: {{"score": <int>, "reason": "<brief explanation>"}}"""


def hosted_judge(messages: list[dict]) -> LLMResult:
    """The evaluation's judge role (Groq qwen, temperature 0)."""
    return call_llm(FROZEN_JUDGE_ROLE, messages, temperature=0)


def _call_judge(prompt: str, client: Judge = None) -> dict:
    res = (client or hosted_judge)([{"role": "user", "content": prompt}])

    raw = re.sub(r"<think>.*?</think>", "", res.text or "", flags=re.DOTALL)
    objects = list(_json_objects(raw))
    if not objects:
        raise json.JSONDecodeError("no JSON object in the judge reply", raw, 0)

    parsed = json.loads(objects[-1])
    score = int(parsed["score"])
    if score < 1 or score > 5:
        raise ValueError(f"Score out of range: {score}")

    return {"score": score, "reason": parsed.get("reason", "")}


def score_faithfulness(context: str, answer: str, client: Judge = None) -> dict:
    """Score how faithful the answer is to the retrieved context.

    Args:
        context: The retrieved documents concatenated.
        answer: The LLM-generated answer.
        client: Optional judge (for testing).

    Returns:
        Dict with 'score' (1-5) and 'reason'.
    """
    prompt = FAITHFULNESS_PROMPT.format(context=context, answer=answer)
    return _call_judge(prompt, client)


def score_correctness(reference: str, answer: str, client: Judge = None) -> dict:
    """Score how correct the answer is compared to the reference.

    Args:
        reference: The ground-truth reference answer.
        answer: The LLM-generated answer.
        client: Optional judge (for testing).

    Returns:
        Dict with 'score' (1-5) and 'reason'.
    """
    prompt = CORRECTNESS_PROMPT.format(reference=reference, answer=answer)
    return _call_judge(prompt, client)


def compute_generation_metrics(
    context: str, answer: str, reference: str, client: Judge = None
) -> dict:
    """Compute all generation metrics for a single query.

    Returns:
        Dict with 'faithfulness' and 'correctness', each containing 'score' and 'reason'.
    """
    return {
        "faithfulness": score_faithfulness(context, answer, client),
        "correctness": score_correctness(reference, answer, client),
    }