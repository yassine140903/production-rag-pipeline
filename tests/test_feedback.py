from unittest.mock import patch, MagicMock
from api.feedback import maybe_trigger_judge, _run_judge, RERANKER_THRESHOLD


def test_judge_not_triggered_above_threshold():
    with patch("api.feedback._run_judge") as mock_judge:
        maybe_trigger_judge(reranker_score=2.0, context="ctx", answer="ans")
        mock_judge.assert_not_called()


def test_judge_triggered_below_threshold():
    with patch("api.feedback.threading") as mock_threading:
        maybe_trigger_judge(reranker_score=-1.0, context="ctx", answer="ans")
        mock_threading.Thread.assert_called_once()
        mock_threading.Thread.return_value.start.assert_called_once()


@patch("api.feedback.JUDGE_DIAGNOSIS")
@patch("api.feedback.JUDGE_FAITHFULNESS")
@patch("api.feedback.JUDGE_TRIGGER_COUNT")
@patch("api.feedback.score_faithfulness")
def test_low_faithfulness_diagnosed_as_llm(mock_score, mock_count, mock_hist, mock_diag):
    mock_score.return_value = {"score": 2, "reason": "hallucinated"}

    _run_judge(context="some context", answer="bad answer")

    mock_count.inc.assert_called_once()
    mock_hist.observe.assert_called_once_with(2)
    mock_diag.labels.assert_called_once_with(failure_type="llm")


@patch("api.feedback.JUDGE_DIAGNOSIS")
@patch("api.feedback.JUDGE_FAITHFULNESS")
@patch("api.feedback.JUDGE_TRIGGER_COUNT")
@patch("api.feedback.score_faithfulness")
def test_high_faithfulness_diagnosed_as_retrieval(mock_score, mock_count, mock_hist, mock_diag):
    mock_score.return_value = {"score": 4, "reason": "faithful but wrong context"}

    _run_judge(context="some context", answer="bad answer")

    mock_diag.labels.assert_called_once_with(failure_type="retrieval")


@patch("api.feedback.score_faithfulness")
@patch("api.feedback.JUDGE_TRIGGER_COUNT")
def test_judge_error_does_not_crash(mock_count, mock_score):
    mock_score.side_effect = Exception("API limit reached")

    _run_judge(context="ctx", answer="ans")

    # Should not raise, just log the error


def test_a_failed_judge_call_is_counted():
    from api.metrics import JUDGE_FAILURES
    before = JUDGE_FAILURES._value.get()
    with patch("api.feedback.score_faithfulness", side_effect=RuntimeError("daily limit")):
        _run_judge(context="ctx", answer="ans")
    assert JUDGE_FAILURES._value.get() == before + 1


def test_a_judge_that_cannot_start_does_not_raise():
    with patch("api.feedback.threading.Thread", side_effect=RuntimeError("no thread")):
        maybe_trigger_judge(reranker_score=-1.0, context="ctx", answer="ans")
