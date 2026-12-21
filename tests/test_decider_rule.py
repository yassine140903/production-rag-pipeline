import importlib.util
import pathlib

import pytest

spec = importlib.util.spec_from_file_location("decider_rule", pathlib.Path("scripts/decider_rule.py"))
dr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dr)


def row(i, cat, expected, action, turn=1, status="first_try"):
    return {"id": i, "turn": turn, "decider": "x", "category": cat, "expected_action": expected, "action": action, "status": status}


def make(spec_list):
    """spec_list: [(id, category, expected, action)] -> rows keyed (id, 1)"""
    return {(i, 1): row(i, c, e, a) for i, c, e, a in spec_list}


def test_mcnemar_exact_known_values():
    assert dr.mcnemar_exact(0, 0)["p"] == 1.0
    assert dr.mcnemar_exact(5, 5)["p"] == 1.0
    assert dr.mcnemar_exact(0, 5)["p"] == pytest.approx(0.0625)      # 2 * (1/32)
    assert dr.mcnemar_exact(1, 9)["p"] == pytest.approx(0.021484, abs=1e-5)
    assert dr.mcnemar_exact(2, 8)["p"] == pytest.approx(0.109375)


def test_fallback_counts_wrong_and_appears_as_invalid_column():
    r = row("a", "answer_single", "answer", "fallback", status="fallback")
    assert dr.predicted(r) == "invalid" and not dr.correct(r)
    s = dr.summarise({("a", 1): r}, 1)
    assert s["confusion"]["answer_single"]["invalid"] == 1 and s["validity"]["fallback"] == 1


def test_turn2_kept_out_of_turn1_summary():
    rows = {("a", 1): row("a", "clarify", "clarify", "clarify"), ("a", 2): row("a", "clarify", "answer", "answer", turn=2)}
    assert dr.summarise(rows, 1)["n"] == 1
    t2 = dr.turn2_report(rows)
    assert t2["n"] == 1 and t2["correct"] == 1 and t2["expected"] == {"answer": 1, "decline": 0}


def build(local_acts, hosted_acts, cats):
    ids = [f"Q{i:03d}" for i in range(len(cats))]
    exp = {"answer_single": "answer", "answer_multi": "answer", "clarify": "clarify", "decline": "decline"}
    mk = lambda acts: make([(i, c, exp[c], a) for i, c, a in zip(ids, cats, acts)])
    return mk(local_acts), mk(hosted_acts)


CATS = ["answer_single"] * 10 + ["clarify"] * 5 + ["decline"] * 10


def perfect():
    return ["answer"] * 10 + ["clarify"] * 5 + ["decline"] * 10


def test_d10b_ties_go_to_local():
    p = perfect()
    res = dr.d10b(*build(p, p, CATS))
    assert res["verdict"].startswith("LOCAL USED") and not res["check_a_mcnemar_local_worse"]
    assert res["mcnemar"]["n_discordant"] == 0 and res["gap_points_hosted_minus_local"] == 0


def test_d10b_rule_b_gap_over_five_points_rejects():
    p = perfect()
    worse = list(p)
    worse[0] = "decline"; worse[1] = "decline"             # 2/25 = 8 points below, McNemar not significant
    res = dr.d10b(*build(worse, p, CATS))
    assert res["check_b_gap_over_5_points"] and not res["check_a_mcnemar_local_worse"]
    assert res["verdict"].startswith("LOCAL REJECTED")


def test_d10b_exactly_five_points_is_not_a_rejection():
    cats = ["answer_single"] * 20
    local = ["answer"] * 19 + ["decline"]                    # 95%
    hosted = ["answer"] * 20                                 # 100%
    res = dr.d10b(*build(local, hosted, cats))
    assert res["gap_points_hosted_minus_local"] == 5.0 and not res["check_b_gap_over_5_points"]
    assert res["verdict"].startswith("LOCAL USED")


def test_d10b_rule_c_three_fewer_on_clarify_or_decline():
    p = perfect()
    local = list(p)
    for i in (10, 11, 12):
        local[i] = "answer"                                  # 3 clarify rows wrong, overall gap 12 points anyway
    res = dr.d10b(*build(local, p, CATS))
    assert res["check_c_3_fewer_correct"]["clarify"] and res["correct_diff_hosted_minus_local"]["clarify"] == 3
    cats = ["answer_single"] * 40 + ["decline"] * 5           # gap only via decline: 3/45 = 6.7 pts -> (b) too; isolate (c)
    big = ["answer"] * 40 + ["decline"] * 5
    loc = ["answer"] * 40 + ["answer"] * 3 + ["decline"] * 2
    res2 = dr.d10b(*build(loc, big, cats))
    assert res2["check_c_3_fewer_correct"]["decline"] and res2["verdict"].startswith("LOCAL REJECTED")


def test_d10b_rule_a_mcnemar_worse_needs_significance_and_direction():
    cats = ["answer_single"] * 100
    hosted = ["answer"] * 100
    local = ["answer"] * 96 + ["decline"] * 4                # 4 vs 0 discordant: p = 0.125, gap 4 points
    assert not dr.d10b(*build(local, hosted, cats))["check_a_mcnemar_local_worse"]
    local2 = ["answer"] * 95 + ["decline"] * 5               # 5 vs 0: p = 0.0625... gap 5 points (not > 5)
    assert not dr.d10b(*build(local2, hosted, cats))["check_a_mcnemar_local_worse"]
    local3 = ["answer"] * 94 + ["decline"] * 6               # 6 vs 0: p = 0.03125 -> (a) fires (and gap 6 -> (b))
    r3 = dr.d10b(*build(local3, hosted, cats))
    assert r3["check_a_mcnemar_local_worse"] and r3["verdict"].startswith("LOCAL REJECTED")
    # local better: never rejected by (a)
    assert not dr.d10b(*build(hosted, local3, cats))["check_a_mcnemar_local_worse"]


def test_clarify_veto_uninformative_when_both_get_zero():
    cats = ["clarify"] * 4 + ["answer_single"] * 6
    acts = ["answer"] * 4 + ["answer"] * 6
    assert dr.d10b(*build(acts, acts, cats))["clarify_veto_uninformative"]
    ok = ["clarify"] + ["answer"] * 9
    assert not dr.d10b(*build(ok, acts, cats))["clarify_veto_uninformative"]


def test_main_withholds_verdict_when_incomplete(tmp_path, capsys):
    import json
    p = tmp_path / "d.jsonl"
    rec = row("Q001", "answer_single", "answer", "answer")
    rec["decider"] = "local"
    p.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    dr.main(str(p))
    assert "VERDICT WITHHELD" in capsys.readouterr().out
