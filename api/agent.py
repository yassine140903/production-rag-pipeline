"""`POST /agent/query` (D55): request and response shapes, errors and metrics. The logic is in pipelines/agent/serve.py."""
from __future__ import annotations

import logging
import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from api.metrics import REQUEST_COUNT, REQUEST_LATENCY
from pipelines.agent.serve import AgentService, Unavailable

logger = logging.getLogger(__name__)

MAX_CHARS = 2000  # the longest dataset question is 215
ENDPOINT = "/agent/query"


class _Strict(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Clarification(_Strict):
    question: str = Field(min_length=1, max_length=MAX_CHARS)
    reply: str = Field(min_length=1, max_length=MAX_CHARS)


class AgentRequest(_Strict):
    question: str = Field(min_length=1, max_length=MAX_CHARS)
    clarification: Clarification | None = None


class AgentResponse(BaseModel):
    type: str                       # answer | clarification | decline
    text: str
    cited_articles: list[int]
    parts_not_found: list[str]
    models: dict[str, str | None]   # decider / writer / fallback (D28: the response shows the model)
    searches: int
    fallback: bool
    trace_id: str
    search_queries: list[str] = []  # in order, the first is the question itself


def agent_router(service: AgentService) -> APIRouter:
    router = APIRouter()

    @router.post(ENDPOINT, response_model=AgentResponse)
    def agent_query(req: AgentRequest):
        start, status = time.perf_counter(), 200
        try:
            c = req.clarification
            return service.run(req.question, c.question if c else None, c.reply if c else None)
        except Unavailable as e:
            status = 503
            headers = {"Retry-After": str(e.retry_after_s)} if e.retry_after_s is not None else None
            return JSONResponse(status_code=503, headers=headers, content={
                "error": str(e), "retry_after_seconds": e.retry_after_s, "trace_id": e.trace_id})
        except Exception:
            status = 500
            logger.exception("%s failed", ENDPOINT)
            return JSONResponse(status_code=500, content={"error": "Internal error."})
        finally:
            REQUEST_LATENCY.labels(endpoint=ENDPOINT).observe(time.perf_counter() - start)
            REQUEST_COUNT.labels(method="POST", endpoint=ENDPOINT, status_code=status).inc()

    return router
