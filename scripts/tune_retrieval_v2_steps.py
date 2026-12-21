"""M4c: D43 steps 5-8 on the DEV answerable rows (25 rows, 45 relevant articles). No LLM calls; never touches test.

5 synonyms on/off -> 6 document expansions on/off -> 7 embedding swap (bge-small-en-v1.5) -> 8 reranker swap
(bge-reranker-base). Start: v1 values (pool 20, rerank on, weight 1, k 60) + D40 + D42. Keep rule as in M4b: a change
is kept only if it finds >= 2 more articles (pooled, writer context); otherwise the current setting stays.

Usage: my_env/Scripts/python.exe scripts/tune_retrieval_v2_steps.py [--through 8]
Writes eval_runs/m4/tuning_dev_steps5to8.json and eval_runs/m4/_steps5to8.md (merged into TUNING.md by hand).
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from elasticsearch import Elasticsearch
from qdrant_client import QdrantClient

from pipelines.ingestion.parser import parse_gdpr_html
from pipelines.query.reranker import CrossEncoderReranker
from pipelines.retrieval_v2 import embedding
from pipelines.retrieval_v2.expansions import (EXPANSIONS_PATH, expansion_docs, index_expansions, index_expansions_es,
                                               load_expansions, validate_expansions)
from pipelines.retrieval_v2.index import COLLECTION_V2, HTML_PATH, INDEX_V2, build_dense_collection, load_v2_chunks
from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2
from pipelines.retrieval_v2.retrievers import BM25RetrieverV2, DenseRetrieverV2
from pipelines.retrieval_v2.synonyms import load_pairs
from scripts.tune_retrieval_v2 import HEAD, choose, fmt, load_dev, run_config, summarise, table

OUT = ROOT / "eval_runs" / "m4"
COLLECTION_BGE = "gdpr_chunks_v2_bge"
SYNONYMS = ROOT / "config" / "synonyms.txt"


class Stack:
    """The retrieval components of one setting: embedder + collection + reranker (+ config knobs)."""

    def __init__(self, name, embedder, collection, reranker, config):
        self.name, self.embedder, self.collection, self.reranker, self.config = name, embedder, collection, reranker, config
        self._v2 = None

    def v2(self, qdrant, es, pairs) -> RetrievalV2:
        if self._v2 is None:
            self._v2 = RetrievalV2(DenseRetrieverV2(qdrant, self.embedder, self.collection),
                                   BM25RetrieverV2(es, INDEX_V2), self.reranker, self.config, pairs,
                                   es_client=es, index=INDEX_V2)
        return self._v2.with_config(self.config)

    def clone(self, name, **kw) -> "Stack":
        fields = dict(name=name, embedder=self.embedder, collection=self.collection, reranker=self.reranker,
                      config=self.config)
        fields.update(kw)
        s = Stack(**fields)
        if not {"embedder", "collection", "reranker"} & set(kw):  # same components: share retrieval and score caches
            s._v2 = self._v2
        return s


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--through", type=int, default=8, choices=[5, 6, 7, 8])
    through = ap.parse_args().through
    rows = load_dev()
    if len(rows) != 25:
        sys.exit(f"expected 25 labelled dev answer rows, found {len(rows)}")
    qdrant, es = QdrantClient(host="localhost", port=6333), Elasticsearch("http://localhost:9201")
    pairs = load_pairs(SYNONYMS)
    assert len(pairs) == 11, f"config/synonyms.txt must have exactly 11 pairs, has {len(pairs)}"

    minilm = embedding.minilm_embedder()
    start = Stack("v1 + D40 + D42", minilm, COLLECTION_V2, CrossEncoderReranker(), RetrievalConfig())
    current = start
    cur_summary = summarise(run_config(start.v2(qdrant, es, pairs), rows))
    log: dict = {"n_rows": len(rows), "start": {"name": start.name, "config": asdict(start.config), "summary": cur_summary},
                 "steps": []}
    md = ["## M4c: D43 steps 5-8 on dev (n=25 rows, 45 relevant articles)", "",
          f"Start (regression check, same as M4b): found in context {cur_summary['found_context']}/{cur_summary['n_relevant']}.", ""]

    def run_step(title, candidate: Stack, note: str):
        nonlocal current, cur_summary
        per_row = run_config(candidate.v2(qdrant, es, pairs), rows)
        s = summarise(per_row)
        winner, why = choose(cur_summary, [(candidate.name, {}, s)])
        md.extend([f"### {title}", "", note, "",
                   table([[f"current: {current.name} ({current.config.label()})", *fmt(cur_summary)],
                          [f"{candidate.name} ({candidate.config.label()})", *fmt(s)]]),
                   f"**{'Kept' if winner else 'Rejected'}**: {candidate.name if winner else 'current setting stays'} ({why}).", ""])
        log["steps"].append({"step": title, "candidate": candidate.name, "config": asdict(candidate.config),
                             "collection": candidate.collection, "embedder": candidate.embedder.name,
                             "reranker": getattr(candidate.reranker, "name", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
                             "current_summary": cur_summary, "summary": s, "per_row": per_row,
                             "kept": bool(winner), "reason": why})
        if winner:
            current, cur_summary = candidate, s
        return bool(winner)

    # Step 5: synonyms
    run_step("Step 5: BM25 synonyms (11 pairs)", current.clone("synonyms on", config=RetrievalConfig(**{**asdict(current.config), "synonyms": True})),
             "The 11 pairs of `config/synonyms.txt` are appended to the BM25 query only.")

    expansions_kept = False
    if through >= 6:
        if not EXPANSIONS_PATH.exists():
            sys.exit("data/article_expansions.json is missing (step 6)")
        data = load_expansions()
        articles = parse_gdpr_html(HTML_PATH)
        problems = validate_expansions(data, articles)
        if problems:
            sys.exit("expansions invalid:\n" + "\n".join(problems))
        chunks, _ = load_v2_chunks(minilm.count_tokens)
        parent_ids = {c.article: c.chunk_id for c in chunks if c.parent_id is None}
        docs = expansion_docs(data, parent_ids, {a.article_number: a.chapter for a in articles})
        index_expansions_es(docs, es, INDEX_V2)
        index_expansions(docs, minilm, qdrant, COLLECTION_V2, es, INDEX_V2)
        log["expansion_docs_indexed"] = len(docs)
        expansions_kept = run_step("Step 6: document expansion", current.clone("expansions on", config=RetrievalConfig(**{**asdict(current.config), "expansions": True})),
                                   f"{len(docs)} expansion documents (99 descriptions + {len(docs) - 99} questions) indexed in both "
                                   f"`{INDEX_V2}` indexes; hits count as hits on their article; the writer never gets them.")

    if through >= 7:
        bge = embedding.bge_small_embedder()
        chunks, _ = load_v2_chunks(minilm.count_tokens)
        report = build_dense_collection(bge, COLLECTION_BGE, chunks, docs if expansions_kept else None)
        log["bge_collection"] = report
        note = (f"`{embedding.BGE_SMALL}` @ `{embedding.BGE_SMALL_REVISION}` (MIT, 384 dim, max {bge.max_seq_length} tokens, CLS pooling, "
                f"query prefix `{embedding.BGE_QUERY_PREFIX.strip()}`; passages without prefix). D42 re-check: longest chunk is "
                f"{report['max_chunk_tokens']} tokens under its tokenizer (limit {report['model_max_seq_length']}), so the chunk set is unchanged "
                f"(no re-split). Collection `{COLLECTION_BGE}`: {report['points_total']} points"
                f"{' incl. expansions' if expansions_kept else ''}. BM25 side unchanged.")
        run_step("Step 7: embedding swap", current.clone("bge-small-en-v1.5", embedder=bge, collection=COLLECTION_BGE), note)

    if through >= 8:
        rr = embedding.bge_reranker()
        note = (f"`{embedding.BGE_RERANKER}` @ `{embedding.BGE_RERANKER_REVISION}` (MIT, XLM-RoBERTa base, max length "
                f"{embedding.BGE_RERANKER_MAX_LENGTH}); replaces the ms-marco MiniLM cross-encoder.")
        run_step("Step 8: reranker swap", current.clone("bge-reranker-base", reranker=rr), note)

    final = {"name": current.name, "config": asdict(current.config), "collection": current.collection,
             "embedder": current.embedder.name, "embedder_revision": current.embedder.revision,
             "embedder_query_prefix": current.embedder.query_prefix,
             "reranker": getattr(current.reranker, "name", "cross-encoder/ms-marco-MiniLM-L-6-v2"),
             "reranker_revision": getattr(current.reranker, "revision", None), "summary": cur_summary}
    log["final"] = final
    md += ["### Setting after the steps run", "", f"`{current.config.label()}`; embedding `{final['embedder']}`, "
           f"collection `{final['collection']}`, reranker `{final['reranker']}`. Found in context {cur_summary['found_context']}/"
           f"{cur_summary['n_relevant']}.", ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tuning_dev_steps5to8.json").write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "_steps5to8.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
