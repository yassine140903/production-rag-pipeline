"""Run ONE judge candidate on the rated rows of the D9 sample (D9b, D39). Needs --approved, to be set only after
Yassine has rated the sheet blind and reviewed prompts/judge_v2.md. Only rows with a complete rating are judged.
Calls are paced under the free-tier tokens-per-minute caps.

  python scripts/run_judge.py --role judge_groq|judge_gemini --approved

Reads .local/m3/judge_sample.json + eval_runs/m3/v1_test.jsonl + data/real_questions.json; rows are numbered with the
same shuffle as the rating sheet. Each judge gets the FULL context exactly as passed to the writer (no truncation).
Each row gets at most ROLE_MAX_TRIES tries. A row that exhausts them is recorded `failed` (with every attempt's error),
never cached, not retried on a later run, and the run moves on.
Appends one record per sample_no to .local/m3/<role>.jsonl: scores, per-fact verdicts, derived correctness, attempts,
wall time (incl. backoff), latency, usage, serving_host, repaired flag, raw text on failure. Resumable: rows already
`ok` are skipped; a daily limit stops the run cleanly and says how many rows finished.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv

load_dotenv(".env")

from core.dataset_schema import load_questions
from core import llm
from core.llm import DailyLimitReached, TransportError
from pipelines.evaluation import judge_v2
from pipelines.evaluation.v1_runner import Pacer
from scripts.judge_agreement import read_rater, is_rated
from scripts.make_judge_sample import numbered_items

SAMPLE = Path(".local/m3/judge_sample.json")
RUN = Path("eval_runs/m3/v1_test.jsonl")
SHEET = Path(".local/m3/rating_sheet.csv")
# (tokens per minute to stay under, minimum seconds between calls): Groq 8K TPM / 10 RPM, Gemma 16K TPM.
PACING = {"judge_groq": (7500, 6.5), "judge_gemini": (15000, 4.0)}


class AttemptErrors(logging.Handler):
    """Collects the error of each retried attempt from core.llm's retry warnings."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.errors: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if "retry" in record.msg:
            self.errors.append(str(record.args[2]))


def build_rows() -> list[dict]:
    by_id = {q.id: q for q in load_questions("data/real_questions.json")}
    recs = {}
    for line in RUN.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            recs[(r["id"], r["turn"])] = r
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    rows = []
    for n, it in enumerate(numbered_items(sample), 1):
        r = recs[(it["id"], it["turn"])]
        rows.append({"sample_no": n, "id": it["id"], "turn": it["turn"], "question": r["question_sent"],
                     "context": r["context"], "key_facts": by_id[it["id"]].key_facts, "answer": r["answer"]})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", required=True, choices=judge_v2.JUDGE_ROLES)
    ap.add_argument("--approved", action="store_true",
                    help="only after Yassine rated the sheet and reviewed prompts/judge_v2.md")
    args = ap.parse_args()
    if not args.approved:
        sys.exit("refusing to run: pass --approved once the blind rating and the prompt review are done")
    out = Path(".local/m3") / f"{args.role}.jsonl"
    done = set()
    if out.exists():
        done = {json.loads(l)["sample_no"] for l in out.read_text(encoding="utf-8").splitlines()
                if l.strip() and json.loads(l).get("status") in ("ok", "failed")}
    rated = {no for no, rr in read_rater(SHEET).items() if is_rated(rr)}
    rows = [row for row in build_rows() if row["sample_no"] in rated]
    pacer = Pacer(*PACING[args.role])
    finished = len(done)
    seen = AttemptErrors()
    logging.getLogger("core.llm").addHandler(seen)
    for row in rows:
        if row["sample_no"] in done:
            continue
        chars = sum(len(m["content"]) for m in judge_v2.build_messages(
            row["question"], row["context"], row["key_facts"], row["answer"]))
        pacer.wait(chars // 4 + 500)
        before, started = llm.request_count, time.perf_counter()
        seen.errors.clear()
        try:
            r = judge_v2.judge_row(args.role, row["question"], row["context"], row["key_facts"], row["answer"])
        except DailyLimitReached as e:
            print(f"STOP: daily limit ({e}). {finished}/{len(rows)} rows finished.")
            return
        except TransportError as e:
            final = str(e.status) if e.status else str(e).split(" ", 1)[0]
            with out.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"sample_no": row["sample_no"], "id": row["id"], "turn": row["turn"], "role": args.role,
                                    "status": "failed", "error": str(e)[:300],
                                    "attempts": llm.request_count - before, "attempt_errors": seen.errors + [final],
                                    "wall_s": round(time.perf_counter() - started, 3)}, ensure_ascii=False) + "\n")
            print(f"  #{row['sample_no']} failed attempts={llm.request_count - before} "
                  f"wall={time.perf_counter() - started:.1f}s errors={seen.errors + [final]}", flush=True)
            continue
        pacer.record((r.usage or {}).get("total_tokens") or chars // 4 + 500)
        rec = {"sample_no": row["sample_no"], "id": row["id"], "turn": row["turn"], "role": args.role,
               "status": r.status, "scores": r.scores, "error": r.error, "repaired": r.repaired, "attempts": r.attempts,
               "wall_s": r.wall_s, "attempt_errors": list(seen.errors), "latency_s": r.latency_s, "cache_hit": r.cache_hit, "model": r.model,
               "provider": r.provider, "serving_host": r.serving_host, "usage": r.usage}
        if r.status != "ok":
            rec.update(raw_text=r.raw_text, raw_text_repair=r.raw_text_repair)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if r.status == "ok":
            finished += 1
        print(f"  #{row['sample_no']} {r.status} attempts={r.attempts} wall={r.wall_s}s", flush=True)
    print(f"done: {finished}/{len(rows)} ok rows in {out}")


if __name__ == "__main__":
    main()
