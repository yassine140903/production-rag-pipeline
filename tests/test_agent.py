"""Agent loop, tools and validator (M6a, form v3 of M6d) with mocked LLMs and a fake search. No network."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from core import config
from core.llm import LLMResult, ToolCall, Usage
from pipelines.agent import loop, tools, validator
from pipelines.retrieval_v2.passages import map_to_paragraphs

PROMPT_SHA = {1: "5e2f04af626f408aaf4eb05a95865daae03f04788266d7b4289984d02520b0a7",
              2: "f5bd4c43ea3d3074bd33221f0bff10812d4d3e147ba308fc0e76d957d1c807dc"}
V1_SHA = {"prompts/agent_decider_v1.md": "df9f31f4dcdfa9adae8fa60515e834ccdae459875ba4add90231f5cfb3a8289e",
          "prompts/agent_decider_v1_turn2.md": "c383b204948455811edcde83e5d3507358ac158eda9af351fd340d9012716ded",
          "prompts/agent_decider_v2.md": "a2320b5dccd3d6ee30af90a4c030917e59ca74e1f91a26b4922960450465c8d5",
          "prompts/agent_decider_v2_turn2.md": "fd216f1434fab005569febce8d2cb38df93c73c1ed78de61eb1f1a0a50b993b3"}


def chunk(cid, article=None, parent="p", expansion=False):
    article = article or cid
    citation = f"GDPR Article {article}, Expansion (question 1)" if expansion else f"GDPR Article {article}, Paragraph {cid}"
    return SimpleNamespace(chunk_id=str(cid), article_number=article, citation=citation,
                           parent_id=f"{parent}{article}" if parent else None, text=body(cid))


def body(cid):
    return f"the rule of paragraph {cid} applies here"


class Search:
    def __init__(self, *pools, by_article=None, b_articles=()):
        self.pools, self.queries, self.parents = list(pools), [], None
        self.b_articles, self.b_queries = list(b_articles), []
        self.by_article = by_article or {}

    def paragraphs(self, query, article):
        return self.by_article.get(article, [])

    def ranked(self, query):
        self.queries.append(query)
        return self.pools[min(len(self.queries), len(self.pools)) - 1]

    def system_b(self, query):
        self.b_queries.append(query)
        return [(f"p{a}", 1.0, chunk(a)) for a in self.b_articles]

    def context(self, parents):
        self.parents = parents
        return "CONTEXT " + " ".join(str(p[2].article_number) for p in parents)


def reply(name, **args):
    args = {"missing_fact": "none", **args}
    return raw_reply(name, json.dumps(args), args)


def raw_reply(name, raw, args=None, error=None):
    return LLMResult(text=None, tool_calls=[ToolCall("c", name, raw, args, error)], raw={}, usage=Usage(1, 1, None, 2),
                     latency_s=0.1, cache_hit=False, provider="x", model="m")


def no_call(text=None, error=None):
    return LLMResult(text=text, tool_calls=[], raw={}, usage=Usage(), latency_s=0.0, cache_hit=False,
                     provider="x", model="m", model_error=error)


class Decider:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, messages, offered):
        self.calls.append((messages, [t["function"]["name"] for t in offered]))
        return self.replies.pop(0)


def writer(text="An answer."):
    def call(messages):
        call.messages = messages
        return LLMResult(text=text, tool_calls=[], raw={}, usage=Usage(1, 1, None, 2), latency_s=0.1,
                         cache_hit=False, provider="x", model="w")
    return call


def covered(article=1, need="a"):
    return {"need": need, "label": "covered", "article": article}


def missing(need="b", query="q2"):
    return {"need": need, "label": "not_found", "search_query": query}


def other(need="the national rule"):
    return {"need": need, "label": "other_law"}


POOL = [chunk(i) for i in range(1, 8)]


@pytest.fixture(autouse=True)
def form_v3(monkeypatch):
    """These tests describe form v3; the frozen default is v1 (D59, tests/test_agent_m6f.py)."""
    monkeypatch.setattr(config, "AGENT_FORM_VERSION", "v3")


def run(decider, search=None, w=None, **kw):
    return loop.run_agent("Question?", search or Search(POOL), decider, w or writer(), **kw)


# prompts ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("turn", [1, 2])
def test_prompts_are_pinned(turn):
    assert loop.prompt_sha256(turn) == PROMPT_SHA[turn]


def test_turn2_prompt_has_no_clarification():
    text = loop.load_system_prompt(2)
    assert "missing_fact" not in text and "ask_clarification" not in text
    assert "3. all parts are covered: answer" in text and "2. any part is not_found: search" in text


def test_turn1_prompt_is_the_v3_text():
    text = loop.load_system_prompt(1)
    assert "First, fill in missing_fact." in text and "2. missing_fact is not \"none\": ask_clarification" in text
    assert text.endswith("Make exactly one tool call. Put missing_fact and your list of parts in its arguments.")


@pytest.mark.parametrize("path", V1_SHA)
def test_earlier_prompts_are_untouched(path):
    raw = open(path, "rb").read().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == V1_SHA[path]


# tools --------------------------------------------------------------------------------------------

def walk(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk(value)


def test_tools_by_turn():
    assert tools.allowed_tools(1) == ("search", "ask_clarification", "decline", "answer")
    assert tools.allowed_tools(2) == ("search", "decline", "answer")
    for turn, has_missing in ((1, True), (2, False)):
        for schema in tools.tool_schemas(turn):
            p = schema["function"]["parameters"]
            assert ("missing_fact" in p["properties"]) is has_missing and "parts" in p["properties"]
            assert set(p["properties"]["parts"]["items"]["properties"]) == {"need", "label", "article", "search_query"}


def test_the_schema_cannot_refuse_a_reply_for_its_content():
    for turn in (1, 2):
        for schema in tools.tool_schemas(turn):
            p = schema["function"]["parameters"]
            for node in walk(p):
                assert not {"enum", "required"} & set(node)
                assert node.get("additionalProperties", True) is True
                if node is not p and "type" in node and isinstance(node["type"], list):
                    assert {"string", "object", "array", "null", "boolean", "number"} <= set(node["type"])


# D50 mapping --------------------------------------------------------------------------------------

def mapped(ranked, by_article=None, shown=frozenset()):
    picked, counts = map_to_paragraphs(ranked, lambda a: (by_article or {}).get(a, []), shown)
    return [c.chunk_id for c in picked], counts


def test_paragraph_chunks_are_used_as_is_up_to_five():
    assert mapped([chunk(i) for i in range(1, 9)])[0] == ["1", "2", "3", "4", "5"]


def test_expansion_and_parent_hits_become_the_articles_best_paragraph():
    ranked = [chunk(1, article=10, expansion=True), chunk(2, article=11, parent=None)]
    by_article = {10: [chunk(101, 10), chunk(102, 10)], 11: [chunk(111, 11)]}
    assert mapped(ranked, by_article) == (["101", "111"], {"expansion": 1, "parent": 1})


def test_an_article_already_listed_is_not_repeated_through_its_expansions():
    ranked = [chunk(101, 10), chunk(1, article=10, expansion=True), chunk(102, 10),
              chunk(2, article=11, expansion=True), chunk(3, article=11, expansion=True)]
    by_article = {10: [chunk(103, 10)], 11: [chunk(111, 11), chunk(112, 11)]}
    assert mapped(ranked, by_article)[0] == ["101", "102", "111"]  # real paragraph hits of article 10 both stay


def test_a_paragraph_hit_already_mapped_is_not_listed_twice():
    assert mapped([chunk(1, article=10, expansion=True), chunk(101, 10)], {10: [chunk(101, 10)]})[0] == ["101"]


def test_shown_paragraphs_give_way_to_the_next_best_unseen():
    by_article = {10: [chunk(101, 10), chunk(102, 10)], 11: [chunk(111, 11)]}
    ranked = [chunk(1, article=10, expansion=True), chunk(2, article=11, expansion=True), chunk(3)]
    assert mapped(ranked, by_article, shown={"101", "111", "3"})[0] == ["102"]


def test_expansion_text_is_never_picked():
    by_article = {10: [chunk(9, article=10, expansion=True)]}
    assert mapped([chunk(1, article=10, expansion=True)], by_article)[0] == []


# validator ----------------------------------------------------------------------------------------

def check(result, turn=1, left=2, passages=None, **kw):
    return validator.validate(result, turn, left, [chunk(1)] if passages is None else passages, **kw)


def rules(c):
    return [r["rule"] for r in c.repairs]


@pytest.mark.parametrize("result,message", [
    (reply("answer", parts=[]), "non-empty list"),
    (reply("answer"), "non-empty list"),
    (reply("answer", parts="covered Art. 1"), "non-empty list"),
    (reply("answer", parts=["a"]), "not an object"),
    (reply("answer", parts=[{"need": "a", "label": "user_must_say"}]), "not allowed"),
    (reply("answer", parts=[{"label": "covered", "article": 1}]), "`need`"),
    (reply("answer", parts=[{"need": "a", "label": "covered"}]), "needs its article"),
    (raw_reply("answer", "{oops", None, "invalid JSON: x"), "not a valid JSON object"),
    (no_call("I think the answer is yes."), "got 0"),
    (no_call(error="Tool call validation failed"), "provider rejected"),
])
def test_broken_replies(result, message):
    c = check(result)
    assert not c.form_ok and c.format_error and message in "; ".join(c.errors)


def test_an_article_never_shown_is_retried_then_turned_into_not_found():
    bad = reply("answer", parts=[{**covered(99, "the fee"), "search_query": "fee"}])
    first = check(bad)
    assert not first.form_ok and not first.format_error and "was not shown" in first.errors[0]
    second = check(bad, lenient=True)
    assert second.form_ok and second.parts == [{"need": "the fee", "label": "not_found", "search_query": "fee"}]
    assert second.implied == "search" and rules(second) == ["covered_not_shown"]


@pytest.mark.parametrize("value,fact,rule", [
    ("none", "none", None),
    ("None.", "none", "missing_fact_none_variant"),
    ("N/A", "none", "missing_fact_none_variant"),
    ("none - the question already says it", "none", "missing_fact_none_variant"),
    ('"none"', "none", "missing_fact_none_variant"),
    ("", "none", "missing_fact_empty"),
    (None, "none", "missing_fact_empty"),
    (False, "none", "missing_fact_empty"),
    ({"fact": "none", "effect": "x"}, "none", "missing_fact_from_object"),
    ({"fact": "where the sender is"}, "where the sender is", "missing_fact_from_object"),
    (["where the sender is"], "where the sender is", "missing_fact_from_list"),
    ("nonexistent consent record", "nonexistent consent record", None),
    ("none of the parties' location", "none of the parties' location", None),
])
def test_missing_fact_values(value, fact, rule):
    c = check(reply("answer", parts=[covered()], missing_fact=value))
    assert c.missing_fact == fact and (rule is None or rule in rules(c))


def test_an_absent_missing_fact_is_counted_separately():
    args = {"parts": [covered()]}
    c = check(raw_reply("answer", json.dumps(args), args))
    assert c.ok and c.missing_fact == "none" and rules(c) == ["missing_fact_absent"]


def test_turn2_ignores_missing_fact():
    c = check(reply("answer", parts=[covered()], missing_fact="where"), turn=2)
    assert c.ok and c.missing_fact is None


@pytest.mark.parametrize("part,clean,rule", [
    ({"need": "a", "label": "Not Found", "search_query": "q"}, {"need": "a", "label": "not_found", "search_query": "q"},
     "normalise_label"),
    ({"need": "a", "label": "other-law"}, {"need": "a", "label": "other_law"}, "normalise_label"),
    (covered("Article 1(2)"), {"need": "a", "label": "covered", "article": 1}, "article_number_from_text"),
    (covered([1]), {"need": "a", "label": "covered", "article": 1}, "article_from_list"),
    ({"label": "not_found", "search_query": "q"}, {"need": "q", "label": "not_found", "search_query": "q"},
     "need_from_search_query"),
])
def test_part_repairs(part, clean, rule):
    c = check(reply("search", parts=[part], query="q"))
    assert c.form_ok and c.parts == [clean] and rule in rules(c)


@pytest.mark.parametrize("parts", [json.dumps([covered()]), covered()])
def test_parts_as_text_or_single_object_are_repaired(parts):
    c = check(reply("answer", parts=parts))
    assert c.ok and c.parts[0]["article"] == 1 and rules(c)[0].startswith("parts_from")


def test_extra_fields_are_ignored():
    c = check(reply("answer", parts=[{**covered(), "quote": "x"}], other_law={"effect": "none"}))
    assert c.ok and c.parts == [{"need": "a", "label": "covered", "article": 1}]


@pytest.mark.parametrize("result,text,rule", [
    (reply("search", parts=[covered(), missing(query="right to object")], query=""), "right to object", "empty_query"),
    (reply("search", parts=[missing(need="the fee", query="")]), "the fee", "empty_query"),
    (reply("ask_clarification", parts=[covered()], missing_fact="where you live.", question=" "),
     "Could you tell me this: where you live?", "empty_question"),
    (reply("decline", parts=[other("the ePrivacy rule")]), "the ePrivacy rule", "empty_reason"),
])
def test_empty_arguments_are_filled_from_the_form(result, text, rule):
    c = check(result)
    assert c.ok and c.text == text and rule in rules(c)


@pytest.mark.parametrize("parts,left,fact,implied", [
    ([covered(), missing(), other()], 2, "where", "decline"),
    ([covered(), missing()], 2, "where", "ask_clarification"),
    ([covered(), missing()], 0, "where", "ask_clarification"),
    ([covered(), missing()], 2, "none", "search"),
    ([covered()], 2, "none", "answer"),
    ([covered(), missing()], 2, None, "search"),
    ([covered(), missing()], 0, None, "answer"),
    ([missing()], 0, None, "decline"),
])
def test_implied_action_order(parts, left, fact, implied):
    assert validator.implied_action(parts, left, fact) == implied


def test_wrong_action_keeps_a_valid_form():
    wrong = check(reply("answer", parts=[missing()]))
    assert wrong.form_ok and not wrong.ok and not wrong.format_error and wrong.implied == "search"


# query cleaning -----------------------------------------------------------------------------------

@pytest.mark.parametrize("raw,cleaned", [
    ("GDPR right to  erasure", "right to erasure"),
    ("consent under the General Data Protection Regulation", "consent under the"),
    ("gdpr's scope", "scope"),
    ("General Data Protection Regulation (GDPR) fines", "fines"),
    ("GDPR", "GDPR"),
    ("general data protection regulation", "general data protection regulation"),
    ("right to object", "right to object"),
])
def test_clean_query(raw, cleaned):
    assert loop.clean_query(raw) == cleaned


def test_followup_queries_are_cleaned_but_never_the_first_search():
    search = Search(POOL)
    s = reply("search", parts=[missing()], query="GDPR right to object")
    d = Decider(s, reply("answer", parts=[covered()]))
    r = loop.run_agent("Is GDPR relevant?", search, d, writer())
    assert search.queries == ["Is GDPR relevant?", "right to object"]
    assert (r.decisions[0]["raw_query"], r.decisions[0]["query"]) == ("GDPR right to object", "right to object")
    assert "- right to object (" in d.calls[1][0][1]["content"]


# loop ---------------------------------------------------------------------------------------------

def test_answer_writes_from_the_cited_articles_only():
    search, w = Search(POOL), writer()
    r = run(Decider(reply("answer", parts=[covered(3), covered(1), covered(3)])), search, w)
    assert (r.action, r.outcome, r.writer_articles, r.api_calls) == ("answer", "answer", [3, 1], 1)
    assert [p[2].article_number for p in search.parents] == [3, 1]
    assert "CONTEXT 3 1" in w.messages[1]["content"] and r.text == "An answer."


def test_writer_context_is_covered_first_then_system_b():
    search = Search(POOL, b_articles=[9, 3, 8, 7, 6, 5])
    r = run(Decider(reply("answer", parts=[covered(3), covered(1)])), search)
    assert r.writer_articles == [3, 1, 9, 8, 7] and [p[2].article_number for p in search.parents] == [3, 1, 9, 8, 7]
    assert search.b_queries == ["Question?"]


def test_writer_context_is_capped_at_five_parents():
    r = run(Decider(reply("answer", parts=[covered(i) for i in range(1, 6)] + [covered(1)])))
    assert r.writer_articles == [1, 2, 3, 4, 5]


def test_writer_abstention_is_a_decline():
    r = run(Decider(reply("answer", parts=[covered()])), w=writer("I cannot answer this based on the available context."))
    assert (r.action, r.outcome) == ("answer", "decline")


def test_search_shows_only_new_paragraph_chunks():
    pool2 = [chunk(1), chunk(20, expansion=True), chunk(21, parent=None), chunk(2), chunk(8), chunk(9)]
    d = Decider(reply("search", parts=[missing(query="erasure")], query="erasure"), reply("answer", parts=[covered(8)]))
    search = Search(POOL, pool2, by_article={20: [chunk(200, article=20)]})
    r = run(d, search)
    assert search.queries == ["Question?", "erasure"]
    assert r.first_search_articles == [1, 2, 3, 4, 5] and r.shown_articles == [1, 2, 3, 4, 5, 20, 8, 9]
    second = d.calls[1][0][1]["content"]
    assert second.count(body(1) + "\n") == 1 and body(200) in second
    assert body(20) not in second and body(21) not in second
    assert "Searches left: 1" in second and loop.NO_NEW not in second


def test_earlier_queries_are_listed_with_their_result():
    s1 = reply("search", parts=[missing(query="first")], query="first")
    s2 = reply("search", parts=[missing(query="second")], query="second")
    d = Decider(s1, s2, reply("decline", parts=[other()], reason="r"))
    run(d, Search(POOL, POOL[:7], POOL[:5]))
    first, third = d.calls[0][0][1]["content"], d.calls[2][0][1]["content"]
    assert "- Question? (found new passages)" in first
    assert "- Question? (found new passages)\n- first (found new passages)\n- second (no new passages)" in third
    assert d.calls[2][0][0]["content"] == loop.load_system_prompt(1)


def test_no_new_passages_message():
    d = Decider(reply("search", parts=[missing()], query="q"),
                reply("decline", parts=[other()], reason="r"))
    r = run(d, Search(POOL[:5], POOL[:5]))
    assert loop.NO_NEW in d.calls[1][0][1]["content"] and r.decisions[1]["new_articles"] == []


def test_last_decision_still_offers_search_and_answers_partially():
    search_reply = reply("search", parts=[covered(), missing()], query="q")
    d = Decider(search_reply, search_reply, reply("answer", parts=[covered(), missing("the fee.")]))
    r = run(d)
    assert "search" in d.calls[2][1] and "Searches left: 0" in d.calls[2][0][1]["content"]
    assert r.text == "An answer." and r.parts_not_found == ["the fee."] and r.searches == 3
    assert (r.action, r.forced, r.api_calls, len(r.decisions)) == ("answer", 0, 3, 3)


@pytest.mark.parametrize("form,action", [
    (dict(parts=[missing()]), "decline"), (dict(parts=[covered(), missing()]), "answer"),
    (dict(parts=[covered()]), "answer"), (dict(parts=[covered(), other()]), "decline"),
    (dict(parts=[covered()], missing_fact="where"), "ask_clarification")])
def test_search_with_none_left_is_forced_from_the_form_without_a_retry(form, action):
    s = reply("search", parts=[missing()], query="q")
    r = run(Decider(s, s, reply("search", query="again", **form)))
    assert (r.action, r.forced, r.retries, r.api_calls, len(r.decisions)) == (action, 1, 0, 3, 3)
    assert r.decisions[2]["validator"]["status"] == "forced"


def test_search_with_none_left_and_an_invalid_form_still_gets_the_retry():
    s = reply("search", parts=[missing()], query="q")
    r = run(Decider(s, s, reply("search", parts=[], query="x"), reply("search", parts=[missing()], query="x")))
    assert (r.action, r.forced, r.retries, r.api_calls) == ("decline", 1, 1, 4)


def test_retry_then_valid():
    d = Decider(reply("answer", parts=[missing()]), reply("decline", parts=[other()], reason="r"))
    r = run(d)
    assert (r.action, r.retries, r.api_calls, r.forced) == ("decline", 1, 2, 0)
    assert r.decisions[0]["validator"]["status"] == "retried"
    assert d.calls[1][0] == d.calls[0][0] + [{"role": "user", "content":
        "Your last reply could not be used: your form calls for search, not answer. "
        "Reply with exactly one tool call that fixes this. Do not write any text."}]


def test_forced_search_uses_the_not_found_query():
    bad = reply("answer", parts=[covered(), missing(query="right to object")])
    search = Search(POOL)
    r = run(Decider(bad, bad, reply("answer", parts=[covered()])), search)
    assert search.queries[1] == "right to object" and r.forced == 1
    assert r.decisions[0]["validator"]["status"] == "forced"


@pytest.mark.parametrize("form,action,text", [
    (dict(parts=[covered()], missing_fact="where the sender is"), "ask_clarification",
     "Could you tell me this: where the sender is?"),
    (dict(parts=[covered(), other("the CCPA rule")]), "decline", "the CCPA rule")])
def test_forced_question_and_decline_text(form, action, text):
    bad = reply("answer", **form)
    r = run(Decider(bad, bad))
    assert (r.action, r.text, r.forced) == (action, text, 1)


def test_covered_not_shown_after_the_retry_searches():
    bad = reply("answer", parts=[covered(99, "the fee")])
    search = Search(POOL)
    r = run(Decider(bad, bad, reply("answer", parts=[covered()])), search)
    assert search.queries[1] == "the fee" and (r.retries, r.forced) == (1, 1)
    assert [x["rule"] for x in r.decisions[0]["validator"]["repairs"]] == ["covered_not_shown"]


@pytest.mark.parametrize("parts,fact,action,outcome", [
    ([covered(), missing()], "none", "answer", "answer"),
    ([missing()], "none", "decline", "decline"),
    ([covered(), other()], "none", "decline", "decline"),
    ([covered(), missing()], "where", "ask_clarification", "clarify")])
def test_a_broken_retry_falls_back_to_the_first_replys_form(parts, fact, action, outcome):
    wrong = reply("answer", parts=parts, missing_fact=fact)       # every one of these forms refuses `answer`
    r = run(Decider(wrong, no_call("no tool")))
    assert (r.action, r.outcome, r.fallback_form, r.api_calls) == (action, outcome, True, 2)
    assert r.decisions[0]["validator"]["status"] == "fallback_form" and r.parts == parts


def test_a_broken_reply_after_the_retry_uses_the_earlier_decisions_form():
    wrong = reply("answer", parts=[covered(), missing()])          # decision 1 spends the retry
    search = reply("search", parts=[covered(), missing()], query="q")
    r = run(Decider(wrong, search, no_call(error="rejected")))
    assert (r.action, r.fallback_form, r.api_calls, len(r.decisions)) == ("answer", True, 3, 2)
    assert r.decisions[1]["validator"]["status"] == "fallback_form" and r.parts_not_found == ["b"]


def test_no_valid_form_at_all_is_invalid():
    bad = reply("answer", parts=[])
    r = run(Decider(bad, bad))
    assert (r.action, r.outcome, r.api_calls, r.fallback_form) == ("invalid", "invalid", 2, False)


def test_only_one_retry_per_question():
    bad_search = reply("answer", parts=[missing()])
    r = run(Decider(bad_search, reply("search", parts=[missing()], query="q"), reply("answer", parts=[])))
    assert r.api_calls == 3 and r.retries == 1 and r.fallback_form


def test_turn2_uses_question_plus_reply_and_cannot_ask():
    d, search, w = Decider(reply("answer", parts=[covered()])), Search(POOL), writer()
    run(d, search, w, turn=2, missing_info="It is in France.")
    assert search.queries == ["Question? It is in France."]
    assert d.calls[0][1] == ["search", "decline", "answer"] and "It is in France." in d.calls[0][0][1]["content"]
    assert d.calls[0][0][0]["content"] == loop.load_system_prompt(2)
    assert "Question? It is in France." in w.messages[1]["content"]
    with pytest.raises(ValueError):
        run(d, turn=2)


def test_turn2_with_the_agents_question():
    d, search, w = Decider(reply("answer", parts=[covered()])), Search(POOL), writer()
    run(d, search, w, turn=2, missing_info="France.", asked="Where are you?")
    assert search.queries == ["Question? Where are you? France."]
    assert "You asked the user: Where are you?\nTheir reply:\nFrance." in d.calls[0][0][1]["content"]
    assert "Question? Where are you? France." in w.messages[1]["content"]


def test_provider_tool_rejection_becomes_a_model_failure(monkeypatch):
    class Rejected(Exception):
        pass
    monkeypatch.setattr(loop.openai, "BadRequestError", Rejected)
    replies = iter([Rejected("tool call validation failed"), reply("answer", parts=[covered()])])

    def decider(messages, offered):
        r = next(replies)
        if isinstance(r, Exception):
            raise r
        return r

    assert run(decider).action == "answer"


# replay of the reply shapes that broke pass 2 ----------------------------------------------------

V2_LAW = {"name": "", "effect": "none"}


def v2_reply(name, **args):
    return raw_reply(name, json.dumps(args), args)


@pytest.mark.parametrize("result", [
    v2_reply("search", parts=[missing()], other_law=V2_LAW, missing_fact="none", query="q"),       # text, not object
    v2_reply("search", parts=[missing()], other_law={"name": "x"}, query="q"),                     # no effect, no fact
    v2_reply("search", parts=[missing()], other_law="none", missing_fact={"fact": "none"}, query="q"),
    v2_reply("search", parts=[missing()], query=""),                                               # empty query
    v2_reply("search", parts=[missing()]),
], ids=["fact-as-text", "missing-fields", "law-as-text", "empty-query", "no-query"])
def test_pass2_shapes_now_accepted(result):
    r = run(Decider(result, reply("answer", parts=[covered()])))
    assert (r.action, r.retries, r.forced, r.decisions[0]["action"]) == ("answer", 0, 0, "search")
    assert r.decisions[0]["query"] == "q2" or r.decisions[0]["query"] == "q"


@pytest.mark.parametrize("broken", [
    no_call(""), no_call('search({"query": "q", "parts": []})'),
    no_call(error="Tool call validation failed: missing properties"),
    raw_reply("search", '{"parts": [', None, "invalid JSON: Expecting value"),
], ids=["no-tool-call", "call-as-text", "rejected-by-provider", "broken-json"])
def test_pass2_shapes_still_broken_are_handled(broken):
    # recovered by the retry
    r = run(Decider(broken, reply("answer", parts=[covered()])))
    assert (r.action, r.retries, r.fallback_form) == ("answer", 1, False) and r.decisions[0]["replies"][0]["format_error"]
    # broken again, on a later decision: the earlier form is used
    s = reply("search", parts=[covered(), missing()], query="q")
    r = run(Decider(s, broken, broken))
    assert (r.action, r.fallback_form) == ("answer", True)
    # broken from the start: invalid, which the endpoint answers with v1
    r = run(Decider(broken, broken))
    assert (r.action, r.fallback_form) == ("invalid", False)


def test_a_failed_quote_no_longer_exists():
    part = {**covered(), "quote": "words ... that are not in the passage"}
    r = run(Decider(reply("answer", parts=[part])))
    assert (r.action, r.retries) == ("answer", 0)


# retry message -----------------------------------------------------------------------------------

def test_retry_wording_is_frozen():
    assert loop.RETRY_MESSAGE == ("Your last reply could not be used: {error}. Reply with exactly one tool call that "
                                  "fixes this. Do not write any text.")


RAW_ERROR = 'Error code: 400 - {"error": {"message": "tool call validation failed: `/parts`"}}'


@pytest.mark.parametrize("result,left,reason", [
    (no_call(error=RAW_ERROR), 2, "the tool call was malformed"),
    (no_call('search({"query": "q"})'), 2, "it had no tool call"),
    (LLMResult(text=None, tool_calls=[ToolCall("a", "answer", "{}", {}), ToolCall("b", "answer", "{}", {})], raw={},
               usage=Usage(), latency_s=0.0, cache_hit=False, provider="x", model="m"), 2, "it had more than one tool call"),
    (raw_reply("answer", "{oops", None, "invalid JSON: x"), 2, "the tool arguments could not be read"),
    (reply("answer", parts=[]), 2, "the list of parts was missing or empty"),
    (reply("answer", parts=["a"]), 2, "part 1 did not have the named fields"),
    (reply("answer", parts=[{"need": "a", "label": '{"x": 1}'}]), 2, "part 1 needs the label covered, not_found or other_law"),
    (reply("answer", parts=[{"label": "covered", "article": 1}]), 2, "part 1 did not say what is needed"),
    (reply("answer", parts=[{"need": "a", "label": "covered"}]), 2, "part 1 is covered but has no article number"),
    (reply("answer", parts=[covered(99)]), 2, "part 1 cites Article 99, which was not shown to you"),
    (reply("search", parts=[covered()], query="q"), 0, "there are no searches left, so your form calls for answer"),
    (reply("lookup", parts=[covered()]), 2, "that tool is not available now, and your form calls for answer"),
    (reply("answer", parts=[missing()]), 2, "your form calls for search, not answer"),
])
def test_every_refusal_has_one_short_reason(result, left, reason):
    assert check(result, left=left).reason == reason
    assert not set('{}`[]"\n') & set(reason)


def test_the_refused_reply_is_not_shown_back_on_either_turn():
    for turn, kw in ((1, {}), (2, {"missing_info": "France."})):
        d = Decider(no_call('search({"query": "secret"})'), reply("answer", parts=[covered()]))
        run(d, turn=turn, **kw)
        retry = d.calls[1][0]
        assert [m["role"] for m in retry] == ["system", "user", "user"] and "secret" not in retry[-1]["content"]
        assert retry[-1]["content"] == loop.RETRY_MESSAGE.format(error="it had no tool call")
