import json

import pytest
from pydantic import ValidationError

from core.dataset_schema import FRESH_POST, Question, load_questions


def row(**kw):
    base = dict(id="Q001", question="Can I ask for my data?", expected_action="answer_single",
                relevant_articles=["15"], key_facts=["right of access"], missing_info=None,
                source_url="https://example.com/p", intent_id=None, split="test", pair_id=None,
                derived_from=None, uk_flag=False, false_premise=False, multi_intent=False,
                decline_type=None, decline_difficulty=None)
    base.update(kw)
    return base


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
    rows = [row(id="Q001"), row(id="Q002", pair_id="P01"), row(id="Q003", pair_id="P01"),
            row(id="Q004", derived_from="Q001"), row(id="Q005", derived_from=FRESH_POST, split="dev")]
    qs = load_questions(write(tmp_path, rows))
    assert [q.id for q in qs] == ["Q001", "Q002", "Q003", "Q004", "Q005"]


def test_pair_must_share_split(tmp_path):
    rows = [row(id="Q001", pair_id="P01", split="test"), row(id="Q002", pair_id="P01", split="dev")]
    with pytest.raises(ValueError, match="pair P01"):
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
