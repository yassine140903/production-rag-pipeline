"""Tests for generation metrics (LLM-as-judge)."""

import json
import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from pipelines.evaluation.generation_metrics import (
    score_faithfulness,
    score_correctness,
    compute_generation_metrics,
    _call_judge,
)



def _mock_client(response_content):
    """A judge (messages -> reply) that returns a fixed text."""
    return MagicMock(return_value=SimpleNamespace(text=response_content))


class TestCallJudge:
    def test_parses_clean_json(self):
        client = _mock_client('{"score": 4, "reason": "Mostly faithful."}')
        result = _call_judge("test prompt", client)
        assert result["score"] == 4
        assert result["reason"] == "Mostly faithful."

    def test_parses_markdown_wrapped_json(self):
        client = _mock_client('```json\n{"score": 5, "reason": "Perfect."}\n```')
        result = _call_judge("test prompt", client)
        assert result["score"] == 5

    def test_rejects_score_out_of_range(self):
        client = _mock_client('{"score": 7, "reason": "Too high."}')
        with pytest.raises(ValueError, match="Score out of range"):
            _call_judge("test prompt", client)

    def test_rejects_invalid_json(self):
        client = _mock_client("This is not JSON at all.")
        with pytest.raises(json.JSONDecodeError):
            _call_judge("test prompt", client)


    def test_reads_the_json_after_reasoning(self):
        client = _mock_client('<think>{"score": 1}</think> Here: {"score": 4, "reason": "ok"}')
        assert _call_judge("test prompt", client)["score"] == 4

    def test_the_default_judge_is_the_evaluations(self):
        with patch("pipelines.evaluation.generation_metrics.call_llm",
                   return_value=SimpleNamespace(text='{"score": 3}')) as llm:
            _call_judge("test prompt")
        llm.assert_called_once_with("judge_groq", [{"role": "user", "content": "test prompt"}], temperature=0)


class TestScoreFaithfulness:
    def test_returns_score_and_reason(self):
        client = _mock_client('{"score": 5, "reason": "All claims supported."}')
        result = score_faithfulness(
            context="Article 17 grants the right to erasure.",
            answer="Article 17 allows individuals to request data deletion.",
            client=client,
        )
        assert result["score"] == 5
        assert "supported" in result["reason"]

    def test_prompt_contains_context_and_answer(self):
        client = _mock_client('{"score": 3, "reason": "Mixed."}')
        score_faithfulness(
            context="MY_CONTEXT",
            answer="MY_ANSWER",
            client=client,
        )
        call_args = client.call_args
        prompt = call_args[0][0][0]["content"]
        assert "MY_CONTEXT" in prompt
        assert "MY_ANSWER" in prompt


class TestScoreCorrectness:
    def test_returns_score_and_reason(self):
        client = _mock_client('{"score": 4, "reason": "Minor omission."}')
        result = score_correctness(
            reference="The DPO must be independent.",
            answer="The Data Protection Officer should operate independently.",
            client=client,
        )
        assert result["score"] == 4

    def test_prompt_contains_reference_and_answer(self):
        client = _mock_client('{"score": 5, "reason": "Correct."}')
        score_correctness(
            reference="MY_REFERENCE",
            answer="MY_ANSWER",
            client=client,
        )
        call_args = client.call_args
        prompt = call_args[0][0][0]["content"]
        assert "MY_REFERENCE" in prompt
        assert "MY_ANSWER" in prompt


class TestComputeGenerationMetrics:
    def test_returns_both_metrics(self):
        client = _mock_client('{"score": 4, "reason": "Good."}')
        result = compute_generation_metrics(
            context="Some context.",
            answer="Some answer.",
            reference="Some reference.",
            client=client,
        )
        assert "faithfulness" in result
        assert "correctness" in result
        assert result["faithfulness"]["score"] == 4
        assert result["correctness"]["score"] == 4



    