"""Agreement of each judge candidate with Yassine's blind ratings (D9b). BUILT, NOT RUN until the sheet is rated.

  python scripts/judge_agreement.py [--sheet .local/m3/rating_sheet.csv] [--judge-dir .local/m3]

Reads the filled rating sheet (faithfulness_1to5, kf1_verdict..kfN_verdict) and `.local/m3/judge_<role>.jsonl`
(written by scripts/run_judge.py; rows are keyed by sample_no). Per judge it reports, each with its n:
  * Cohen's kappa on fact level, present vs not present (contradicted counts as not present)
  * Cohen's kappa on faithfulness pass (>= 4) vs fail
  * Spearman on faithfulness (1-5), without rows whose notes say FAST MODE (their fail score is a placeholder),
    and on the derived correctness (1-5); neither is used to choose
  * sensitivity: the fact-level kappa without rows 1-8 (some verdicts changed after the text was explained)
  * how often rater and judge said present / pass
then applies the D39 decision rule.
Only rows the rater filled in AND the judge scored (status ok) enter; the counts of excluded rows are printed.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipelines.evaluation.agreement import cohens_kappa, faithfulness_pass, present_flag, spearman
from pipelines.evaluation.judge_v2 import VERDICTS, derive_correctness

_KF_COL = re.compile(r"^kf(\d+)_verdict$")
FAST_MODE = "FAST MODE"
SENSITIVITY_EXCLUDED = range(1, 9)
ROLES = ("judge_groq", "judge_gemini")
# Last tie-break (D39): tokens per day on the free tier. Groq qwen: 200K TPD (published). Gemma: no TPD cap
# listed; bounded by 16K TPM x 1440 minutes (D28c).
DAILY_TOKEN_BUDGET = {"judge_groq": 200_000, "judge_gemini": 16_000 * 1440}


def is_rated(rr: dict) -> bool:
    return rr["faithfulness"] is not None and bool(rr["verdicts"]) and all(rr["verdicts"])


def read_rater(path: Path) -> dict[int, dict]:
    """sample_no -> {"faithfulness": int | None, "verdicts": [str, ...]} (verdicts of the filled kf columns, in order).
    Raises ValueError on a value outside 1-5 / the three verdicts, naming the row."""
    out: dict[int, dict] = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            no = int(row["sample_no"])
            raw_f = (row.get("faithfulness_1to5") or "").strip()
            if raw_f and raw_f not in {"1", "2", "3", "4", "5"}:
                raise ValueError(f"sample {no}: faithfulness_1to5 must be 1-5, got {raw_f!r}")
            cols = sorted((int(m.group(1)), c) for c in row if (m := _KF_COL.match(c)))
            n_facts = len([l for l in (row.get("key_facts") or "").split("\n") if l.strip()])
            verdicts = []
            for i, c in cols[:n_facts]:
                v = (row[c] or "").strip()
                if v and v not in VERDICTS:
                    raise ValueError(f"sample {no}: {c} must be one of {', '.join(VERDICTS)}, got {v!r}")
                verdicts.append(v)
            out[no] = {"faithfulness": int(raw_f) if raw_f else None, "verdicts": verdicts}
            if FAST_MODE in (row.get("notes") or ""):
                out[no]["fast_mode"] = True
    return out


def read_judge(path: Path) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["sample_no"]] = r
    return out


def agreement(rater: dict[int, dict], judge: dict[int, dict]) -> dict:
    fact_r, fact_j, f_r, f_j, c_r, c_j = [], [], [], [], [], []
    late_r, late_j, sp_r, sp_j = [], [], [], []  # sensitivity subset; full-rating rows for Spearman
    excluded = {"rater_incomplete": 0, "judge_missing_or_failed": 0}
    for no, rr in sorted(rater.items()):
        jr = judge.get(no)
        if not is_rated(rr):
            excluded["rater_incomplete"] += 1
            continue
        if jr is None or jr.get("status") != "ok" or len(jr["scores"]["key_facts"]) != len(rr["verdicts"]):
            excluded["judge_missing_or_failed"] += 1
            continue
        jv = [k["verdict"] for k in jr["scores"]["key_facts"]]
        fact_r += [present_flag(v) for v in rr["verdicts"]]
        fact_j += [present_flag(v) for v in jv]
        f_r.append(rr["faithfulness"])
        f_j.append(jr["scores"]["faithfulness"]["score"])
        c_r.append(derive_correctness(rr["verdicts"])["score"])
        c_j.append(jr["scores"]["correctness"]["score"])
        if no not in SENSITIVITY_EXCLUDED:
            late_r += [present_flag(v) for v in rr["verdicts"]]
            late_j += [present_flag(v) for v in jv]
        if not rr.get("fast_mode"):
            sp_r.append(f_r[-1])
            sp_j.append(f_j[-1])
    return {
        "rows_used": len(f_r), "excluded_rows": excluded,
        "kappa_fact_present_vs_not": cohens_kappa(fact_r, fact_j),            # n = number of facts
        "kappa_faithfulness_pass_ge4": cohens_kappa([faithfulness_pass(x) for x in f_r],
                                                    [faithfulness_pass(x) for x in f_j]),  # n = rows
        "spearman_faithfulness": spearman(sp_r, sp_j),
        "kappa_fact_without_rows_1_8": cohens_kappa(late_r, late_j),
        "share_present": {"rater": sum(fact_r), "judge": sum(fact_j), "n": len(fact_r)},
        "share_faithfulness_pass": {"rater": sum(map(faithfulness_pass, f_r)),
                                    "judge": sum(map(faithfulness_pass, f_j)), "n": len(f_r)},
        "spearman_correctness_derived": spearman(c_r, c_j),
    }


def choose_judge(results: dict[str, dict], n_required: int) -> tuple[str | None, str]:
    """D39: a judge that did not score all required rows is out; then the higher fact-level kappa, then the higher
    faithfulness pass/fail kappa, then the larger daily budget. An undefined kappa ranks below any number."""
    eligible = [r for r, res in results.items() if res["rows_used"] == n_required]
    if not eligible:
        return None, f"no judge scored all {n_required} rows"
    steps = (("fact-level kappa", lambda r: results[r]["kappa_fact_present_vs_not"]["kappa"]),
             ("faithfulness kappa", lambda r: results[r]["kappa_faithfulness_pass_ge4"]["kappa"]),
             ("daily budget", lambda r: DAILY_TOKEN_BUDGET[r]))
    if len(eligible) == 1:
        return eligible[0], f"only judge to score all {n_required} rows"
    for name, key in steps:
        score = {r: float("-inf") if key(r) is None else key(r) for r in eligible}
        best = max(score.values())
        eligible = [r for r in eligible if score[r] == best]
        if len(eligible) == 1:
            return eligible[0], f"higher {name}"
    return None, "tie on every criterion"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=".local/m3/rating_sheet.csv")
    ap.add_argument("--judge-dir", default=".local/m3")
    args = ap.parse_args()
    rater = read_rater(Path(args.sheet))
    n_rated = sum(is_rated(rr) for rr in rater.values())
    results = {}
    for role in ROLES:
        p = Path(args.judge_dir) / f"{role}.jsonl"
        if not p.exists():
            print(f"{role}: {p} not found, skipped")
            continue
        results[role] = agreement(rater, read_judge(p))
        print(role, json.dumps(results[role], indent=2))
    if len(results) == len(ROLES):
        winner, why = choose_judge(results, n_rated)
        print(f"VERDICT (n={n_rated} rated rows): {winner or 'NONE'} - {why}")


if __name__ == "__main__":
    main()
