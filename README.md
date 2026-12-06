# GDPR RAG Knowledge Platform

An AI-powered Retrieval-Augmented Generation system that answers user questions grounded in the EU General Data Protection Regulation (GDPR). The system ingests the full GDPR corpus from EUR-Lex, indexes it using hybrid dense and sparse retrieval, and generates cited, grounded answers using an LLM — with no hallucinated content.

Built as a portfolio project demonstrating end-to-end expertise in LLM systems, information retrieval, vector search, backend engineering, and MLOps practices.

---

## Architecture

The system is a **containerized monolith** with four components sharing in-memory state (database clients, embedding model, Prometheus metrics). A microservice split was considered and rejected — the pipelines share the same Qdrant/Elasticsearch clients and the same Prometheus Gauge objects (the eval runner must update metrics in the same process the scrape endpoint serves). Splitting would force resource duplication or inter-service coordination with zero benefit at this scale.

### Components

**Ingestion** — Parses the official EUR-Lex HTML, extracts all 99 GDPR articles, and applies hierarchical chunking: paragraph-level chunks are embedded and indexed for retrieval ("match small"), while article-level parent chunks are stored for context return ("return big"). Idempotent re-indexing via content hashing ensures unchanged content is skipped and orphaned entries are deleted.

**Query Pipeline** — Processes user questions through a multi-stage retrieval and generation flow:

1. Query preprocessing (article number extraction for targeted BM25 filtering)
2. Parallel hybrid retrieval: dense (Qdrant cosine similarity) + sparse (Elasticsearch BM25)
3. Reciprocal Rank Fusion (RRF, k=60) combining both result sets
4. Cross-encoder reranking (ms-marco-MiniLM-L-6-v2)
5. Context assembly: parent grouping, aggregation scoring, max 5 articles
6. LLM generation with citation contract: per-claim citations, abstention on insufficient context, legal disclaimer

**Evaluation** — Measures system quality across two dimensions. Retrieval metrics (Recall@5, MRR, nDCG@5) are computed deterministically. Generation metrics (Faithfulness, Correctness) use LLM-as-judge scoring on a 1–5 scale. A gold dataset of 35 samples (model-generated questions, human-verified answers and sources) stratified across all 10 GDPR chapters serves as the trusted benchmark.

**Monitoring** — A cross-cutting observability layer (not a sequential pipeline) built on three pillars:

- **Pillar 1 — System Health:** HTTP request count/latency by endpoint and status code, dependency health checks (Qdrant, Elasticsearch)
- **Pillar 2 — Runtime Quality Signals:** Per-stage latency (preprocessing, dense retrieval, BM25 retrieval, fusion, reranking, context assembly, generation), top retrieval/reranker scores, abstention rate
- **Pillar 3 — Offline Quality Drift:** On-demand eval runs via API endpoint, tracking retrieval and generation metrics over time to detect LLM provider drift

**Feedback Loop** — A threshold-based online quality scoring mechanism that closes the MLOps loop. When the top reranker score for a query falls below a calibrated threshold (−0.5), an LLM-as-judge is triggered asynchronously in a background thread to score the answer's faithfulness. The faithfulness score diagnoses the failure type: high faithfulness with a bad answer indicates a retrieval failure (wrong context retrieved), while low faithfulness indicates an LLM failure (hallucination). Results are recorded as Prometheus metrics for dashboard alerting. This gives an engineer continuous visibility into answer quality without manually reviewing every query, and without blocking the user's response.

---

## Tech Stack

| Component | Tool | Rationale |
|-----------|------|-----------|
| Vector DB | Qdrant | Docker-native, strong metadata filtering for document schemas |
| BM25 Search | Elasticsearch 8.12.0 | Complements dense retrieval for GDPR's lexical specificity |
| Embedding Model | all-MiniLM-L6-v2 | Local CPU inference (384 dims), no API dependency |
| Reranker | cross-encoder/ms-marco-MiniLM-L-6-v2 | Local CPU, strong passage relevance scoring |
| LLM Provider | Mistral Small (api.mistral.ai) | Reliable, consistent output for generation and eval judging |
| Monitoring | Prometheus + Grafana | Pull-based scraping, industry standard for containerized systems |
| API Framework | FastAPI | Async-ready, auto-generated OpenAPI docs, Pydantic integration |

---

## Project Structure
```
├── api/
│   ├── app.py              # FastAPI application with all endpoints
│   ├── metrics.py           # Prometheus metric definitions (3 pillars + feedback)
│   ├── eval_runner.py       # Pillar 3 offline eval trigger
│   └── feedback.py          # Threshold-based feedback loop (async judge trigger)
├── core/
│   ├── embedder.py          # all-MiniLM-L6-v2 wrapper
│   ├── qdrant_store.py      # Qdrant client and operations
│   ├── es_store.py          # Elasticsearch client and operations
│   └── llm_client.py        # Shared retry helper (429 backoff)
├── pipelines/
│   ├── ingestion/
│   │   ├── parser.py        # EUR-Lex HTML parser (GDPR-scoped)
│   │   ├── chunker.py       # Hierarchical chunking (parent + paragraph)
│   │   └── pipeline.py      # End-to-end ingestion orchestrator
│   ├── query/
│   │   ├── query_preprocessor.py  # Article number extraction
│   │   ├── dense_retriever.py     # Qdrant cosine similarity search
│   │   ├── bm25_retriever.py      # Elasticsearch BM25 search
│   │   ├── rrf_fusion.py          # Reciprocal Rank Fusion
│   │   ├── reranker.py            # Cross-encoder reranking
│   │   ├── context_assembly.py    # Parent grouping and scoring
│   │   └── generator.py           # LLM generation with citation contract
│   └── evaluation/
│       ├── retrieval_metrics.py   # Recall@k, MRR, nDCG
│       ├── generation_metrics.py  # Faithfulness + Correctness (LLM judge)
│       ├── eval_harness.py        # Orchestrator: dataset → pipeline → metrics
│       └── pipeline_adapter.py    # Bridges QueryPipeline to eval contract
├── models/
│   ├── chunk.py             # Chunk Pydantic model
│   ├── parsed_article.py    # ParsedArticle Pydantic model
│   ├── retrieval.py         # RetrievalResult Pydantic model
│   └── eval_sample.py       # EvalSample + EvalDataset models
├── data/
│   ├── Official_Journal_L_119_2016.html  # Source GDPR document
│   ├── gold_dataset.json    # 35 samples: model-generated questions, human-verified answers and sources
│   └── eval_dataset.json    # 224 synthetic eval samples
├── scripts/
│   └── calibrate_thresholds.py  # Threshold calibration script
├── tests/                   # 93 tests: 85 unit + 8 integration (see Running Tests)
├── docker-compose.yml       # 5 services: Qdrant, ES, API, Prometheus, Grafana
├── Dockerfile               # Python 3.11-slim, uvicorn
├── prometheus.yml           # Scrape config for gdpr-api:8000
└── requirements.txt
```

---

## Getting Started

### Prerequisites

- Docker and Docker Compose
- A Mistral API key (get one at [console.mistral.ai](https://console.mistral.ai)). As of Oct 2026 the Mistral API requires a paid plan: generation and `POST /eval/run` need a `MISTRAL_API_KEY` from a paid Mistral account.

### Setup

1. Clone the repository:
```bash
git clone https://github.com/yassine140903/production-rag-pipeline.git
cd production-rag-pipeline
```

2. Create a `.env` file at the project root:
```
MISTRAL_API_KEY=your_key_here
```

3. Start all services:
```bash
docker-compose up --build
```

   On first startup, the system automatically detects an empty index and runs the ingestion pipeline (~2 minutes). Subsequent startups skip ingestion.

4. Verify the system is healthy:
```bash
curl http://localhost:8000/health
```

### Services

| Service | URL |
|---------|-----|
| API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 (admin/admin) |

---

## API Reference

### POST /query

Submit a GDPR question and receive a grounded, cited answer.

**Request:**
```json
{
  "question": "What is the right to erasure under the GDPR?"
}
```

**Response:**
```json
{
  "answer": "The right to erasure, also known as the 'right to be forgotten,' is established in Article 17 of the GDPR. It grants data subjects the right to obtain from the controller the erasure of personal data concerning them without undue delay... [Source: Article 17(1)]. Note: This is informational only and does not constitute legal advice.",
  "sources": [
    {"citation": "GDPR Article 17, Paragraph 1", "article": 17}
  ]
}
```

### GET /health

Check dependency status.

**Response:**
```json
{
  "status": "healthy",
  "dependencies": {
    "qdrant": "up",
    "elasticsearch": "up"
  }
}
```

### POST /eval/run

Trigger an evaluation run on the gold dataset. Updates Prometheus metrics for Pillar 3 drift tracking.

**Response:**
```json
{
  "status": "complete",
  "num_samples": 35,
  "retrieval": {"recall_at_k": 0.8429, "mrr": 0.751, "ndcg_at_k": 0.7416},
  "generation": {"faithfulness": 4.66, "correctness": 4.17},
  "duration_seconds": 142.5
}
```

### GET /metrics

Prometheus scrape endpoint. Returns all metrics in Prometheus exposition format.

---

## Evaluation Results

Baseline metrics on the gold dataset (35 samples: model-generated questions, human-verified answers and sources, stratified across all 10 GDPR chapters):

| Metric | Score |
|--------|-------|
| Recall@5 | 0.8429 |
| MRR | 0.7510 |
| nDCG@5 | 0.7416 |
| Faithfulness | 4.66 / 5 |
| Correctness | 4.17 / 5 |

Retrieval metrics were re-verified on a fully rebuilt stack in Dec 2026: all 35 gold queries reproduce exactly (`scripts/reproduce_retrieval.py`, no LLM calls). Generation metrics (Faithfulness, Correctness) were measured with Mistral Small as both generator and judge.

30 out of 35 queries scored 4 or above on correctness. Remaining failures are retrieval-bound (Articles 49, 52, 29), not generation-bound — the LLM answers correctly when relevant context is retrieved.

---

## Feedback Loop

The system implements a threshold-based online quality scoring mechanism that closes the MLOps feedback loop. Unlike traditional ML systems where model retraining is automated, a RAG system's "model" is a pipeline of components — each with its own configuration. The feedback loop automates the **detection, scoring, and diagnosis** of quality issues, giving engineers actionable insights without manual review.

### How It Works

1. **Threshold detection:** After every query, the top reranker score is checked against a calibrated threshold (−0.5). Queries above the threshold are assumed good — no judge is triggered.

2. **Async judge trigger:** When the threshold is breached, an LLM-as-judge is triggered in a background thread. The user's response is returned immediately — no added latency.

3. **Faithfulness scoring:** The judge scores how faithful the answer is to the retrieved context on a 1–5 scale.

4. **Failure diagnosis:** The faithfulness score determines the failure type:
   - **High faithfulness (≥3) + bad answer** → Retrieval failure: the LLM answered faithfully but was given the wrong context
   - **Low faithfulness (<3) + bad answer** → LLM failure: the model hallucinated beyond the provided context

5. **Prometheus recording:** Judge trigger count, faithfulness scores, and failure type (retrieval vs LLM) are recorded as Prometheus metrics, enabling Grafana dashboards and alerting.

### Threshold Calibration

The −0.5 threshold was determined empirically by running all 35 gold queries through the pipeline and recording both the reranker score and the LLM-as-judge correctness score for each. The data showed a clear pattern: queries scoring correctness ≤ 1 had reranker scores predominantly below −0.5, while queries scoring correctness = 5 had reranker scores predominantly above 0. The threshold was set conservatively to minimize unnecessary judge calls given LLM API rate limits, catching 75% of bad answers while avoiding false triggers on good ones.

### What This Enables

The engineer doesn't manually check every query. Instead, they see a Grafana dashboard showing: how many judge triggers fired this week, the faithfulness score distribution, and the retrieval-vs-LLM failure ratio. A spike in retrieval failures on specific articles signals a chunking or embedding issue; a spike in LLM failures signals prompt or model drift. This is the same detect → diagnose → alert pattern that makes traditional MLOps "ops" — the fix is human, but everything around the fix is automated.

---

## Monitoring

### Accessing Grafana

1. Open http://localhost:3000 (login: admin / admin)
2. Add Prometheus as a data source: URL = `http://prometheus:9090`
3. Build dashboards using the available metrics

### Available Metrics

**System Health:**
- `http_requests_total{method, endpoint, status_code}` — request count
- `http_request_duration_seconds{endpoint}` — end-to-end latency
- `dependency_up{service}` — Qdrant/ES availability (1 = up, 0 = down)

**Runtime Quality:**
- `pipeline_stage_duration_seconds{stage}` — per-stage latency breakdown
- `retrieval_top_score` — top fusion score distribution
- `reranker_top_score` — top reranker score distribution
- `abstention_total` — queries where the LLM abstained

**Quality Drift:**
- `eval_recall_at_k`, `eval_mrr`, `eval_ndcg_at_k` — retrieval drift
- `eval_faithfulness`, `eval_correctness` — generation drift

**Feedback Loop:**
- `gdpr_judge_trigger_total` — number of times the judge was triggered
- `gdpr_judge_faithfulness_score` — faithfulness score distribution for flagged queries
- `gdpr_judge_diagnosis_total{failure_type}` — count of retrieval vs LLM failures

### Example Queries (Prometheus/Grafana)

- Error rate: `rate(http_requests_total{status_code="500"}[5m])`
- p95 latency: `histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))`
- Slowest pipeline stage: `histogram_quantile(0.95, rate(pipeline_stage_duration_seconds_bucket[5m])) by (stage)`
- Judge trigger rate: `rate(gdpr_judge_trigger_total[1h])`
- Retrieval vs LLM failure ratio: `gdpr_judge_diagnosis_total{failure_type="retrieval"} / gdpr_judge_diagnosis_total`

---

## Running Tests

93 tests: 85 unit tests (mocked, no services needed) and 8 integration tests (`tests/test_qdrant_store.py`, `tests/test_es_store.py`) that need Qdrant and Elasticsearch running. The integration tests use their own `gdpr_chunks_test` collection/index, created and deleted by a fixture; they never touch the live `gdpr_chunks`. No test calls a live LLM.

Dev setup:
```bash
pip install -r requirements-dev.txt
```

Unit tests only:
```bash
pytest --ignore=tests/test_qdrant_store.py --ignore=tests/test_es_store.py
```

Full suite (Elasticsearch is reachable from the host on port 9201, container port 9200):
```bash
docker compose up -d qdrant elasticsearch
pytest
```