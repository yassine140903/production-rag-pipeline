import logging
import os
import time
from dotenv import load_dotenv

load_dotenv()

from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from api.agent import agent_router
from api.feedback import maybe_trigger_judge
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from prometheus_client import make_asgi_app
from core.embedder import Embedder
from core.qdrant_store import QdrantStore
from core.es_store import ESStore
from core.llm import DailyLimitReached
from pipelines.query.pipeline import QueryPipeline
from pipelines.evaluation.v1_runner import v1_action
from pipelines.query.better_retrieval import BetterRetrievalPipeline
from pipelines.query.errors import SEARCH_ERRORS, retry_after_s
from pipelines.query.serving import BETTER_RETRIEVAL, QUERY_SYSTEM_ENV, served_system
from pipelines.retrieval_v2.setup import ensure_v2_index, wait_for_stores
from pipelines.ingestion.pipeline import run_ingestion
from pipelines.agent.search import V2Search
from pipelines.agent.serve import AgentService, cited_articles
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
logger = logging.getLogger(__name__)
PAGE_PATH = Path(__file__).parent / "static" / "index.html"
# The test page loads nothing from outside this server.
PAGE_CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
            "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
SECRET_ENVS = ("GROQ_API_KEY", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "GEMINI_API_KEY", "MISTRAL_API_KEY")


def without_secrets(text: str) -> str:
    for name in SECRET_ENVS:
        value = os.environ.get(name, "").strip()
        if value:
            text = text.replace(value, "<hidden>")
    return text


# ── Request / Response schemas ───────────────────────────────

class QueryRequest(BaseModel):
    question: str


class QueryResponse(BaseModel):
    answer: str
    sources: list[dict]
    system: str                     # better_retrieval | baseline
    type: str | None = None         # answer | decline (the writer abstained)
    cited_articles: list[int] = []  # articles the answer names, among the retrieved ones


# ── Shared dependencies ─────────────────────────────────────

SYSTEM = served_system(os.getenv(QUERY_SYSTEM_ENV))  # an unknown value stops startup here (D62)

qdrant_store = QdrantStore()
es_store = ESStore()
better_retrieval = BetterRetrievalPipeline()


@lru_cache(maxsize=1)
def baseline_pipeline() -> QueryPipeline:
    return QueryPipeline(qdrant_client=qdrant_store.client, es_client=es_store.client, embedder=Embedder())


def served_pipeline():
    return better_retrieval if SYSTEM == BETTER_RETRIEVAL else baseline_pipeline()


# ── Lifespan (startup / shutdown) ────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_stores(qdrant_store.client, es_store.client)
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

    v2 = ensure_v2_index()  # a complete index is left alone
    print(f"v2 index: {v2['es_docs']} documents, {v2['qdrant_points']} vectors; "
          f"built: {', '.join(v2['built']) or 'nothing'} ({v2['seconds']} s).")
    served_pipeline()
    better_retrieval.load()  # also the agent's search and fallback
    print(f"POST /query serves: {SYSTEM}")
    yield


# ── App setup ────────────────────────────────────────────────

app = FastAPI(title="GDPR RAG API", lifespan=lifespan)
metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

# POST /agent/query (v2). Its fallback is Better retrieval's answer (D62), whatever /query serves.
agent_service = AgentService(fallback=lambda question: better_retrieval.run(question)["answer"],
                             search_factory=lambda: V2Search(better_retrieval.retrieval()))
app.include_router(agent_router(agent_service))


# ── Test page (D64) ──────────────────────────────────────────

@app.get("/", include_in_schema=False)
def page():
    return FileResponse(PAGE_PATH, media_type="text/html", headers={"Content-Security-Policy": PAGE_CSP})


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
    return {"status": status, "dependencies": checks, "query_system": SYSTEM}


# ── Query endpoint ───────────────────────────────────────────

def query_unavailable(start: float, cause: Exception, message: str, retry_after: int | None = None) -> JSONResponse:
    logger.error("/query is unavailable: %s: %s", type(cause).__name__, cause)
    message += f" Try again in {retry_after} seconds." if retry_after is not None else " Try again later."
    REQUEST_LATENCY.labels(endpoint="/query").observe(time.perf_counter() - start)
    REQUEST_COUNT.labels(method="POST", endpoint="/query", status_code=503).inc()
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
    return JSONResponse(status_code=503, headers=headers,
                        content={"error": message, "retry_after_seconds": retry_after})

@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    start = time.perf_counter()

    try:
        result = served_pipeline().run(req.question)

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

        kind = v1_action(result["answer"])
        given = [s["article"] for s in result["sources"]]
        return QueryResponse(answer=result["answer"], sources=result["sources"], system=SYSTEM, type=kind,
                             cited_articles=cited_articles(result["answer"], given) if kind == "answer" else [])

    except SEARCH_ERRORS as e:
        return query_unavailable(start, e, "The search index is not available.")
    except DailyLimitReached as e:
        return query_unavailable(start, e, "The model provider's daily limit is reached.", retry_after_s(e))
    except Exception as e:
        total_latency = time.perf_counter() - start
        REQUEST_LATENCY.labels(endpoint="/query").observe(total_latency)
        REQUEST_COUNT.labels(method="POST", endpoint="/query", status_code=500).inc()

        return JSONResponse(status_code=500, content={"error": without_secrets(str(e))})


# ── Eval trigger ─────────────────────────────────────────────

@app.post("/eval/run")
def trigger_eval():
    result = run_eval_and_update_metrics(served_pipeline())
    return {
        "status": "complete",
        "system": SYSTEM,
        "num_samples": result.num_samples,
        "retrieval": result.aggregate_retrieval,
        "generation": result.aggregate_generation,
        "duration_seconds": result.duration_seconds,
    }