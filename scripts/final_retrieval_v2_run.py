"""M4c final run (D41/D43): ONE run on test (35 answerable turn-1 + 7 clarify turn-2 queries) and gold (35), three
systems: v1 as shipped, v1 + D40 + D42, frozen retrieval v2. No LLM calls. Nothing is changed after seeing these numbers.

Usage: my_env/Scripts/python.exe scripts/final_retrieval_v2_run.py
Writes eval_runs/m4/final_run.json and eval_runs/m4/_final.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

from elasticsearch import Elasticsearch
from qdrant_client import QdrantClient

from core import config as C
from core.dataset_schema import article_number, load_questions
from pipelines.evaluation.v1_runner import build_pipeline, turn2_question
from pipelines.query.reranker import CrossEncoderReranker
from pipelines.retrieval_v2 import embedding
from pipelines.retrieval_v2.expansions import (EXPANSION, expansion_docs, index_expansions_es, load_expansions)
from pipelines.retrieval_v2.index import HTML_PATH, INDEX_V2, COLLECTION_V2, load_v2_chunks
from pipelines.retrieval_v2.retriever import RetrievalConfig, RetrievalV2
from pipelines.retrieval_v2.retrievers import BM25RetrieverV2, DenseRetrieverV2
from pipelines.ingestion.parser import parse_gdpr_html
from scripts.tune_retrieval_v2 import fmt, run_config, run_v1_shipped, summarise, table

OUT = ROOT / "eval_runs" / "m4"
GROUPS = [("test_t1", "Test turn 1"), ("test_t2", "Test clarify turn 2"), ("gold", "Gold")]


def load_rows() -> dict[str, list[dict]]:
    g: dict[str, list[dict]] = {k: [] for k, _ in GROUPS}
    for q in load_questions(ROOT / "data" / "real_questions.json"):
        if q.split != "test":
            continue
        arts = sorted({article_number(a) for a in q.relevant_articles})
        if q.expected_action.startswith("answer"):
            g["test_t1"].append({"id": q.id, "question": q.question, "multi": q.expected_action == "answer_multi", "relevant": arts})
        elif q.expected_action == "clarify" and q.turn2_action == "answer":
            g["test_t2"].append({"id": q.id, "question": turn2_question(q.question, q.missing_info), "multi": len(arts) > 1, "relevant": arts})
    gold = json.loads((ROOT / "data" / "gold_dataset.json").read_text(encoding="utf-8"))["samples"]
    for i, s in enumerate(gold, 1):
        arts = sorted({int(a.removeprefix("GDPR Article ")) for a in s["relevant_sources"]})
        g["gold"].append({"id": f"G{i:02d}", "question": s["query"], "multi": len(arts) > 1, "relevant": arts})
    return g


def main() -> None:
    groups = load_rows()
    assert [len(groups[k]) for k, _ in GROUPS] == [35, 7, 35], {k: len(v) for k, v in groups.items()}
    qdrant, es = QdrantClient(host="localhost", port=6333), Elasticsearch("http://localhost:9201")
    pipeline = build_pipeline()
    minilm = embedding.minilm_embedder()
    cfg_start = RetrievalConfig()
    cfg_final = RetrievalConfig(rerank_pool=C.RETRIEVAL_V2_RERANK_POOL, rerank=C.RETRIEVAL_V2_RERANK,
                                bm25_weight=C.RETRIEVAL_V2_BM25_WEIGHT, rrf_k=C.RETRIEVAL_V2_RRF_K,
                                synonyms=C.RETRIEVAL_V2_SYNONYMS, expansions=C.RETRIEVAL_V2_EXPANSIONS)
    results: dict[str, dict] = {"v1 as shipped": {}, "v1 + D40 + D42": {}, "frozen v2": {}}

    # Systems 1 and 2 first, on a v2 ES index WITHOUT expansion documents (their presence shifts BM25 IDF statistics
    # even when filtered out: dev start went 17 -> 18 articles once they were indexed). Expansions are re-indexed after.
    es.delete_by_query(index=INDEX_V2, query={"term": {"doc_type": EXPANSION}}, refresh=True)
    sys2 = RetrievalV2(DenseRetrieverV2(qdrant, minilm, COLLECTION_V2), BM25RetrieverV2(es, INDEX_V2),
                       CrossEncoderReranker(), cfg_start, es_client=es, index=INDEX_V2)
    for k, _ in GROUPS:
        results["v1 as shipped"][k] = run_v1_shipped(pipeline, groups[k])
        results["v1 + D40 + D42"][k] = run_config(sys2, groups[k])

    data = load_expansions()
    arts = parse_gdpr_html(HTML_PATH)
    chunks, _ = load_v2_chunks(minilm.count_tokens)
    docs = expansion_docs(data, {c.article: c.chunk_id for c in chunks if c.parent_id is None},
                          {a.article_number: a.chapter for a in arts})
    index_expansions_es(docs, es, INDEX_V2)

    bge = embedding.bge_small_embedder()
    assert (C.RETRIEVAL_V2_EMBEDDER, C.RETRIEVAL_V2_EMBEDDER_REVISION) == (bge.name, bge.revision)
    sys3 = RetrievalV2(DenseRetrieverV2(qdrant, bge, C.RETRIEVAL_V2_COLLECTION), BM25RetrieverV2(es, INDEX_V2),
                       CrossEncoderReranker(), cfg_final, es_client=es, index=INDEX_V2)
    for k, _ in GROUPS:
        results["frozen v2"][k] = run_config(sys3, groups[k])

    summaries = {s: {k: summarise(r) for k, r in per.items()} for s, per in results.items()}
    md = ["## Final run: test and gold, three systems (single run, nothing changed afterwards)", ""]
    for k, label in GROUPS:
        md += [f"### {label} (n={len(groups[k])})", "",
               table([[s, *fmt(summaries[s][k])] for s in results]), ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "final_run.json").write_text(json.dumps({"config_final": cfg_final.label(), "summaries": summaries,
                                                    "per_row": results}, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "_final.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    g1 = summaries["v1 as shipped"]["gold"]
    print(f"v1 gold Recall@5 check: {g1['recall5']:.4f} (expected 0.8429)")


if __name__ == "__main__":
    main()
