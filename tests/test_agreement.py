import csv
import importlib.util
import json
import pathlib

import pytest

from pipelines.evaluation.agreement import cohens_kappa, faithfulness_pass, present_flag, spearman

spec = importlib.util.spec_from_file_location("judge_agreement", pathlib.Path("scripts/judge_agreement.py"))
ja = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ja)


def test_kappa_known_values():
    a = [1, 1, 0, 0, 1, 0, 1, 0]
    assert cohens_kappa(a, a)["kappa"] == 1.0
    assert cohens_kappa(a, [1 - x for x in a])["kappa"] == -1.0
    # textbook: po = 0.7, pe = 0.5 -> kappa 0.4
    r1 = [1] * 5 + [0] * 5
    r2 = [1] * 4 + [0] + [1] * 2 + [0] * 3
    k = cohens_kappa(r1, r2)
    assert k["n"] == 10 and k["observed"] == 0.7 and k["kappa"] == pytest.approx(0.4, abs=1e-3)


def test_kappa_undefined_when_one_label_only_and_empty():
    assert cohens_kappa([1, 1, 1], [1, 1, 1])["kappa"] is None
    assert cohens_kappa([], [])["n"] == 0
    with pytest.raises(ValueError):
        cohens_kappa([1], [1, 0])


def test_spearman_known_values_and_ties():
    assert spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50])["rho"] == 1.0
    assert spearman([1, 2, 3, 4, 5], [5, 4, 3, 2, 1])["rho"] == -1.0
    assert spearman([1, 2, 3, 4, 5], [2, 1, 4, 3, 5])["rho"] == pytest.approx(0.8)
    assert spearman([1, 1, 2, 3], [1, 1, 2, 3])["rho"] == 1.0                 # ties
    assert spearman([3, 3, 3], [1, 2, 3])["rho"] is None                      # constant side
    assert spearman([1], [1]) == {"n": 1, "rho": None}


def test_flags():
    assert present_flag("present") and not present_flag("missing_or_wrong") and not present_flag("contradicted")
    assert faithfulness_pass(4) and faithfulness_pass(5) and not faithfulness_pass(3)


def write_sheet(path, rows):
    cols = ["sample_no", "question", "key_facts", "faithfulness_1to5", "kf1_verdict", "kf2_verdict", "notes"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def judge_rec(no, f, verdicts, status="ok"):
    from pipelines.evaluation.judge_v2 import derive_correctness
    return {"sample_no": no, "status": status, "scores": None if status != "ok" else {
        "faithfulness": {"score": f, "reason": ""}, "key_facts": [{"fact_no": i + 1, "verdict": v} for i, v in enumerate(verdicts)],
        "correctness": derive_correctness(verdicts)}}


def test_read_rater_validates_and_trims_to_fact_count(tmp_path):
    p = tmp_path / "s.csv"
    write_sheet(p, [{"sample_no": 1, "key_facts": "1. a\n2. b", "faithfulness_1to5": "4", "kf1_verdict": "present", "kf2_verdict": "contradicted"},
                    {"sample_no": 2, "key_facts": "1. a", "faithfulness_1to5": "", "kf1_verdict": "", "kf2_verdict": ""}])
    r = ja.read_rater(p)
    assert r[1] == {"faithfulness": 4, "verdicts": ["present", "contradicted"]}
    assert r[2] == {"faithfulness": None, "verdicts": [""]}
    write_sheet(p, [{"sample_no": 1, "key_facts": "1. a", "faithfulness_1to5": "7", "kf1_verdict": "present"}])
    with pytest.raises(ValueError, match="faithfulness_1to5"):
        ja.read_rater(p)
    write_sheet(p, [{"sample_no": 1, "key_facts": "1. a", "faithfulness_1to5": "3", "kf1_verdict": "yes"}])
    with pytest.raises(ValueError, match="kf1_verdict"):
        ja.read_rater(p)


def test_agreement_reports_n_per_metric_and_exclusions():
    rater = {1: {"faithfulness": 5, "verdicts": ["present", "present"]},
             2: {"faithfulness": 2, "verdicts": ["missing_or_wrong", "contradicted"]},
             3: {"faithfulness": 4, "verdicts": ["present"]},
             4: {"faithfulness": None, "verdicts": [""]},               # not rated yet
             5: {"faithfulness": 3, "verdicts": ["present"]}}           # judge failed
    judge = {1: judge_rec(1, 5, ["present", "present"]), 2: judge_rec(2, 4, ["missing_or_wrong", "missing_or_wrong"]),
             3: judge_rec(3, 3, ["missing_or_wrong"]), 5: judge_rec(5, 0, [], status="parse_failed")}
    out = ja.agreement(rater, judge)
    assert out["rows_used"] == 3 and out["excluded_rows"] == {"rater_incomplete": 1, "judge_missing_or_failed": 1}
    assert out["kappa_fact_present_vs_not"]["n"] == 5            # facts: 2 + 2 + 1
    assert out["kappa_faithfulness_pass_ge4"]["n"] == 3
    assert out["spearman_faithfulness"]["n"] == 3 and out["spearman_correctness_derived"]["n"] == 3
    assert out["kappa_fact_present_vs_not"]["observed"] == pytest.approx(0.8)   # one fact differs (sample 3)


def test_run_judge_refuses_without_approval(monkeypatch):
    spec2 = importlib.util.spec_from_file_location("run_judge", pathlib.Path("scripts/run_judge.py"))
    mod = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(mod)
    monkeypatch.setattr("sys.argv", ["run_judge.py", "--role", "judge_groq"])
    with pytest.raises(SystemExit) as e:
        mod.main()
    assert "--approved" in str(e.value)


def test_choose_judge_order_and_eligibility():
    def res(rows, fact, faith):
        return {"rows_used": rows, "kappa_fact_present_vs_not": {"kappa": fact},
                "kappa_faithfulness_pass_ge4": {"kappa": faith}}

    def pick(a, b):
        return ja.choose_judge({"judge_groq": a, "judge_gemini": b}, 25)[0]

    assert pick(res(25, 0.6, 0.1), res(25, 0.5, 0.9)) == "judge_groq"       # fact kappa first
    assert pick(res(25, 0.5, 0.1), res(25, 0.5, 0.9)) == "judge_gemini"     # tie -> faithfulness
    assert pick(res(25, 0.5, 0.5), res(25, 0.5, 0.5)) == "judge_gemini"     # tie -> daily budget
    assert pick(res(24, 0.9, 0.9), res(25, 0.1, 0.1)) == "judge_gemini"     # unfinished judge is out
    assert pick(res(25, None, 0.9), res(25, 0.0, 0.1)) == "judge_gemini"    # undefined ranks last
    assert pick(res(24, 0.9, 0.9), res(20, 0.1, 0.1)) is None


def test_frozen_judge_is_qwen_on_groq():
    from core.config import FROZEN_JUDGE_ROLE, frozen_judge
    assert FROZEN_JUDGE_ROLE == "judge_groq"
    cfg = frozen_judge()
    assert (cfg.provider, cfg.model) == ("groq", "qwen/qwen3.8-27b")
