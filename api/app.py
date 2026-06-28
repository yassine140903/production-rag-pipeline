import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from prometheus_client import make_asgi_app
from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from core.embedder import Embedder
from pipelines.query.pipeline import QueryPipeline
from api.metrics import (
    REQUEST_COUNT,
    REQUEST_LATENCY,
    DEPENDENCY_UP,
    STAGE_LATENCY,
    RETRIEVAL_TOP_SCORE,
    RERANKER_TOP_SCORE,
    ABSTENTION_COUNT,
)
from api.eval_runner import run_eval_and_update_metrics




# ── Request / Response schemas ───────────────────────────────

class QueryRequest(BaseModel):
    question: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[dict]


# ── App setup ────────────────────────────────────────────────

app = FastAPI(title="GDPR RAG API")

# Mount Prometheus /metrics endpoint
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

# Initialize pipeline dependencies
qdrant = QdrantClient(host="localhost", port=6333)
es = Elasticsearch("http://localhost:9201")
embedder = Embedder()
pipeline = QueryPipeline(qdrant_client=qdrant, es_client=es, embedder=embedder)


# ── Health check ─────────────────────────────────────────────

@app.get("/health")
def health():
    checks = {}

    try:
        qdrant.get_collections()
        checks["qdrant"] = "up"
        DEPENDENCY_UP.labels(service="qdrant").set(1)
    except Exception:
        checks["qdrant"] = "down"
        DEPENDENCY_UP.labels(service="qdrant").set(0)

    try:
        es.ping()
        checks["elasticsearch"] = "up"
        DEPENDENCY_UP.labels(service="elasticsearch").set(1)
    except Exception:
        checks["elasticsearch"] = "down"
        DEPENDENCY_UP.labels(service="elasticsearch").set(0)

    status = "healthy" if all(v == "up" for v in checks.values()) else "degraded"
    return {"status": status, "dependencies": checks}


# ── Query endpoint ───────────────────────────────────────────

@app.post("/query")
def query(req: QueryRequest):
    start = time.perf_counter()

    try:
        result = pipeline.run(req.question)

        for stage, duration in result["timings"].items():
            STAGE_LATENCY.labels(stage=stage).observe(duration)

        if result["top_fusion_score"]:
            RETRIEVAL_TOP_SCORE.observe(result["top_fusion_score"])
        if result["top_reranker_score"]:
            RERANKER_TOP_SCORE.observe(result["top_reranker_score"])

        if "I cannot answer this based on the available context" in result["answer"]:
            ABSTENTION_COUNT.inc()

        total_latency = time.perf_counter() - start
        REQUEST_LATENCY.labels(endpoint="/query").observe(total_latency)
        REQUEST_COUNT.labels(method="POST", endpoint="/query", status_code=200).inc()

        return QueryResponse(answer=result["answer"], sources=result["sources"])

    except Exception as e:
        total_latency = time.perf_counter() - start
        REQUEST_LATENCY.labels(endpoint="/query").observe(total_latency)
        REQUEST_COUNT.labels(method="POST", endpoint="/query", status_code=500).inc()

        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/eval/run")
def trigger_eval():
    result = run_eval_and_update_metrics()
    return {
        "status": "complete",
        "num_samples": result.num_samples,
        "retrieval": result.aggregate_retrieval,
        "generation": result.aggregate_generation,
        "duration_seconds": result.duration_seconds,
    }