import csv
import importlib.util
import json
import pathlib
import random

import pytest

from core.dataset_schema import Question

spec = importlib.util.spec_from_file_location("make_judge_sample", pathlib.Path("scripts/make_judge_sample.py"))
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)


def q(id, action, arts, split="test", **kw):
    return Question(**dict(id=id, question=f"question {id}", expected_action=action, relevant_articles=arts,
                           key_facts=["fact"] if action != "decline" else [], source_url="https://x.y/z", split=split,
                           uk_flag=False, multi_intent=False,
                           missing_info=("mi" if action == "clarify" else None),
                           decline_type=("out_of_corpus" if action == "decline" else None),
                           decline_difficulty=("easy" if action == "decline" else None), **kw))


def rec(id, turn=1, action="answer", got=(15,), score=1.0, ctx="[Source: Article 15 | Chapter: III]\ntext"):
    return {"id": id, "turn": turn, "v1_action": action, "retrieved_articles": list(got), "top_reranker_score": score,
            "context": ctx, "answer": f"answer {id}", "question_sent": f"sent {id}"}


def build(n_multi=30, n_single=12):
    qs, recs = [], []
    for i in range(n_multi):
        qs.append(q(f"M{i:02d}", "answer_multi", ["15", "17"])); recs.append(rec(f"M{i:02d}", got=(15, 17)))
    for i in range(n_single):
        qs.append(q(f"S{i:02d}", "answer_single", ["15"])); recs.append(rec(f"S{i:02d}", got=(15,)))
    return {x.id: x for x in qs}, recs


def test_pool_excludes_declines_abstentions_clarify_turn1_and_decline_turn2():
    qs = [q("A", "answer_single", ["15"]), q("B", "answer_single", ["15"]), q("D", "decline", []),
          q("C", "clarify", ["6", "7"]), q("E", "clarify", [], turn2_action="decline")]
    by = {x.id: x for x in qs}
    assert ms.in_pool(rec("A"), by["A"])
    assert not ms.in_pool(rec("B", action="decline"), by["B"])           # v1 abstained
    assert not ms.in_pool(rec("D"), by["D"])                             # expected decline
    assert not ms.in_pool(rec("C", turn=1), by["C"])                     # clarify turn 1
    assert ms.in_pool(rec("C", turn=2), by["C"])                         # clarify turn 2 (answer)
    assert not ms.in_pool(rec("E", turn=2), by["E"])                     # Q043-type: turn 2 is a decline


def test_likely_bad_criteria():
    by = {"S": q("S", "answer_single", ["15"]), "M": q("M", "answer_multi", ["15", "17"])}
    assert ms.is_likely_bad(rec("S", got=(15,)), by["S"]) == (False, [])
    assert ms.is_likely_bad(rec("S", got=(1, 2, 3, 4, 5, 15)), by["S"])[1] == ["retrieval_miss"]   # outside top 5
    assert ms.is_likely_bad(rec("S", score=-0.6), by["S"])[1] == ["low_rerank"]
    assert ms.is_likely_bad(rec("S", score=-0.5), by["S"])[0] is False
    assert ms.is_likely_bad(rec("M", got=(15, 17)), by["M"])[1] == ["multi"]


def test_selection_20_20_deterministic_and_judge_free():
    by, recs = build(30, 25)
    s = ms.select_sample(recs, by)
    assert s["taken_likely_bad"] == 20 and s["taken_rest"] == 20 and s["total"] == 40
    assert s == ms.select_sample(list(reversed(recs)), by)               # input order does not matter
    keys = [(i["id"], i["turn"]) for i in s["items"]]
    assert len(set(keys)) == 40
    assert all(i["id"].startswith("M") for i in s["items"] if i["pool"] == "likely_bad")
    assert all(i["id"].startswith("S") for i in s["items"] if i["pool"] == "rest")


def test_short_group_taken_whole_and_other_fills():
    by, recs = build(40, 8)                                              # only 8 'rest'
    s = ms.select_sample(recs, by)
    assert s["rest_available"] == 8 and s["taken_rest"] == 8 and s["taken_likely_bad"] == 32 and s["total"] == 40
    by, recs = build(5, 40)                                              # only 5 'bad'
    s = ms.select_sample(recs, by)
    assert s["taken_likely_bad"] == 5 and s["taken_rest"] == 35 and s["total"] == 40
    by, recs = build(3, 4)                                               # fewer than 40 overall: take all
    assert ms.select_sample(recs, by)["total"] == 7


def test_context_length_report_counts_long_contexts():
    long = "[Source: Article 4 | Chapter: I]\n" + "x" * 5000
    recs = [rec("A", ctx="[Source: Article 15 | Chapter: III]\nshort"), rec("B", ctx=long),
            rec("C", ctx="[Source: A | C]\n" + "y" * 3000 + "\n\n---\n\n[Source: B | C]\n" + "z" * 3000)]
    sample = {"items": [{"id": r["id"], "turn": 1} for r in recs]}
    out = ms.context_length_report(sample, {(r["id"], 1): r for r in recs})
    assert out["n"] == 3 and out["context_over_4000_chars"] == 2 and out["any_parent_article_over_4000_chars"] == 1
    assert out["over_cell_limit_32767"] == 0 and out["max_context_chars"] > 6000


def test_rating_sheet_context_is_full_and_untruncated():
    long = "[Source: Article 4 | Chapter: I]\n" + "x" * 9000
    by = {"A": q("A", "answer_single", ["15"])}
    r = rec("A", ctx=long)
    s = {"items": [{"id": "A", "turn": 1, "pool": "rest", "why": []}]}
    rows = ms.rating_rows(s, {("A", 1): r}, by)
    assert rows[0]["context_given_to_writer"] == long


def test_rating_sheet_is_blind(tmp_path):
    by, recs = build(30, 25)
    s = ms.select_sample(recs, by)
    rows = ms.rating_rows(s, {(r["id"], r["turn"]): r for r in recs}, by)
    assert [r["sample_no"] for r in rows] == list(range(1, 41))
    assert list(rows[0]) == ["sample_no", "question", "relevant_articles", "key_facts", "context_given_to_writer",
                             "answer", "faithfulness_1to5", "kf1_verdict", "notes"]
    assert rows[0]["key_facts"] == "1. fact"
    blob = json.dumps(rows)
    assert "likely_bad" not in blob and "retrieval_miss" not in blob and "low_rerank" not in blob
    assert rows != sorted(rows, key=lambda r: r["answer"])               # not in id/pool order
    order_a = [r["answer"] for r in rows]
    assert order_a == [r["answer"] for r in ms.rating_rows(s, {(r["id"], r["turn"]): r for r in recs}, by)]
    p = tmp_path / "s.csv"
    with p.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    assert len(list(csv.DictReader(p.open(encoding="utf-8-sig")))) == 40


def test_verdict_columns_sized_to_row_with_most_key_facts():
    a = q("A", "answer_single", ["15"])
    b = Question(**{**a.model_dump(), "id": "B", "key_facts": ["f1", "f2", "f3"]})
    by = {"A": a, "B": b}
    s = {"items": [{"id": "A", "turn": 1, "pool": "rest", "why": []}, {"id": "B", "turn": 1, "pool": "rest", "why": []}]}
    rows = ms.rating_rows(s, {("A", 1): rec("A"), ("B", 1): rec("B")}, by)
    assert [c for c in rows[0] if c.startswith("kf")] == ["kf1_verdict", "kf2_verdict", "kf3_verdict"]
    assert all(r["kf1_verdict"] == "" and r["kf3_verdict"] == "" for r in rows)
    assert "correctness_1to5" not in rows[0]
    by_no = {r["sample_no"]: r for r in rows}
    assert any(r["key_facts"] == "1. f1\n2. f2\n3. f3" for r in by_no.values())


def test_numbering_is_shared_and_stable():
    by, recs = build(30, 25)
    s = ms.select_sample(recs, by)
    order = [(i["id"], i["turn"]) for i in ms.numbered_items(s)]
    rows = ms.rating_rows(s, {(r["id"], r["turn"]): r for r in recs}, by)
    assert [r["answer"] for r in rows] == [f"answer {i}" for i, _ in order]
