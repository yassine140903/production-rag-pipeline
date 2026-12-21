## M4c: D43 steps 5-8 on dev (n=25 rows, 45 relevant articles)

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
