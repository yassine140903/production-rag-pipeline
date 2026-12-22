"""Agent loop, tools and validator (M6a) with mocked LLMs and a fake search. No network."""
import json
from types import SimpleNamespace

import pytest

from core.llm import LLMResult, ToolCall, Usage
from pipelines.agent import loop, tools, validator
from pipelines.retrieval_v2.passages import map_to_paragraphs

PROMPT_SHA = {1: "df9f31f4dcdfa9adae8fa60515e834ccdae459875ba4add90231f5cfb3a8289e",
              2: "c383b204948455811edcde83e5d3507358ac158eda9af351fd340d9012716ded"}


def chunk(cid, article=None, parent="p", expansion=False):
    article = article or cid
    citation = f"GDPR Article {article}, Expansion (question 1)" if expansion else f"GDPR Article {article}, Paragraph {cid}"
    return SimpleNamespace(chunk_id=str(cid), article_number=article, citation=citation,
                           parent_id=f"{parent}{article}" if parent else None, text=f"text {cid}")


class Search:
    def __init__(self, *pools, by_article=None):
        self.pools, self.queries, self.parents = list(pools), [], None
        self.by_article = by_article or {}

    def paragraphs(self, query, article):
        return self.by_article.get(article, [])

    def ranked(self, query):
        self.queries.append(query)
        return self.pools[min(len(self.queries), len(self.pools)) - 1]

    def context(self, parents):
        self.parents = parents
        return "CONTEXT " + " ".join(str(p[2].article_number) for p in parents)


def reply(name, **args):
    raw = json.dumps(args)
    return LLMResult(text=None, tool_calls=[ToolCall("c", name, raw, args)], raw={}, usage=Usage(1, 1, None, 2),
                     latency_s=0.1, cache_hit=False, provider="x", model="m")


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


POOL = [chunk(i) for i in range(1, 8)]


def run(decider, search=None, w=None, **kw):
    return loop.run_agent("Question?", search or Search(POOL), decider, w or writer(), **kw)


# prompts ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("turn", [1, 2])
def test_prompts_are_pinned(turn):
    assert loop.prompt_sha256(turn) == PROMPT_SHA[turn]


def test_turn2_prompt_has_no_clarification():
    text = loop.load_system_prompt(2)
    assert "user_must_say" not in text and "ask_clarification" not in text and "3. all covered: answer" in text


# tools --------------------------------------------------------------------------------------------

def test_tools_by_turn():
    assert tools.allowed_tools(1) == ("search", "ask_clarification", "decline", "answer")
    assert tools.allowed_tools(2) == ("search", "decline", "answer")
    for schema in tools.tool_schemas(2):
        assert "user_must_say" not in schema["function"]["parameters"]["properties"]["parts"]["items"]["properties"]["label"]["enum"]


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

@pytest.mark.parametrize("result,message", [
    (reply("answer", parts=[]), "non-empty list"),
    (reply("answer"), "non-empty list"),
    (reply("answer", parts=[{"need": "a", "label": "maybe"}]), "not allowed"),
    (reply("answer", parts=[{"need": "", "label": "covered", "article": 1}]), "`need`"),
    (reply("answer", parts=[{"need": "a", "label": "covered"}]), "needs its article"),
    (reply("answer", parts=[covered(99)]), "was not shown"),
    (reply("search", parts=[{"need": "a", "label": "not_found"}], query="q"), "needs a search_query"),
])
def test_invalid_forms(result, message):
    check = validator.validate(result, 1, 2, {1})
    assert not check.form_ok and message in "; ".join(check.errors)


def test_turn2_rejects_user_must_say():
    assert not validator.validate(reply("decline", parts=[{"need": "a", "label": "user_must_say"}], reason="r"), 2, 2, {1}).form_ok


def test_article_given_as_text_is_repaired():
    check = validator.validate(reply("answer", parts=[covered("Article 1(2)")]), 1, 2, {1})
    assert check.ok and check.parts[0]["article"] == 1 and check.repairs


OTHER = {"need": "o", "label": "other_law"}
ASK_PART = {"need": "u", "label": "user_must_say"}


@pytest.mark.parametrize("parts,left,implied", [
    ([covered(), missing(), ASK_PART, OTHER], 2, "decline"),
    ([covered(), missing(), ASK_PART], 2, "ask_clarification"),
    ([covered(), missing()], 2, "search"),
    ([covered()], 2, "answer"),
    ([covered(), missing()], 0, "answer"),
    ([missing()], 0, "decline"),
])
def test_implied_action_order(parts, left, implied):
    assert validator.implied_action(parts, left) == implied


def test_wrong_action_and_missing_argument_keep_a_valid_form():
    wrong = validator.validate(reply("answer", parts=[missing()]), 1, 2, {1})
    assert wrong.form_ok and not wrong.ok and wrong.implied == "search"
    empty = validator.validate(reply("search", parts=[missing()]), 1, 2, {1})
    assert empty.form_ok and not empty.ok and "`query`" in empty.errors[0]


# loop ---------------------------------------------------------------------------------------------

def test_answer_writes_from_the_cited_articles_only():
    search, w = Search(POOL), writer()
    r = run(Decider(reply("answer", parts=[covered(3), covered(1), covered(3)])), search, w)
    assert (r.action, r.outcome, r.writer_articles, r.api_calls) == ("answer", "answer", [3, 1], 1)
    assert [p[2].article_number for p in search.parents] == [3, 1]
    assert "CONTEXT 3 1" in w.messages[1]["content"] and r.text == "An answer."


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
    assert second.count("text 1\n") == 1 and "text 200" in second and "text 20\n" not in second and "text 21" not in second
    assert "Searches left: 1" in second and loop.NO_NEW not in second


def test_earlier_queries_are_listed_with_their_result():
    s1 = reply("search", parts=[missing(query="first")], query="first")
    s2 = reply("search", parts=[missing(query="second")], query="second")
    d = Decider(s1, s2, reply("decline", parts=[OTHER], reason="r"))
    run(d, Search(POOL, POOL[:7], POOL[:5]))
    first, third = d.calls[0][0][1]["content"], d.calls[2][0][1]["content"]
    assert "- Question? (found new passages)" in first
    assert "- Question? (found new passages)\n- first (found new passages)\n- second (no new passages)" in third
    assert d.calls[2][0][0]["content"] == loop.load_system_prompt(1)


def test_no_new_passages_message():
    d = Decider(reply("search", parts=[missing()], query="q"), reply("decline", parts=[OTHER], reason="r"))
    r = run(d, Search(POOL[:5], POOL[:5]))
    assert loop.NO_NEW in d.calls[1][0][1]["content"] and r.decisions[1]["new_articles"] == []


def test_last_decision_still_offers_search_and_answers_partially():
    search_reply = reply("search", parts=[covered(), missing()], query="q")
    d = Decider(search_reply, search_reply, reply("answer", parts=[covered(), missing("the fee.")]))
    r = run(d)
    assert "search" in d.calls[2][1] and "Searches left: 0" in d.calls[2][0][1]["content"]
    assert r.text.endswith("Not covered by the GDPR articles I found: the fee.")
    assert (r.action, r.forced, r.api_calls, len(r.decisions)) == ("answer", 0, 3, 3)


@pytest.mark.parametrize("parts,action", [
    ([missing()], "decline"), ([covered(), missing()], "answer"), ([covered()], "answer"),
    ([OTHER], "decline"), ([ASK_PART], "ask_clarification")])
def test_search_with_none_left_is_forced_from_the_form_without_a_retry(parts, action):
    s = reply("search", parts=[missing()], query="q")
    r = run(Decider(s, s, reply("search", parts=parts, query="again")))
    assert (r.action, r.forced, r.retries, r.api_calls, len(r.decisions)) == (action, 1, 0, 3, 3)
    assert r.decisions[2]["validator"]["status"] == "forced"


def test_search_with_none_left_and_an_invalid_form_still_gets_the_retry():
    s = reply("search", parts=[missing()], query="q")
    r = run(Decider(s, s, reply("search", parts=[], query="x"), reply("search", parts=[missing()], query="x")))
    assert (r.action, r.forced, r.retries, r.api_calls) == ("decline", 1, 1, 4)


def test_retry_then_valid():
    d = Decider(reply("answer", parts=[missing()]), reply("decline", parts=[OTHER], reason="r"))
    r = run(d)
    assert (r.action, r.retries, r.api_calls, r.forced) == ("decline", 1, 2, 0)
    assert r.decisions[0]["validator"]["status"] == "retried"
    assert "not valid" in d.calls[1][0][-1]["content"]


def test_forced_search_uses_the_not_found_query():
    bad = reply("answer", parts=[covered(), missing(query="right to object")])
    search = Search(POOL)
    r = run(Decider(bad, bad, reply("answer", parts=[covered()])), search)
    assert search.queries[1] == "right to object" and r.forced == 1
    assert r.decisions[0]["validator"]["status"] == "forced"


@pytest.mark.parametrize("parts,action,text", [([ASK_PART], "ask_clarification", "u"), ([OTHER], "decline", "o")])
def test_forced_question_and_decline_use_the_need(parts, action, text):
    bad = reply("answer", parts=parts)
    r = run(Decider(bad, bad))
    assert (r.action, r.text, r.forced) == (action, text, 1)


def test_form_invalid_after_retry_is_invalid():
    bad = reply("answer", parts=[])
    r = run(Decider(bad, bad))
    assert (r.action, r.outcome, r.api_calls) == ("invalid", "invalid", 2)


def test_only_one_retry_per_question():
    bad_search = reply("answer", parts=[missing()])
    r = run(Decider(bad_search, reply("search", parts=[missing()], query="q"), reply("answer", parts=[])))
    assert r.action == "invalid" and r.api_calls == 3 and r.retries == 1


def test_turn2_uses_question_plus_reply_and_cannot_ask():
    d, search, w = Decider(reply("answer", parts=[covered()])), Search(POOL), writer()
    run(d, search, w, turn=2, missing_info="It is in France.")
    assert search.queries == ["Question? It is in France."]
    assert d.calls[0][1] == ["search", "decline", "answer"] and "It is in France." in d.calls[0][0][1]["content"]
    assert "Question? It is in France." in w.messages[1]["content"]
    with pytest.raises(ValueError):
        run(d, turn=2)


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
