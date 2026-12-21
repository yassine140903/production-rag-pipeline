# M4b: retrieval v2 tuning on DEV (D41)

Dev answerable rows with labels: n=25 (13 multi, 12 single); 45 relevant articles. No test rows, no LLM calls. Retrieval v2 = new `*_v2` index (D42 chunk rule) + D40 context assembly, always on.

Selection metric: writer-context recall, counted as articles found (pooled). A change is kept only if it finds >= 2 more articles than the current setting; otherwise the current setting stays. Recall@5 is the tie-break between eligible candidates.

## Reference points

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped (v1 index, summed-score context) | 35.3% | 40.3% | 2/13 | 2/13 | 14/45 (31.1%) | 16/45 | 25 |
| v1 + D40 + D42 only (pool=20 rerank=on bm25_w=1 k=60 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |

## Step 1. Rerank pool

Current setting entering the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current (pool=20 rerank=on bm25_w=1 k=60 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| pool=64 (pool=64 rerank=on bm25_w=1 k=60 syn=off) | 31.3% | 27.3% | 1/13 | 1/13 | 13/45 (28.9%) | 12/45 | 25 |

**Kept: current setting** (no change finds >= 2 more articles; current setting kept). Setting after the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

## Step 2. Reranker

Current setting entering the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current (pool=20 rerank=on bm25_w=1 k=60 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| rerank=off (pool=20 rerank=off bm25_w=1 k=60 syn=off) | 35.3% | 34.0% | 0/13 | 0/13 | 14/45 (31.1%) | 13/45 | 25 |

**Kept: current setting** (no change finds >= 2 more articles; current setting kept). Setting after the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

## Step 3. BM25 weight in RRF

Current setting entering the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current (pool=20 rerank=on bm25_w=1 k=60 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| bm25_weight=1.5 (pool=20 rerank=on bm25_w=1.5 k=60 syn=off) | 28.0% | 28.0% | 1/13 | 1/13 | 12/45 (26.7%) | 12/45 | 25 |
| bm25_weight=2 (pool=20 rerank=on bm25_w=2 k=60 syn=off) | 28.0% | 28.0% | 1/13 | 1/13 | 12/45 (26.7%) | 12/45 | 25 |

**Kept: current setting** (no change finds >= 2 more articles; current setting kept). Setting after the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

## Step 4. RRF k

Current setting entering the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current (pool=20 rerank=on bm25_w=1 k=60 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| k=10 (pool=20 rerank=on bm25_w=1 k=10 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| k=30 (pool=20 rerank=on bm25_w=1 k=30 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| k=100 (pool=20 rerank=on bm25_w=1 k=100 syn=off) | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |

**Kept: current setting** (no change finds >= 2 more articles; current setting kept). Setting after the step: `pool=20 rerank=on bm25_w=1 k=60 syn=off`

## Final setting (steps 1-4; synonyms not run)

`pool=20 rerank=on bm25_w=1 k=60 syn=off`

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| final | 38.7% | 38.7% | 3/13 | 3/13 | 17/45 (37.8%) | 17/45 | 25 |
| v1 as shipped | 35.3% | 40.3% | 2/13 | 2/13 | 14/45 (31.1%) | 16/45 | 25 |

## Notes and caveats (hand-written, kept on rerun)

- **Dev counts:** the 25 labelled dev answer rows are 12 single + 13 multi (Q054 and Q081 are multi), so "all-found (multi)" has n=13, not 11. `tests/test_real_questions.py` now expects dev = single 12, multi 13, decline 11, clarify 2.
- **Small sample:** 45 relevant articles; one article is 2.2 points of pooled recall. The keep rule asks for 2 more.
- **Nothing beat the starting setting.** Pool 64: 13 articles found vs 17. BM25 weight 1.5 and 2: 12 vs 17. Rerank off: 14 vs 17. RRF k 10 / 30 / 60 / 100: identical results (17 each).
- **Step 2 wording:** rerank off is also the "simpler" setting. It found 3 fewer articles, so the reranker stays on under either reading of the rule.
- **D40 + D42 together** are reported as one reference row ("v1 + D40 + D42 only"): 17 articles found in context vs 14 for v1 as shipped; top-5 found 17 vs 16. The two fixes are not separated.
- **At the final setting 13 of 25 dev rows find none of their relevant articles in the writer's context.**
- Pool depth: `rerank_pool` is both the depth asked from each retriever and the number of fused candidates sent to the reranker (v1 = 20 + 20 -> 20; pool 64 = 64 + 64 -> 64).
- Synonyms (step 5) were not run. Draft list: `config/synonyms_draft.txt` (30 pairs, dev wording and article text only).


# M4c: D43 steps 5-8 (dev) and the final test/gold run (21 Dec 2026)

##  D43 steps 5-8 on dev (n=25 rows, 45 relevant articles)

Start (regression check, same as M4b): found in context 18/45.

### Step 5: BM25 synonyms (11 pairs)

The 11 pairs of `config/synonyms.txt` are appended to the BM25 query only.

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current: v1 + D40 + D42 (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=off) | 42.7% | 38.7% | 3/13 | 3/13 | 18/45 (40.0%) | 17/45 | 25 |
| synonyms on (pool=20 rerank=on bm25_w=1 k=60 syn=on exp=off) | 39.7% | 35.7% | 2/13 | 2/13 | 16/45 (35.6%) | 15/45 | 25 |

**Rejected**: current setting stays (no change finds >= 2 more articles; current setting kept).

### Step 6: document expansion

512 expansion documents (99 descriptions + 413 questions) indexed in both `gdpr_chunks_v2` indexes; hits count as hits on their article; the writer never gets them.

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current: v1 + D40 + D42 (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=off) | 42.7% | 38.7% | 3/13 | 3/13 | 18/45 (40.0%) | 17/45 | 25 |
| expansions on (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=on) | 53.7% | 53.7% | 1/13 | 0/13 | 20/45 (44.4%) | 21/45 | 25 |

**Kept**: expansions on (expansions on finds +2 articles).

### Step 7: embedding swap

`BAAI/bge-small-en-v1.5` @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` (MIT, 384 dim, max 512 tokens, CLS pooling, query prefix `Represent this sentence for searching relevant passages:`; passages without prefix). D42 re-check: longest chunk is 250 tokens under its tokenizer (limit 512), so the chunk set is unchanged (no re-split). Collection `gdpr_chunks_v2_bge`: 1079 points incl. expansions. BM25 side unchanged.

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current: expansions on (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=on) | 53.7% | 53.7% | 1/13 | 0/13 | 20/45 (44.4%) | 21/45 | 25 |
| bge-small-en-v1.5 (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=on) | 61.0% | 57.0% | 2/13 | 2/13 | 24/45 (53.3%) | 23/45 | 25 |

**Kept**: bge-small-en-v1.5 (bge-small-en-v1.5 finds +4 articles).

### Step 8: reranker swap

`BAAI/bge-reranker-base` @ `2cfc18c9415c912f9d8155881c133215df768a70` (MIT, XLM-RoBERTa base, max length 512); replaces the ms-marco MiniLM cross-encoder.

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| current: bge-small-en-v1.5 (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=on) | 61.0% | 57.0% | 2/13 | 2/13 | 24/45 (53.3%) | 23/45 | 25 |
| bge-reranker-base (pool=20 rerank=on bm25_w=1 k=60 syn=off exp=on) | 55.0% | 53.0% | 1/13 | 2/13 | 21/45 (46.7%) | 20/45 | 25 |

**Rejected**: current setting stays (no change finds >= 2 more articles; current setting kept).

### Setting after the steps run

`pool=20 rerank=on bm25_w=1 k=60 syn=off exp=on`; embedding `BAAI/bge-small-en-v1.5`, collection `gdpr_chunks_v2_bge`, reranker `cross-encoder/ms-marco-MiniLM-L-6-v2`. Found in context 24/45.


Caveat on the "current" row of steps 5-6: once the 512 expansion documents were in the ES index, the plain start setting
(expansions off, filtered out of the search) found 18/45 instead of 17/45: they still change BM25 IDF statistics.
Step 6 is kept against either number (+2 vs 18, +3 vs 17). The final run removed the expansion documents from ES
for the two baseline systems and re-indexed them for the frozen one, so the baselines are the clean M4b ones.

## Expansion check pass: 18 flags, all fixed

Generator: claude-sonnet-5-5 (Claude Code subagents, 6 article batches, article text only, no dev/test question seen).
Checker: three separate subagents with a fresh checklist (unsupported statement, sentence count, answerable from the
article alone, everyday wording, source paragraphs). 413 questions, 99 descriptions.

| Article | Where | Flagged text | Fix |
|---|---|---|---|
| 2 | question 1 | Does the GDPR apply to paper records? | Does the GDPR apply to processing of personal data that is not done by automated means? |
| 6 | question 3 | What does legitimate interests mean as a legal basis? | When can a controller rely on legitimate interests to process my data, and when are they overridden? |
| 10 | question 3 | What safeguards are required for processing data on criminal offences? | Under what conditions may personal data on criminal convictions and offences be processed? |
| 11 | question 3 | Can I still use my rights of access or erasure if the company cannot identify me? | Can I still exercise my rights under Articles 15 to 20 if the controller cannot identify me? |
| 12 | question 2 | Can a company charge me a fee for a data access request? | Can a controller charge me a fee for acting on my request to exercise my rights, or refuse it? |
| 30 | description | Article 30 requires each controller, and each processor, to keep a record of processing activities. A controll | Article 30 requires each controller, and each processor, to keep a record of processing activities. A controll |
| 36 | description | The authority gives written advice within up to eight weeks, which can be extended by six weeks. | Where the authority considers that the intended processing would infringe the Regulation, it must give written |
| 36 | question 2 | How long does the supervisory authority have to respond to a prior consultation? | How long does the supervisory authority have to give written advice if it thinks the intended processing would |
| 45 | source_paragraphs | [1, 2, 3, 5, 8] | [1, 2, 3, 4, 5, 6, 8] |
| 55 | description | Where public authorities or private bodies process data on the basis of a legal obligation or a task in the pu | Where public authorities or private bodies process data on the basis of point (c) or (e) of Article 6(1), the  |
| 55 | question 3 | Which supervisory authority is competent when a public authority processes personal data? | Which supervisory authority is competent when a public authority or private body processes data on the basis o |
| 64 | question 3 | Can a supervisory authority ignore the opinion of the Board? | What must a supervisory authority do after it receives the Board's opinion? |
| 64 | question 5 | Does the Board have to approve binding corporate rules before a data protection authority does? | Does the Board have to issue an opinion when a supervisory authority aims to approve binding corporate rules? |
| 75 | description | a Memorandum of Understanding may be established and published where appropriate | the Board and the European Data Protection Supervisor shall, where appropriate, establish and publish a Memora |
| 75 | question 5 | Is there a Memorandum of Understanding between the Board and the European Data Protection Supervisor? | What must the Board and the European Data Protection Supervisor do where appropriate to set out the terms of t |
| 88 | question 3 | What protections must employment data rules include for monitoring systems at work? | What must Member States' employment data rules safeguard, with particular regard to monitoring systems at the  |
| 90 | question 1 | Do supervisory authorities have full powers over organisations bound by professional secrecy? | Do Member States have to notify the Commission of their rules on secrecy obligations? |
| 98 | question 1 | Will other EU data protection laws be changed to match the GDPR? | Does the Commission have to propose amendments to other Union data protection legal acts? |

## Final run: test and gold, three systems (single run, nothing changed afterwards)

### Test turn 1 (n=35)

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped | 32.4% | 44.8% | 2/21 | 2/21 | 16/62 (25.8%) | 22/62 | 35 |
| v1 + D40 + D42 | 47.4% | 47.4% | 1/21 | 1/21 | 24/62 (38.7%) | 24/62 | 35 |
| frozen v2 | 49.5% | 49.5% | 2/21 | 2/21 | 27/62 (43.5%) | 27/62 | 35 |


### Test clarify turn 2 (n=7)

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped | 11.9% | 19.0% | 0/4 | 0/4 | 2/13 (15.4%) | 3/13 | 7 |
| v1 + D40 + D42 | 23.8% | 23.8% | 0/4 | 0/4 | 4/13 (30.8%) | 4/13 | 7 |
| frozen v2 | 38.1% | 38.1% | 1/4 | 1/4 | 5/13 (38.5%) | 5/13 | 7 |


### Gold (n=35)

| Configuration | Writer-context recall | Recall@5 | All-found@5 (multi) | All-found in context (multi) | Found in context / relevant | Found in top-5 / relevant | n rows |
|---|---|---|---|---|---|---|---|
| v1 as shipped | 70.0% | 84.3% | 5/10 | 4/10 | 34/49 (69.4%) | 40/49 | 35 |
| v1 + D40 + D42 | 86.2% | 80.5% | 5/10 | 5/10 | 40/49 (81.6%) | 38/49 | 35 |
| frozen v2 | 82.9% | 82.9% | 4/10 | 4/10 | 39/49 (79.6%) | 39/49 | 35 |


Frozen setting: `RETRIEVAL_V2_*` in `core/config.py` = pool 20, rerank on (ms-marco MiniLM), BM25 weight 1, k 60, synonyms off,
expansions on, `BAAI/bge-small-en-v1.5` @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, collection `gdpr_chunks_v2_bge`.
Raw per-row results: `eval_runs/m4/final_run.json`, `tuning_dev_steps5to8.json`.
