import os
import time
from dotenv import load_dotenv

load_dotenv()

from contextlib import asynccontextmanager
from api.agent import agent_router
from api.feedback import maybe_trigger_judge
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from prometheus_client import make_asgi_app
from core.embedder import Embedder
from core.qdrant_store import QdrantStore
from core.es_store import ESStore
from pipelines.query.pipeline import QueryPipeline
from pipelines.ingestion.pipeline import run_ingestion
from pipelines.agent.serve import AgentService
from api.eval_runner import run_eval_and_update_metrics
from api.metrics import (
    REQUEST_COUNT,
    REQUEST_LATENCY,
    DEPENDENCY_UP,
    STAGE_LATENCY,
    RETRIEVAL_TOP_SCORE,
    RERANKER_TOP_SCORE,
    ABSTENTION_COUNT,
)

GDPR_HTML_PATH = "data/Official_Journal_L_119_2016.html"


# ── Request / Response schemas ───────────────────────────────

class QueryRequest(BaseModel):
    question: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[dict]


# ── Shared dependencies ─────────────────────────────────────

qdrant_store = QdrantStore()
es_store = ESStore()
embedder = Embedder()
pipeline = QueryPipeline(
    qdrant_client=qdrant_store.client,
    es_client=es_store.client,
    embedder=embedder,
)


# ── Lifespan (startup / shutdown) ────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        count = qdrant_store.count()
    except Exception:
        count = 0

    if count == 0:
        print("Empty index detected — running ingestion...")
        run_ingestion(GDPR_HTML_PATH)
        print("Ingestion complete.")
    else:
        print(f"Index already populated ({count} vectors). Skipping ingestion.")
    yield


# ── App setup ────────────────────────────────────────────────

app = FastAPI(title="GDPR RAG API", lifespan=lifespan)
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

# POST /agent/query (v2). Its fallback is v1's answer (D38); /query below is unchanged.
agent_service = AgentService(fallback=lambda question: pipeline.run(question)["answer"])
app.include_router(agent_router(agent_service))


# ── Health check ─────────────────────────────────────────────

@app.get("/health")
def health():
    checks = {}

    try:
        qdrant_store.client.get_collections()
        checks["qdrant"] = "up"
        DEPENDENCY_UP.labels(service="qdrant").set(1)
    except Exception:
        checks["qdrant"] = "down"
        DEPENDENCY_UP.labels(service="qdrant").set(0)

    try:
        es_store.client.ping()
        checks["elasticsearch"] = "up"
        DEPENDENCY_UP.labels(service="elasticsearch").set(1)
    except Exception:
        checks["elasticsearch"] = "down"
        DEPENDENCY_UP.labels(service="elasticsearch").set(0)

    status = "healthy" if all(v == "up" for v in checks.values()) else "degraded"
    return {"status": status, "dependencies": checks}


# ── Query endpoint ───────────────────────────────────────────

@app.post("/query", response_model=QueryResponse)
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

        maybe_trigger_judge(
            reranker_score=result.get("top_reranker_score"),
            context=result.get("context", ""),
            answer=result["answer"],
        )

        total_latency = time.perf_counter() - start
        REQUEST_LATENCY.labels(endpoint="/query").observe(total_latency)
        REQUEST_COUNT.labels(method="POST", endpoint="/query", status_code=200).inc()

        return QueryResponse(answer=result["answer"], sources=result["sources"])

    except Exception as e:
        total_latency = time.perf_counter() - start
        REQUEST_LATENCY.labels(endpoint="/query").observe(total_latency)
        REQUEST_COUNT.labels(method="POST", endpoint="/query", status_code=500).inc()

        return JSONResponse(status_code=500, content={"error": str(e)})


# ── Eval trigger ─────────────────────────────────────────────

@app.post("/eval/run")
def trigger_eval():
    result = run_eval_and_update_metrics(pipeline)
    return {
        "status": "complete",
        "num_samples": result.num_samples,
        "retrieval": result.aggregate_retrieval,
        "generation": result.aggregate_generation,
        "duration_seconds": result.duration_seconds,
    }