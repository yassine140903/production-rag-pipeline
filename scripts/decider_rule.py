"""Apply D10b to the router decisions (M3b, D38). Turn 1, test split (n = 55); turn 2 is reported separately.

  python scripts/decider_rule.py [eval_runs/m3/router_decisions.jsonl]

Per decider: action accuracy overall and per category (answer_single and answer_multi both expect `answer`), a
confusion matrix with an `invalid` column (a fallback = predicted side only, counts as wrong), validity table.
Then: exact McNemar (local vs hosted, paired on turn-1 rows, two-sided) and the three D10b checks:
  local is REJECTED if (a) McNemar shows it worse than hosted at p < 0.05, or (b) its overall accuracy is more than
  5 points below hosted, or (c) it gets 3+ fewer correct than hosted on clarify, or on decline. Otherwise local is
  used (local wins ties). If both deciders get 0 clarify right, the clarify veto is printed as uninformative.
The verdict is withheld while either decider is incomplete.
"""
from __future__ import annotations

import json
import sys
from math import comb
from pathlib import Path

CATEGORIES = ("answer_single", "answer_multi", "clarify", "decline")
COLUMNS = ("answer", "clarify", "decline", "invalid")
STATUSES = ("first_try", "repaired", "retried", "fallback")
N_TURN1 = 55


def load(path: str | Path) -> dict[str, dict[tuple[str, int], dict]]:
    out: dict[str, dict] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out.setdefault(r["decider"], {})[(r["id"], r["turn"])] = r
    return out


def predicted(r: dict) -> str:
    return "invalid" if r["action"] == "fallback" else r["action"]


def correct(r: dict) -> bool:
    return predicted(r) == r["expected_action"]


def mcnemar_exact(b: int, c: int) -> dict:
    """Exact two-sided McNemar on the discordant pairs: b = only A right, c = only B right."""
    n = b + c
    if n == 0:
        return {"b": b, "c": c, "n_discordant": 0, "p": 1.0}
    k = min(b, c)
    p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
    return {"b": b, "c": c, "n_discordant": n, "p": round(p, 6)}


def summarise(rows: dict[tuple[str, int], dict], turn: int) -> dict:
    sel = [r for (_, t), r in rows.items() if t == turn]
    per = {c: {"n": 0, "correct": 0} for c in CATEGORIES}
    conf = {c: {col: 0 for col in COLUMNS} for c in CATEGORIES}
    for r in sel:
        cat = r["category"]
        per[cat]["n"] += 1
        per[cat]["correct"] += correct(r)
        conf[cat][predicted(r)] += 1
    n = len(sel)
    return {"n": n, "correct": sum(correct(r) for r in sel), "per_category": per, "confusion": conf,
            "validity": {s: sum(r["status"] == s for r in sel) for s in STATUSES}}


def d10b(local: dict, hosted: dict) -> dict:
    """local / hosted: turn-1 rows keyed by (id, turn). Returns the three checks and the verdict."""
    ids = sorted(i for (i, t) in local if t == 1 and (i, 1) in hosted)
    b = sum(correct(local[(i, 1)]) and not correct(hosted[(i, 1)]) for i in ids)
    c = sum(correct(hosted[(i, 1)]) and not correct(local[(i, 1)]) for i in ids)
    mc = mcnemar_exact(b, c)
    sl, sh = summarise(local, 1), summarise(hosted, 1)
    acc_l, acc_h = sl["correct"] / sl["n"], sh["correct"] / sh["n"]
    gap_pts = round((acc_h - acc_l) * 100, 2)
    check_a = c > b and mc["p"] < 0.05
    check_b = gap_pts > 5
    diffs = {cat: sh["per_category"][cat]["correct"] - sl["per_category"][cat]["correct"] for cat in ("clarify", "decline")}
    check_c = {cat: d >= 3 for cat, d in diffs.items()}
    clar_uninformative = sl["per_category"]["clarify"]["correct"] == 0 and sh["per_category"]["clarify"]["correct"] == 0
    rejected = check_a or check_b or any(check_c.values())
    return {"pairs": len(ids), "mcnemar": mc, "local_acc": round(acc_l, 4), "hosted_acc": round(acc_h, 4),
            "gap_points_hosted_minus_local": gap_pts, "check_a_mcnemar_local_worse": check_a,
            "check_b_gap_over_5_points": check_b, "correct_diff_hosted_minus_local": diffs,
            "check_c_3_fewer_correct": check_c, "clarify_veto_uninformative": clar_uninformative,
            "verdict": "LOCAL REJECTED (use hosted)" if rejected else "LOCAL USED (no rejection criterion met)"}


def turn2_report(rows: dict) -> dict:
    sel = [r for (_, t), r in rows.items() if t == 2]
    return {"n": len(sel), "correct": sum(correct(r) for r in sel),
            "actions": {a: sum(predicted(r) == a for r in sel) for a in ("answer", "decline", "invalid")},
            "expected": {a: sum(r["expected_action"] == a for r in sel) for a in ("answer", "decline")},
            "validity": {s: sum(r["status"] == s for r in sel) for s in STATUSES}}


def _print_summary(name: str, s: dict) -> None:
    print(f"\n== {name}: turn 1, n={s['n']}: {s['correct']}/{s['n']} correct ({100 * s['correct'] / max(s['n'], 1):.1f}%)")
    for cat, v in s["per_category"].items():
        print(f"   {cat:14s} {v['correct']:2d}/{v['n']:<2d}")
    print("   confusion (rows expected category, columns predicted):")
    print("   " + " " * 14 + "".join(f"{c:>9s}" for c in COLUMNS))
    for cat in CATEGORIES:
        print(f"   {cat:14s}" + "".join(f"{s['confusion'][cat][c]:9d}" for c in COLUMNS))
    v = s["validity"]
    print(f"   validity (n={s['n']}): " + ", ".join(f"{k} {v[k]}" for k in STATUSES))


def main(path: str = "eval_runs/m3/router_decisions.jsonl") -> None:
    data = load(path)
    for name in ("local", "hosted"):
        rows = data.get(name, {})
        s = summarise(rows, 1)
        if s["n"]:
            _print_summary(name, s)
        t2 = turn2_report(rows)
        print(f"   turn 2 (separate, n={t2['n']}): {t2['correct']}/{t2['n']} correct; chose {t2['actions']}; "
              f"expected {t2['expected']}; validity {t2['validity']}")
    local, hosted = data.get("local", {}), data.get("hosted", {})
    n_l, n_h = summarise(local, 1)["n"], summarise(hosted, 1)["n"]
    if n_l < N_TURN1 or n_h < N_TURN1:
        print(f"\nVERDICT WITHHELD: incomplete (local turn-1 n={n_l}, hosted n={n_h}, need {N_TURN1} each)")
        return
    res = d10b(local, hosted)
    print("\n== D10b (turn 1, n=55)")
    print(json.dumps(res, indent=2))
    if res["clarify_veto_uninformative"]:
        print("clarify veto uninformative")
    print("VERDICT:", res["verdict"])


if __name__ == "__main__":
    main(*sys.argv[1:2])
