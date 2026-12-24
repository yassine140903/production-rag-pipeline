from prometheus_client import Counter, Histogram, Gauge

# ── Pillar 1: System Health ──────────────────────────────────

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status_code"],
)

REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Total HTTP request latency",
    ["endpoint"],
)

DEPENDENCY_UP = Gauge(
    "dependency_up",
    "Whether a dependency is reachable (1=up, 0=down)",
    ["service"],
)

# ── Pillar 2: Runtime Quality Signals ────────────────────────

STAGE_LATENCY = Histogram(
    "pipeline_stage_duration_seconds",
    "Per-stage latency within the query pipeline",
    ["stage"],
)

RETRIEVAL_TOP_SCORE = Histogram(
    "retrieval_top_score",
    "Top retrieval score after fusion",
)

RERANKER_TOP_SCORE = Histogram(
    "reranker_top_score",
    "Top reranker score",
)

ABSTENTION_COUNT = Counter(
    "abstention_total",
    "Total queries where the LLM abstained from answering",
)

# ── Pillar 3: Offline Quality Drift ─────────────────────────

EVAL_RECALL = Gauge("eval_recall_at_k", "Latest Recall@k from eval run")
EVAL_MRR = Gauge("eval_mrr", "Latest MRR from eval run")
EVAL_NDCG = Gauge("eval_ndcg_at_k", "Latest nDCG@k from eval run")
EVAL_FAITHFULNESS = Gauge("eval_faithfulness", "Latest faithfulness score")
EVAL_CORRECTNESS = Gauge("eval_correctness", "Latest correctness score")



JUDGE_TRIGGER_COUNT = Counter(
    "gdpr_judge_trigger_total",
    "Number of times the LLM judge was triggered by low reranker score",
)

JUDGE_FAITHFULNESS = Histogram(
    "gdpr_judge_faithfulness_score",
    "Faithfulness score from LLM judge on flagged queries",
    buckets=[1, 2, 3, 4, 5],
)

JUDGE_FAILURES = Counter(
    "gdpr_judge_failure_total",
    "Background judge calls that failed",
)

JUDGE_DIAGNOSIS = Counter(
    "gdpr_judge_diagnosis_total",
    "Failure diagnosis from feedback loop",
    ["failure_type"],
)

