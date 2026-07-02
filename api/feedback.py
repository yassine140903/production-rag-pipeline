import threading
import logging
from pipelines.evaluation.generation_metrics import score_faithfulness
from api.metrics import JUDGE_TRIGGER_COUNT, JUDGE_FAITHFULNESS, JUDGE_DIAGNOSIS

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
        logger.error(f"Feedback loop failed: {e}")


def maybe_trigger_judge(reranker_score: float, context: str, answer: str):
    if reranker_score is not None and reranker_score < RERANKER_THRESHOLD:
        thread = threading.Thread(
            target=_run_judge,
            args=(context, answer),
            daemon=True,
        )
        thread.start()