# GDPR Assistant: RAG, an agent, and an evaluation I can defend

Ask a question about the GDPR in everyday language and get an answer that cites the articles it used. The project compares four versions of the system on real user questions, to find out which additions actually help.

**What I found**

- **Better retrieval gave the largest gain:** from 24 to 39 of 91 key facts on real questions.
- **The agent showed no measured gain over it:** 45 against 39 key facts, p = 0.42.
- **So the app uses Better retrieval by default.** The agent is available next to it for comparison.

> Student project, not legal advice.

This page is the short version. [How it works](docs/HOW_IT_WORKS.md) explains every part: design choices, tuning, full results and failure analysis.

![Screen recording of the test page with the Agent selected. "Are they allowed to do that?" is sent, and the agent asks which action is meant. The reply "My old gym still has a copy of my ID two years after I left." is sent. The answer says the gym is generally not allowed to keep the copy, and cites Article 5.](docs/images/clarification.gif)

*The agent asks for a missing fact, then answers. Waiting time is shortened. It does not always ask: in the final test, it missed all 8 questions that needed it.*

## Try it

You need Docker and free API keys for Groq and Cloudflare Workers AI.

```bash
git clone https://github.com/yassine140903/production-rag-pipeline.git
cd production-rag-pipeline
cp .env.example .env
docker compose up --build
```

Before the last command, add your keys to `.env`: `GROQ_API_KEY`, `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`.

Then open http://localhost:8000. After the image is built, the first start takes about 4 minutes, because it downloads the models and builds the search indexes. Later starts are much faster.

| Endpoint | Purpose |
|---|---|
| `/` | Test page |
| `POST /query` | Better retrieval (set `QUERY_SYSTEM=baseline` for the old version) |
| `POST /agent/query` | The agent |
| `POST /eval/run` | Scores the system being served on the gold set |
| `GET /health`, `GET /metrics` | Status and Prometheus metrics |
| `/docs` | Interactive API documentation |

## How it works

```mermaid
flowchart LR
    Q[Question] --> D[Dense search<br/>Qdrant]
    Q --> K[Keyword search<br/>Elasticsearch]
    D --> M[Merge<br/>RRF]
    K --> M
    M --> R[Rerank]
    R --> A[Full articles<br/>up to 5]
    A --> W[Writer LLM]
    W --> O[Answer with citations]
```

Each system adds one idea to the one before it:

| System | What it adds |
|---|---|
| **Baseline** | Hybrid search, reranking, one answer |
| **Better retrieval** | New article ranking, shorter chunks, plain-language descriptions of each article, a stronger embedding model |
| **Router** | One model call that first chooses: answer, ask or decline |
| **Agent** | Can search up to two more times and fills in a coverage form before it decides |

**The agent.** The code runs the first search. The model then splits the question into parts and labels each one: covered, not found, only the user knows, or decided by another law. The code checks that the chosen action matches the form and that every cited article was really retrieved. I wrote the loop by hand instead of using a framework, because it is short and I wanted control over every check.

**Models.** Writer: `gpt-oss-120b`. Decisions: `gpt-oss-20b`. Judge: `qwen3.8-27b`. All run on free tiers.

**Monitoring.** Prometheus (port 9090) collects requests, stage latency and quality signals, and Grafana (port 3000) is included to chart them. When the best search score is weak, an LLM judge checks the answer in the background, so the user never waits for it.

## Evaluation

### Real questions

My first test set had 35 questions written by a model that had the articles in front of it. Retrieval looked almost solved: Recall@5 was 84%. On 35 answerable questions from real users, it was 45%.

The model-written questions reuse the law's own words. Real users describe their situation, and they often need several articles: 21 of the 35 real questions do. I did not test each cause separately, so this is the most likely explanation, not a proven one.

I collected 93 real questions from legal forums and discussion sites, then paraphrased them. 38 are for tuning and 55 are for the final test:

| Expected action | Test questions |
|---|---|
| Answer from one article | 14 |
| Answer from several articles | 21 |
| Ask for a missing fact | 8 (4 of them made by removing one fact from a real question) |
| Decline: the GDPR does not decide it | 12 |

The labels were drafted with Claude, and I made the final decision on each one. See `data/DATASET.md`.

### Checking the judge

An LLM judge scores the answers, so I first rated 25 answers myself without seeing its scores.

| What is judged | Agreement with me (Cohen's κ) | How I use it |
|---|---|---|
| Is each key fact present? | 0.49 (66 facts) | Main metric |
| Is the answer faithful to its sources? | 0.19 (25 answers) | Shown, never used to compare systems |

On faithfulness, the judge passed 56% of the answers and I passed 12%. Without this check, I would have reported a flattering number.

### Improving retrieval

I tuned on 25 labelled development questions. A change stayed only if at least 2 more of the 45 needed articles reached the writer.

- **Kept:** the article ranking fix, splitting chunks longer than the embedding model can read, model-written descriptions of each article, and `bge-small-en-v1.5` embeddings.
- **Rejected:** a larger candidate pool, no reranker, other BM25 weights and RRF settings, synonyms, and a larger reranker.

On the test set, the needed articles reaching the writer rose from 16 to 27 of 62.

### Final results

I wrote down how the results would be read before the agent's test run, then ran the agent on the test set once.

| | Baseline | Better retrieval | Router | Agent | Always answer |
|---|---|---|---|---|---|
| Key facts present (of 91) | 24 | 39 | 39 | **45** | – |
| Correct action (of 55) | 35 | 33 | 35 | **36** | 35 |
| Correctly declined (of 12) | **10** | 5 | 7 | 7 | 0 |
| Asked when it should (of 8) | 0 | 0 | 0 | 0 | 0 |
| LLM calls per question | 1.0 | 1.0 | 2.0 | 3.0 | – |
| Tokens per question | 2,894 | 3,231 | 4,315 | 6,965 | – |

An answerable question left unanswered counts as zero key facts.

- **Agent against Better retrieval, key facts:** better on 9 questions, worse on 5, equal on 21 (sign test, p = 0.42).
- **Agent against Router, actions:** better on 5, worse on 4 (McNemar, p = 1.00).

Neither is a measured difference. With so few questions, the test could only detect a large one.

The agent's development score was misleading too. It got 17 of 20 on the questions used to choose its version, then 12 of 17 on held-out ones, where always answering gets 14.

## Where it fails

- **Everyday words and legal words don't match.** Asked in everyday words about a CCTV photo sent to an employer, Article 5 was not among the 20 search candidates. Searching "CCTV data processing purpose limitation" ranked it first. This is an example, not a measurement.
- **The agent stops at a related article.** In a manual check outside the test, I asked about a clinic that sent results to the wrong patient. It used Article 14 and never looked for Article 34, on data breaches. The answer was wrong but had citations.
- **It declines for the wrong reason.** 14 of its 18 declines came from running out of searches. Only 1 came from recognising another law.
- **Better search made some refusals worse.** On the 4 hardest questions to decline, the Baseline refused all 4 and Better retrieval none. Finding a related article makes the system answer, even when another law decides.
- **Part of the agent's lead may be chance.** Of its net gain of 6 key facts, 3 come from questions where both systems gave the writer the same set of articles.

## Limits

- The test is small: 55 questions, with only 4 hard declines and 8 clarifications.
- The knowledge base holds the 99 GDPR articles only: no recitals, court rulings, guidance or national law.
- The router's prompt discouraged asking for clarification. I found this after running it and left it unchanged.
- I changed one selection rule for the agent's version after seeing development results, because a format bug had broken one of the two runs being compared. The test set was not involved.
- Live monitoring sends answers with weak search scores to the judge. It counts *suspected* failures, and its threshold was set on the Baseline.
- Re-ingesting the Baseline's documents embeds everything again and does not delete text that was removed from the source.

## Tests

About 650 unit tests, plus 8 integration tests that need the two search stores running.

```bash
pip install -r requirements-dev.txt
docker compose up -d qdrant elasticsearch
pytest
```

## Repository

| Path | Content |
|---|---|
| `api/` | Endpoints, test page, metrics, background judge |
| `core/` | Configuration and the LLM client with its cache |
| `pipelines/ingestion/`, `pipelines/query/` | The Baseline and the serving code |
| `pipelines/retrieval_v2/` | Better retrieval and its index |
| `pipelines/router/`, `pipelines/agent/` | The router and the agent |
| `docs/HOW_IT_WORKS.md` | The full technical description |
| `data/` | GDPR text, gold set, real questions, `DATASET.md` |
| `eval_runs/` | Saved results, including the final test in `eval_runs/m7/` |

The tag `v1-pipeline` marks the first version, and `m7-results` marks the exact code that was tested.

## What I would do next

1. **Rewrite the question into legal terms** and search with both versions. This targets the word mismatch without rebuilding the index, at the cost of one more model call per question.
2. **Check that each cited article covers the situation** before showing the answer.
3. **Compare legal and general models** for embeddings and reranking.

I have now looked inside the test set, so each of these needs new questions.

**For real use**, I would also add the missing laws, have lawyers build the test, and keep a person responsible for every answer. How strict the system should be depends on who gets hurt when it is wrong.
