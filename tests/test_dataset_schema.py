import json

import pytest
from pydantic import ValidationError

from core.dataset_schema import FRESH_POST, DatasetError, Question, load_questions


def row(**kw):
    base = dict(id="Q001", question="Can I ask for my data?", expected_action="answer_single",
                relevant_articles=["15"], key_facts=["right of access"], missing_info=None,
                source_url="https://example.com/p", intent_id=None, split="test", pair_id=None,
                derived_from=None, uk_flag=False, false_premise=False, multi_intent=False,
                decline_type=None, decline_difficulty=None)
    base.update(kw)
    return base


def decline(**kw):
    """A valid decline row (the flip side of a pair)."""
    return row(**{**dict(expected_action="decline", relevant_articles=[], key_facts=[],
                         decline_type="out_of_corpus", decline_difficulty="easy"), **kw})


def test_valid_rows_of_each_action():
    Question(**row())
    Question(**row(expected_action="answer_multi", relevant_articles=["15", "12(3)"]))
    Question(**row(expected_action="clarify", relevant_articles=[], key_facts=[], missing_info="Where do you live?"))
    Question(**row(expected_action="decline", relevant_articles=[], key_facts=[],
                   decline_type="out_of_corpus", decline_difficulty="hard"))


def test_clarify_requires_missing_info():
    for mi in (None, "", "   "):
        with pytest.raises(ValidationError, match="missing_info"):
            Question(**row(expected_action="clarify", missing_info=mi))


def test_non_clarify_rejects_missing_info():
    with pytest.raises(ValidationError, match="missing_info must be None"):
        Question(**row(missing_info="x"))


def test_answer_single_one_article_number_only():
    Question(**row(relevant_articles=["15(1)", "15(3)"]))  # same article number -> single
    with pytest.raises(ValidationError, match="answer_single"):
        Question(**row(relevant_articles=["15", "17"]))
    with pytest.raises(ValidationError, match="answer_single"):
        Question(**row(relevant_articles=[]))


def test_answer_multi_needs_two_article_numbers():
    with pytest.raises(ValidationError, match="answer_multi"):
        Question(**row(expected_action="answer_multi", relevant_articles=["15(1)", "15(3)"]))


def test_decline_requires_type_and_difficulty():
    with pytest.raises(ValidationError, match="decline requires"):
        Question(**row(expected_action="decline", relevant_articles=[], key_facts=[],
                       decline_type="prediction"))
    with pytest.raises(ValidationError, match="decline requires"):
        Question(**row(expected_action="decline", relevant_articles=[], key_facts=[],
                       decline_difficulty="easy"))


def test_decline_fields_optional_in_dev_but_required_in_test():
    Question(**row(expected_action="decline", relevant_articles=[], key_facts=[], split="dev"))
    with pytest.raises(ValidationError, match="decline requires"):
        Question(**row(expected_action="decline", relevant_articles=[], key_facts=[], split="test"))


def test_dev_answer_rows_may_lack_articles_but_not_wrong_ones():
    Question(**row(relevant_articles=[], key_facts=[], split="dev"))
    Question(**row(expected_action="answer_multi", relevant_articles=[], key_facts=[], split="dev"))
    with pytest.raises(ValidationError, match="answer_multi"):
        Question(**row(expected_action="answer_multi", relevant_articles=["15"], split="dev"))


def test_false_premise_is_optional():
    r = row()
    del r["false_premise"]
    assert Question(**r).false_premise is None


def test_turn2_action_defaults_and_is_clarify_only():
    c = Question(**row(expected_action="clarify", relevant_articles=["6", "7"], missing_info="x"))
    assert c.turn2_action == "answer"
    d = Question(**row(expected_action="clarify", relevant_articles=[], missing_info="x", turn2_action="decline"))
    assert d.turn2_action == "decline"
    with pytest.raises(ValidationError, match="turn2_action must be None"):
        Question(**row(turn2_action="answer"))
    with pytest.raises(ValidationError, match="turn 2 is a decline"):
        Question(**row(expected_action="clarify", relevant_articles=["6"], missing_info="x", turn2_action="decline"))


def test_non_decline_rejects_decline_fields():
    with pytest.raises(ValidationError, match="must be None unless"):
        Question(**row(decline_type="prediction"))
    with pytest.raises(ValidationError, match="must be None unless"):
        Question(**row(decline_difficulty="easy"))


def test_test_split_answers_need_key_facts_but_dev_does_not():
    with pytest.raises(ValidationError, match="key_facts"):
        Question(**row(key_facts=[]))
    Question(**row(key_facts=[], split="dev"))


@pytest.mark.parametrize("ref", ["15", "12(3)", "5(1)(c)", "99", "1"])
def test_valid_article_refs(ref):
    Question(**row(relevant_articles=[ref]))


@pytest.mark.parametrize("ref", ["0", "100", "150", "05", "Art. 15", "15()", "15(1", "5(1)c", "", "15 (1)", "-3"])
def test_invalid_article_refs(ref):
    with pytest.raises(ValidationError, match="invalid article"):
        Question(**row(relevant_articles=[ref]))


def test_source_url_must_be_http():
    for bad in ("ftp://x.com/a", "example.com", "", "javascript:alert(1)"):
        with pytest.raises(ValidationError, match="source_url"):
            Question(**row(source_url=bad))
    Question(**row(source_url="http://example.com"))


def test_unknown_field_and_bad_enums_rejected():
    with pytest.raises(ValidationError):
        Question(**row(extra_field=1))
    with pytest.raises(ValidationError):
        Question(**row(split="silver"))
    with pytest.raises(ValidationError):
        Question(**row(expected_action="maybe"))


# ------------------------------------------------------------------ loader / groups

def write(tmp_path, rows):
    p = tmp_path / "q.json"
    p.write_text(json.dumps(rows), encoding="utf-8")
    return p


def test_load_questions_ok(tmp_path):
    rows = [row(id="Q001"), row(id="Q002", pair_id="P01"), decline(id="Q003", pair_id="P01"),
            row(id="Q004", derived_from="Q001"), row(id="Q005", derived_from=FRESH_POST, split="dev")]
    qs = load_questions(write(tmp_path, rows))
    assert [q.id for q in qs] == ["Q001", "Q002", "Q003", "Q004", "Q005"]


def test_pair_must_share_split(tmp_path):
    rows = [row(id="Q001", pair_id="P01", split="test"), decline(id="Q002", pair_id="P01", split="dev")]
    with pytest.raises(ValueError, match="pair P01.*spans splits"):
        load_questions(write(tmp_path, rows))


def test_derived_row_must_share_split_with_source(tmp_path):
    rows = [row(id="Q001", split="test"), row(id="Q002", derived_from="Q001", split="dev")]
    with pytest.raises(ValueError, match="derived from Q001"):
        load_questions(write(tmp_path, rows))


def test_derived_from_unknown_row_and_duplicate_ids(tmp_path):
    with pytest.raises(ValueError, match="not a row id"):
        load_questions(write(tmp_path, [row(id="Q002", derived_from="Q999")]))
    with pytest.raises(ValueError, match="duplicate id"):
        load_questions(write(tmp_path, [row(id="Q001"), row(id="Q001")]))


def test_loader_rejects_non_list(tmp_path):
    with pytest.raises(ValueError, match="list"):
        load_questions(write(tmp_path, {"a": 1}))


# ------------------------------------------------------------------ one report with every problem (fix 8)

def test_loader_reports_all_row_errors_with_ids_and_fields(tmp_path):
    rows = [row(id="Q001"),
            row(id="Q002", expected_action="clarify", missing_info=None),
            row(id="Q003", source_url="ftp://x"),
            row(id="Q004", relevant_articles=["150"]),
            "not an object",
            row(id="Q005", surprise=1)]
    with pytest.raises(DatasetError) as e:
        load_questions(write(tmp_path, rows))
    probs = e.value.problems
    assert any(p.startswith("Q002: (row): clarify requires a non-empty missing_info") for p in probs)
    assert any(p.startswith("Q003: source_url: source_url must be an http(s) URL") for p in probs)
    assert any(p.startswith("Q004: relevant_articles: invalid article reference") for p in probs)
    assert any(p.startswith("row 5: (row): expected a JSON object") for p in probs)
    assert any(p.startswith("Q005: surprise:") for p in probs)
    assert not any(p.startswith("Q001") for p in probs)
    assert len(probs) == 5 and "5 problem(s)" in str(e.value)


def test_group_problems_are_added_to_the_same_report(tmp_path):
    rows = [row(id="Q001", source_url="nope"),                       # row error
            row(id="Q002", pair_id="P01", split="test"),             # pair problems below
            decline(id="Q003", pair_id="P01", split="dev"),
            row(id="Q004", derived_from="Q999")]
    with pytest.raises(DatasetError) as e:
        load_questions(write(tmp_path, rows))
    text = "\n".join(e.value.problems)
    assert "Q001: source_url" in text
    assert "pair P01: split: pair spans splits" in text
    assert "Q004: derived_from: 'Q999' is not a row id" in text
    assert len(e.value.problems) == 3


def test_group_check_runs_on_valid_rows_only(tmp_path):
    # Q002 is invalid, so it is left out of the group check; it must not raise a bogus "pair of one" for Q001.
    rows = [row(id="Q001", pair_id="P01"), row(id="Q002", pair_id="P01", source_url="bad")]
    with pytest.raises(DatasetError) as e:
        load_questions(write(tmp_path, rows))
    assert any(p.startswith("Q002: source_url") for p in e.value.problems)
    assert any("pair P01: pair_id: a pair is exactly two rows" in p for p in e.value.problems)


# ------------------------------------------------------------------ new group / row rules (fix 9)

def test_pair_with_same_expected_action_is_an_error(tmp_path):
    rows = [row(id="Q001", pair_id="P01"), row(id="Q002", pair_id="P01")]
    with pytest.raises(DatasetError, match=r"pair P01: expected_action: Q001 \(answer_single\) and Q002 \(answer_single\) are both 'answer'"):
        load_questions(write(tmp_path, rows))


def _multi(**kw):
    return row(**{**dict(expected_action="answer_multi", relevant_articles=["15", "17"],
                         key_facts=["a: access", "b: erasure"]), **kw})


def test_pair_answer_single_vs_answer_multi_is_not_a_flip(tmp_path):
    rows = [row(id="Q001", pair_id="P01"), _multi(id="Q002", pair_id="P01")]
    with pytest.raises(DatasetError, match=r"Q001 \(answer_single\) and Q002 \(answer_multi\) are both 'answer'"):
        load_questions(write(tmp_path, rows))


def test_pair_answer_multi_vs_answer_multi_is_not_a_flip(tmp_path):
    rows = [_multi(id="Q001", pair_id="P01"), _multi(id="Q002", pair_id="P01")]
    with pytest.raises(DatasetError, match="both 'answer'"):
        load_questions(write(tmp_path, rows))


@pytest.mark.parametrize("a,b", [
    (lambda: row(id="Q001", pair_id="P01"), lambda: decline(id="Q002", pair_id="P01")),
    (lambda: _multi(id="Q001", pair_id="P01"), lambda: decline(id="Q002", pair_id="P01")),
    (lambda: row(id="Q001", pair_id="P01"),
     lambda: row(id="Q002", pair_id="P01", expected_action="clarify", relevant_articles=[], key_facts=[], missing_info="which law?")),
    (lambda: decline(id="Q001", pair_id="P01"),
     lambda: row(id="Q002", pair_id="P01", expected_action="clarify", relevant_articles=[], key_facts=[], missing_info="which law?")),
])
def test_pairs_that_flip_the_action_class_are_fine(tmp_path, a, b):
    assert len(load_questions(write(tmp_path, [a(), b()]))) == 2


def test_two_declines_or_two_clarifies_are_not_a_flip(tmp_path):
    with pytest.raises(DatasetError, match="both 'decline'"):
        load_questions(write(tmp_path, [decline(id="Q001", pair_id="P01"), decline(id="Q002", pair_id="P01")]))
    c = lambda i: row(id=i, pair_id="P01", expected_action="clarify", relevant_articles=[], key_facts=[], missing_info="x")  # noqa: E731
    with pytest.raises(DatasetError, match="both 'clarify'"):
        load_questions(write(tmp_path, [c("Q001"), c("Q002")]))


def test_pair_that_flips_the_action_is_fine(tmp_path):
    rows = [row(id="Q019", pair_id="P01"), decline(id="Q020", pair_id="P01")]
    assert len(load_questions(write(tmp_path, rows))) == 2


def test_pair_id_with_one_row_is_an_error(tmp_path):
    with pytest.raises(DatasetError, match="pair P09: pair_id: a pair is exactly two rows .*found 1: Q001"):
        load_questions(write(tmp_path, [row(id="Q001", pair_id="P09")]))


def test_pair_id_with_three_rows_is_an_error(tmp_path):
    rows = [row(id="Q001", pair_id="P01"), decline(id="Q002", pair_id="P01"), row(id="Q003", pair_id="P01")]
    with pytest.raises(DatasetError, match="found 3"):
        load_questions(write(tmp_path, rows))


def test_multi_intent_test_rows_need_labelled_key_facts():
    ok = row(multi_intent=True, expected_action="answer_multi", relevant_articles=["15", "17"],
             key_facts=["a: access is free", "b: erasure within a month", "c: third part"])
    assert Question.model_validate(ok)
    for facts in (["a: ok", "no label"], ["access is free"], ["A: capital letter"], ["ab: two letters"]):
        with pytest.raises(ValidationError, match="labelled per part"):
            Question.model_validate({**ok, "key_facts": facts})


def test_multi_intent_label_rule_is_for_the_test_split_only():
    dev = row(multi_intent=True, split="dev", expected_action="answer_multi", relevant_articles=["15", "17"],
              key_facts=["unlabelled fact"])
    assert Question.model_validate(dev)


def test_clarify_requires_non_empty_missing_info_d2():
    for bad in (None, "", "   "):
        with pytest.raises(ValidationError, match="clarify requires a non-empty missing_info"):
            Question.model_validate(row(expected_action="clarify", relevant_articles=[], key_facts=[], missing_info=bad))
