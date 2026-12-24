import threading
import logging
from pipelines.evaluation.generation_metrics import score_faithfulness
from api.metrics import JUDGE_TRIGGER_COUNT, JUDGE_FAITHFULNESS, JUDGE_DIAGNOSIS, JUDGE_FAILURES

logger = logging.getLogger(__name__)

RERANKER_THRESHOLD = -0.5
FAITHFULNESS_THRESHOLD = 3


def _run_judge(context: str, answer: str):
    try:
        JUDGE_TRIGGER_COUNT.inc()

        result = score_faithfulness(context=context, answer=answer)
        score = result["score"]

        JUDGE_FAITHFULNESS.observe(score)

        if score >= FAITHFULNESS_THRESHOLD:
            JUDGE_DIAGNOSIS.labels(failure_type="retrieval").inc()
        else:
            JUDGE_DIAGNOSIS.labels(failure_type="llm").inc()

        logger.info(
            f"Feedback loop | faithfulness={score} | "
            f"diagnosis={'retrieval' if score >= FAITHFULNESS_THRESHOLD else 'llm'} | "
            f"reason={result.get('reason', '')}"
        )

    except Exception as e:
        JUDGE_FAILURES.inc()
        logger.error(f"Feedback loop failed: {type(e).__name__}: {e}")


def maybe_trigger_judge(reranker_score: float, context: str, answer: str):
    if reranker_score is not None and reranker_score < RERANKER_THRESHOLD:
        try:
            thread = threading.Thread(
                target=_run_judge,
                args=(context, answer),
                daemon=True,
            )
            thread.start()
        except Exception as e:  # e.g. no thread can be started: the answer still goes out
            JUDGE_FAILURES.inc()
            logger.error(f"Feedback loop could not start: {type(e).__name__}: {e}")