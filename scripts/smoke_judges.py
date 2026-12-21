"""Smoke test of both judge candidates on 2 rows that cannot be in the D9 sample (M3a, Task 4).

The rows are old gold-set questions (never in real_questions.json): context from v1 retrieval (local),
answer = the stored mistral-small answer, key_facts = the gold reference answer. Prints the RAW replies.
Usage: python scripts/smoke_judges.py [judge_groq|judge_gemini ...]   (default: both)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv

load_dotenv(".env")

from pipelines.evaluation import judge_v2
from pipelines.evaluation.v1_runner import build_pipeline, retrieve

roles = sys.argv[1:] or list(judge_v2.JUDGE_ROLES)
per = json.load(open("data/eval_results.json", encoding="utf-8"))["per_query"]
per = [p for p in per if p.get("generated_answer")]
low = min(per, key=lambda p: p["generation_metrics"]["correctness"]["score"])
picks = [per[0], low] if low is not per[0] else [per[0], per[1]]
pipe = build_pipeline()
rows = []
for p in picks:
    ret = retrieve(pipe, p["query"])
    rows.append({"key": p["query"][:50], "question": p["query"], "context": ret.context,
                 "key_facts": [p["reference_answer"]], "answer": p["generated_answer"]})
for role in roles:
    print(f"\n===== {role} =====")
    out = judge_v2.judge_batch(role, rows)
    for key, r in out.results:
        print(f"-- {key}\n   status={r.status} repaired={r.repaired} attempts={r.attempts} cache_hit={r.cache_hit} "
              f"model={r.model} host={r.serving_host['url_host']} latency={r.latency_s}s usage={r.usage}")
        print("   scores:", json.dumps(r.scores), f"wall={r.wall_s}s")
        print("   RAW:", repr(r.raw_text)[:1500])
        if r.raw_text_repair:
            print("   RAW (repair):", repr(r.raw_text_repair)[:800])
    if out.stopped:
        print("   STOPPED:", out.stopped)
