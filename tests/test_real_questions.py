"""Sanity checks on data/real_questions.json (M2 close). Counts follow the labels; if one differs, report it, don't fix the data."""
import collections
import os

import pytest

from core.dataset_schema import action_class, article_number, load_questions

QS = load_questions("data/real_questions.json")
BY_ID = {q.id: q for q in QS}
TEST = [q for q in QS if q.split == "test"]
DEV = [q for q in QS if q.split == "dev"]


def counts(rows):
    return dict(collections.Counter(q.expected_action for q in rows))


def test_test_split_counts():
    assert len(TEST) == 55
    assert counts(TEST) == {"answer_single": 14, "answer_multi": 21, "decline": 12, "clarify": 8}


def test_dev_split_size_and_total():
    assert len(DEV) == 38
    assert len(QS) == 93
    assert counts(DEV) == {"answer_single": 12, "answer_multi": 13, "decline": 11, "clarify": 2}  # Q054, Q081 -> multi (21 Dec dev labels)


def test_hard_declines_in_test():
    hard = sorted(q.id for q in TEST if q.decline_difficulty == "hard")
    assert hard == ["Q035", "Q051", "Q065", "Q067"]


def test_clarify_natural_and_derived():
    clar = [q for q in TEST if q.expected_action == "clarify"]
    assert sorted(q.id for q in clar if q.derived_from is None) == ["Q010", "Q043", "Q057a", "Q071"]
    assert sorted(q.id for q in clar if q.derived_from) == ["Q072", "Q073", "Q074", "Q075"]


def test_pairs():
    p01, p02 = [q for q in QS if q.pair_id == "P01"], [q for q in QS if q.pair_id == "P02"]
    assert sorted(q.id for q in p01) == ["Q019", "Q020"] and {q.split for q in p01} == {"dev"}
    assert sorted(q.id for q in p02) == ["Q023", "Q045"] and {q.split for q in p02} == {"test"}
    for pair in (p01, p02):
        assert len({action_class(q.expected_action) for q in pair}) == 2
    assert {q.pair_id for q in QS} == {None, "P01", "P02"}


def test_every_test_row_with_an_answer_has_relevant_articles():
    for q in TEST:
        if q.expected_action == "decline" or (q.expected_action == "clarify" and q.turn2_action == "decline"):
            assert q.relevant_articles == [], q.id
        else:
            assert q.relevant_articles, q.id


def test_test_clarify_rows_have_missing_info_and_turn2():
    for q in TEST:
        if q.expected_action == "clarify":
            assert q.missing_info and q.missing_info.strip(), q.id
            assert q.turn2_action == ("decline" if q.id == "Q043" else "answer"), q.id
        else:
            assert q.turn2_action is None, q.id


def test_article_numbers_in_range():
    for q in QS:
        for ref in q.relevant_articles:
            assert 1 <= article_number(ref) <= 99, (q.id, ref)


def test_multi_intent_rows_and_part_labels():
    assert sorted(q.id for q in QS if q.multi_intent) == ["Q030", "Q058"]
    assert {f[:2] for f in BY_ID["Q058"].key_facts} == {"a:", "b:", "c:"}
    assert {f[:2] for f in BY_ID["Q030"].key_facts} == {"a:", "b:"}


def test_key_facts_have_no_leading_numbering():
    for q in QS:
        for f in q.key_facts:
            assert not f[:3].strip().rstrip(")").isdigit() and not f.lstrip("abc: ")[:2].rstrip(")").isdigit(), (q.id, f[:20])


def test_export_has_no_internal_columns():
    raw = open("data/real_questions.json", encoding="utf-8").read()
    for word in ("candidate_articles", "original_title", '"notes"'):
        assert word not in raw


def test_uk_flag_and_false_premise():
    assert sum(q.uk_flag for q in QS) == 30
    assert all(q.false_premise is None for q in QS)


@pytest.mark.skipif(os.environ.get("REQUIRE_DEV_LABELS") != "1", reason="dev light labels come before M6; set REQUIRE_DEV_LABELS=1")
def test_dev_rows_are_light_labelled():
    missing = [q.id for q in DEV if q.expected_action in ("answer_single", "answer_multi") and not q.relevant_articles]
    assert not missing, f"dev rows without relevant_articles: {missing}"
