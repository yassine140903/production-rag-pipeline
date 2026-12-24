"""Reproduce v1 retrieval metrics on the gold set, with no LLM calls.

Uses the existing QueryPipeline, pipeline adapter, EvalHarness and retrieval
metrics unchanged. The real GDPRGenerator runs (same context assembly and
prompt template as v1), but its call_llm is replaced by a recorder that
captures the exact messages and makes no API call. Generation runs after
reranking and does not affect retrieved sources. The harness gets no judge
client, so generation metrics are skipped.

Also reports writer-prompt token counts (tiktoken o200k_base, system + user
message text; chat-format overhead not included).

Compares per query against data/eval_results.json (committed v1 results).

Usage: my_env\\Scripts\\python scripts/reproduce_retrieval.py [output.json]
"""

import sys
import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

load_dotenv()

from qdrant_client import QdrantClient
from elasticsearch import Elasticsearch
from core.embedder import Embedder
from pipelines.query.pipeline import QueryPipeline
from pipelines.evaluation.pipeline_adapter import make_pipeline_fn
from pipelines.evaluation.eval_harness import EvalHarness
from pipelines.evaluation.dataset_loader import load_eval_dataset
import pipelines.query.generator as generator_module
import statistics
import tiktoken

PUBLISHED = {"recall_at_k": 0.8429, "mrr": 0.751, "ndcg_at_k": 0.7416}
OLD_RESULTS = "data/eval_results.json"
METRIC_KEYS = ["recall_at_k", "mrr", "ndcg_at_k"]
TOKEN_LIMIT = 6000

# Captured writer prompts, keyed by question
prompts = {}
_current = {"question": None}


def _record_call(role, messages, **kwargs):
    """Stands in for call_llm: records the messages, no API call."""
    prompts[_current["question"]] = messages
    return SimpleNamespace(text="-", model_error=None, finish_reason="stop")


def _p95(values):
    """Nearest-rank 95th percentile."""
    ordered = sorted(values)
    idx = max(0, -(-95 * len(ordered) // 100) - 1)
    return ordered[idx]


def main():
    dataset = load_eval_dataset("data/gold_dataset.json")

    pipeline = QueryPipeline(
        qdrant_client=QdrantClient(host="localhost", port=6333),
        es_client=Elasticsearch("http://localhost:9201"),
        embedder=Embedder(),
    )
    generator_module.call_llm = _record_call
    real_generate = pipeline.generator.generate

    def recording_generate(question, context):
        _current["question"] = question
        return real_generate(question, context)

    pipeline.generator.generate = recording_generate

    harness = EvalHarness(pipeline_fn=make_pipeline_fn(pipeline), k=5, judge_client=None)
    result = harness.run(dataset, tier="gold")

    print(f"\nSamples: {result.num_samples}")
    print(f"{'metric':<12} {'new':>8} {'published':>10} {'match':>6}")
    for key in METRIC_KEYS:
        new = result.aggregate_retrieval[key]
        print(f"{key:<12} {new:>8.4f} {PUBLISHED[key]:>10.4f} {str(round(new, 4) == PUBLISHED[key]):>6}")

    with open(OLD_RESULTS, encoding="utf-8") as f:
        old = json.load(f)
    old_by_query = {q["query"]: q for q in old["per_query"]}
    print(f"\nOld file aggregates: {old.get('aggregate_retrieval')}")

    matches, mismatches = 0, []
    for q in result.per_query:
        o = old_by_query.get(q.query)
        if o is None:
            mismatches.append((q, None))
            continue
        same_ids = o["retrieved_ids"][:5] == q.retrieved_ids[:5]
        same_metrics = all(
            abs(o["retrieval_metrics"][k] - q.retrieval_metrics[k]) < 1e-9 for k in METRIC_KEYS
        )
        if same_ids and same_metrics:
            matches += 1
        else:
            mismatches.append((q, o))

    print(f"\nMatching queries: {matches}/{len(result.per_query)}")
    for q, o in mismatches:
        print("\n" + "-" * 70)
        print(f"Query:    {q.query}")
        print(f"Expected: {q.expected_sources}")
        if o is None:
            print("  (not found in old results)")
            continue
        print(f"Old top5: {o['retrieved_ids'][:5]}  {o['retrieval_metrics']}")
        print(f"New top5: {q.retrieved_ids[:5]}  {q.retrieval_metrics}")
        print(f"Old full: {o['retrieved_ids']}")
        print(f"New full: {q.retrieved_ids}")

    enc = tiktoken.get_encoding("o200k_base")
    counts = {}
    for q in result.per_query:
        messages = prompts.get(q.query)
        if messages is None:
            print(f"  no writer call (empty context): {q.query}")
            continue
        counts[q.query] = sum(len(enc.encode(m["content"])) for m in messages)

    values = list(counts.values())
    print(f"\nWriter prompt tokens (o200k_base, system + user), n={len(values)}")
    print(f"  min:    {min(values)}")
    print(f"  median: {statistics.median(values)}")
    print(f"  p95:    {_p95(values)} (nearest rank)")
    print(f"  max:    {max(values)}")
    over = [(c, qq) for qq, c in counts.items() if c > TOKEN_LIMIT]
    print(f"  > {TOKEN_LIMIT}: {len(over)}")
    for c, qq in sorted(over, reverse=True):
        print(f"    {c:>6}  {qq}")

    if len(sys.argv) > 1:  # optional path for full per-query results
        with open(sys.argv[1], "w", encoding="utf-8") as f:
            out = asdict(result)
            out["writer_prompts"] = {
                qq: {"tokens": counts.get(qq), "messages": prompts.get(qq)} for qq in prompts
            }
            json.dump(out, f, indent=2)
        print(f"\nFull new results saved to {sys.argv[1]}")


if __name__ == "__main__":
    main()
