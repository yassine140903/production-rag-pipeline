# How it works

The full technical description of the GDPR Assistant: how each part works, why it was built that way, how it was tested, and what went wrong. For the short version, see the [README](../README.md).

**Contents**

1. [The problem](#1-the-problem)
2. [Architecture](#2-architecture)
3. [The knowledge base](#3-the-knowledge-base)
4. [Baseline](#4-baseline)
5. [Better retrieval](#5-better-retrieval)
6. [Router](#6-router)
7. [Agent](#7-agent)
8. [The real-question dataset](#8-the-real-question-dataset)
9. [Checking the judge](#9-checking-the-judge)
10. [How the systems were compared](#10-how-the-systems-were-compared)
11. [Results](#11-results)
12. [Failure analysis](#12-failure-analysis)
13. [Serving and monitoring](#13-serving-and-monitoring)
14. [What went wrong along the way](#14-what-went-wrong-along-the-way)
15. [Limits and next steps](#15-limits-and-next-steps)

---

## 1. The problem

People describe situations: *"My clinic sent my results to another patient."* The law uses its own terms: *"personal data breach"*. A system that answers GDPR questions has to connect the two, use the right articles, and notice when it should not answer.

The first version of this project looked good on its own test set. That set was written by a model, and nobody had checked the judge that scored it. The second version asks two questions:

- Does the system work on questions from real people?
- Does an agent do better than a simple pipeline?

For each question, there are three correct behaviours:

| Action | When it is correct |
|---|---|
| **Answer** | The GDPR articles contain the rule, even if the answer depends on a stated condition |
| **Ask** | One missing fact would change the answer, and nothing in the question hints at it |
| **Decline** | The deciding rule is outside the GDPR articles, for example cookie rules, national law or California law |

## 2. Architecture

One FastAPI application holds all the logic. Two search stores and two monitoring services run next to it.

```mermaid
flowchart TB
    U[User or test page] --> API[FastAPI :8000]
    API --> QD[(Qdrant<br/>vectors)]
    API --> ES[(Elasticsearch<br/>keywords and full articles)]
    API --> G[Groq<br/>writer and judge]
    API --> C[Cloudflare Workers AI<br/>agent decisions]
    P[Prometheus] -->|reads /metrics| API
    GR[Grafana] --> P
```

**Why one application and not microservices?** The parts share the same models and database clients, and the corpus is small. Separate services would add network calls and duplicated models, without a scaling need.

**Models**

| Role | Model | Where it runs |
|---|---|---|
| Embeddings, Baseline | `all-MiniLM-L6-v2` | Locally, on CPU |
| Embeddings, Better retrieval and Agent | `BAAI/bge-small-en-v1.5` | Locally, on CPU |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Locally, on CPU |
| Writer, in every system | `gpt-oss-120b` | Groq |
| Decisions, Router and Agent | `gpt-oss-20b` | Cloudflare Workers AI |
| Judge | `qwen3.8-27b` | Groq |

One principle guides the design: **the model decides only what needs judgement, and code does the rest.** Fetching articles, counting searches and checking citations are plain Python.

## 3. The knowledge base

The source is the official HTML of the GDPR from EUR-Lex. HTML was chosen over PDF because its tags mark chapters, articles and paragraphs directly. The file also contains two other EU directives, which the parser leaves out.

Only the 99 articles are indexed. The recitals are not.

**Search small, return big.** The system searches paragraphs, because a paragraph usually holds one rule. It then gives the writer the *full article*, because a rule often depends on the text around it.

| | Baseline index | Better retrieval index |
|---|---|---|
| Paragraph chunks | 389 | 567 |
| Descriptions and likely questions | – | 512 |
| Vectors in Qdrant | 389 | 1,079 |
| Full articles, kept in Elasticsearch only | 99 | 99 |
| Documents in Elasticsearch | 488 | 1,178 |

## 4. Baseline

1. **Preprocessing.** If the question names an article ("Article 17"), keyword search is limited to it.
2. **Two searches.** Dense search finds paragraphs with a similar meaning. BM25 finds paragraphs that share words. Each returns 20.
3. **Merging.** Reciprocal Rank Fusion (RRF, k = 60) combines the lists by *rank*, because the two scores are on different scales. The best 20 stay.
4. **Reranking.** A cross-encoder reads the question and each paragraph together. This is slower but more precise, so it only sees those 20.
5. **Context.** Paragraphs are grouped by article, and up to 5 full articles go to the writer.
6. **Writing.** The writer must use only these articles, cite them, and say so when they do not contain the answer.

## 5. Better retrieval

It keeps the same steps and changes four things.

### What changed

**1. Article ranking.** The Baseline added up the reranker scores of each article's paragraphs. Those scores are often negative, so an article with *more* matching paragraphs could rank *lower*. In 8 of the 35 answerable test questions, the top-ranked article never reached the writer. Articles are now ranked by the sum of 1/rank of their paragraphs.

**2. Chunk length.** The first embedding model reads at most 256 tokens. In 17 of the 389 paragraphs, everything after that was invisible to dense search. The worst case was Article 4, which holds the definitions in one long paragraph. Long paragraphs are now split at natural points, and Article 4 became 26 separate definitions.

**3. Everyday descriptions.** Each article gets a plain-language description and 3 to 5 questions a user might ask. A language model wrote them from the article text only, and a separate pass checked them. They are used for searching only: a match counts for the article, and the writer never sees them. The technique is known as doc2query.

**4. Embedding model.** `bge-small-en-v1.5` replaced `all-MiniLM-L6-v2`.

### How each change was chosen

Changes were tested one at a time on 25 development questions, which need 45 articles in total. The rule was fixed first: keep a change only if at least 2 more needed articles reach the writer.

| Change | Articles reaching the writer (of 45) | Kept? |
|---|---|---|
| Ranking fix and chunk splitting | 14 → 17 | Yes |
| 64 candidates instead of 20 | 17 → 13 | No |
| No reranker | 17 → 14 | No |
| More weight on BM25 | 17 → 12 | No |
| Other RRF values (10, 30, 100) | 17 → 17 | No |
| BM25 synonyms | 18 → 16 | No |
| Everyday descriptions | 18 → 20 | Yes |
| New embedding model | 20 → 24 | Yes |
| Larger reranker (`bge-reranker-base`) | 24 → 21 | No |

Each step is compared with its own starting point, so the numbers do not always continue from the row above. Details are in `eval_runs/m4/TUNING.md`.

### Effect

Average share of the needed articles that reach the writer:

| Questions | Baseline | Fixes 1 and 2 only | Better retrieval |
|---|---|---|---|
| Real test questions (35) | 32.4% | 47.4% | **49.5%** |
| After a clarification (7) | 11.9% | 23.8% | **38.1%** |
| Model-written gold set (35) | 70.0% | **86.2%** | 82.9% |

On the test questions, most of the gain comes from the two fixes, not from the new model. About half of the needed articles still do not reach the writer.

## 6. Router

The Router adds one model call before the answer. It reads the question and the retrieved paragraphs, then chooses `answer`, `ask` or `decline`. If it chooses `answer`, it reuses Better retrieval's answer.

It exists as a control. Comparing the Agent directly with Better retrieval would mix two changes: *choosing an action* and *searching again*. The Router has only the first.

## 7. Agent

### The loop

```mermaid
flowchart TB
    Q[Question] --> S1[Code runs the first search]
    S1 --> F[Model fills in the form<br/>and picks an action]
    F --> V{Code checks<br/>the reply}
    V -->|broken or contradictory| R[One retry per question]
    R --> F
    V -->|search| S2[New search<br/>at most 2]
    S2 --> F
    V -->|answer| W[Writer gets full articles]
    V -->|ask| A[Question to the user]
    V -->|decline| D[Decline]
```

At most 3 searches, 3 decisions and 1 retry per question.

### The form

Before acting, the model splits the question into the parts it needs to answer and gives each part one label. The labels decide the action, in this order:

| Label | Meaning | Action |
|---|---|---|
| `other_law` | A law outside the GDPR decides this part | Decline |
| `user_must_say` | The answer depends on a fact only the user knows | Ask |
| `not_found` | Probably in the GDPR, but not in the paragraphs shown | Search again |
| `covered` | A paragraph shown answers it (the article number is required) | Answer, if every part is covered |

When no searches are left, the agent answers if at least one part is covered, and lists the missing parts separately. Otherwise it declines.

The form is part of the same model call, so it costs no extra request. It also makes failures readable, because it shows which part went wrong.

### What the code checks

- The action matches the form. If it still does not match after the retry, the code takes the action the form implies.
- Every article marked `covered` was really shown to the model.
- Each search shows up to 5 paragraphs the model has not seen yet, so it reads at most 15.

The code **cannot** tell whether a `covered` article is the *right* one. That turned out to be a real weakness (section 12).

### What the writer receives

The covered articles come first. The remaining places, up to 5 articles, are filled from Better retrieval's ranking for the same question.

### After a clarification

The server stores nothing. The client sends back the original question, the agent's question and the user's reply. The agent can then only answer or decline, so it cannot keep asking.

### Why no framework

LangGraph was considered. The flow is one short loop with no stored state, so a framework would add a dependency without removing much code. The cost is that the project does not show experience with a popular tool.

### Choosing the prompt

Each version ran on 20 development questions. Always answering scores 13 on them.

| Version | Correct actions | What happened |
|---|---|---|
| Prompt 1 | 13/20 | Never asked, and marked parts as covered too easily |
| Prompt 2: copied quotes and more fields | 9/20 | Too complex: 9 replies were unusable |
| Prompt 3: a simple "missing fact" field | 9/20 | Asked far too often |
| Prompt 1, rerun with the looser format made for prompt 3 | 8/20 | 7 replies were unusable |
| **Prompt 1, original format, final code** | **17/20** | Frozen |

The final run happened because the looser format had probably broken prompt 1. By the rule in place, prompt 3 would have been frozen. That rule was changed *after* seeing development results, for one last run. The test set was not involved.

The 17/20 was then checked once on 17 held-out questions: **12/17, against 14/17 for always answering.** The development score was too good, and the agent was not changed after that.

### Local or hosted model

A small model running on a laptop (Nemotron E4B) was compared with `gpt-oss-20b` on the Router's task. It got 37 of 55 actions right, against 42. The rule was fixed in advance: reject the local model if it is more than 5 points behind. It was 9 points behind.

## 8. The real-question dataset

**Collection.** 93 questions from Law Stack Exchange, Reddit and Mumsnet. Each one is paraphrased, and its source link is kept. Questions were used only if every part came from the person who asked.

**Labels.** Each test question has its expected action, the articles it needs, and its *key facts*: statements without which the answer would be wrong or incomplete. Claude drafted the labels, and I decided each one. Facts about national laws were checked against official sources.

**Split.** 55 questions for the test and 38 for development, chosen at random with a fixed seed within each category. Related questions always stay on the same side.

| Test questions | Count |
|---|---|
| Answer from one article | 14 |
| Answer from several articles | 21 |
| Ask for a missing fact | 8 (4 natural, 4 derived) |
| Decline | 12 (2 easy, 6 medium, 4 hard) |

- **Derived** questions were made by removing one deciding fact from a real question, because people rarely post questions with exactly one gap.
- **Hard** declines sound like GDPR questions and name no other law.

The labelling rules are in `data/DATASET.md`.

## 9. Checking the judge

A language model scores the answers, so its scores were compared with mine before being used.

**Method.** I rated 25 answers without seeing the judge's scores. While I rated, Claude explained the legal texts and turned my marks on each claim into the 1 to 5 faithfulness score. Most of the 25 were chosen because they were likely to be bad, so the judge was mainly checked on weak answers.

| | Agreement (Cohen's κ) | Judge passes | I pass |
|---|---|---|---|
| Key fact present? (66 facts) | **0.49**, moderate | – | – |
| Faithful to the sources? (25 answers) | **0.19**, very low | 56% | 12% |

κ measures agreement beyond chance: 0 means no better than chance, and 1 means perfect agreement.

**Consequence.** Key facts are the main metric. Faithfulness is reported, but never used to say that one system beats another.

A second candidate, Gemma 4 31B, was dropped before any agreement was computed: half of the rows it tried failed, mostly because the service was unavailable.

## 10. How the systems were compared

- **One change per step:** Baseline → Better retrieval → Router → Agent.
- **The same writer and the same judge** for every system.
- **Key facts:** the share of required facts present in the answer. An answerable question left unanswered counts as zero, so a system cannot gain by skipping hard questions.
- **Actions:** answer, ask or decline. If the writer says it cannot answer, that counts as a decline.
- **"Always answer"** is shown next to every action score. It gets 35 of 55 without any intelligence, so a score near 35 means little.
- **Fixed before the agent's test run:** two main comparisons, an exact sign test for key facts, McNemar's test for actions, and the wording "no measured difference" unless p < 0.05.

The Agent ran on the test set once.

## 11. Results

### Main comparisons

| | Agent | Compared with | Questions better / worse | p |
|---|---|---|---|---|
| Key facts (35 questions, 91 facts) | 45 | Better retrieval: 39 | 9 / 5 | 0.42 |
| Actions (55 questions) | 36 | Router: 35 | 5 / 4 | 1.00 |

**No measured difference in either.** This does not prove that the agent is useless. With 14 questions that differ, it would have needed about 12 better and 2 worse.

### Correct actions by category

| | n | Baseline | Better retrieval | Router | Agent | Always answer |
|---|---|---|---|---|---|---|
| One article | 14 | 8 | 10 | 10 | 10 | 14 |
| Several articles | 21 | 17 | 18 | 18 | 19 | 21 |
| Ask | 8 | 0 | 0 | 0 | 0 | 0 |
| Decline | 12 | 10 | 5 | 7 | 7 | 0 |
| **All** | 55 | 35 | 33 | 35 | 36 | 35 |
| After a clarification | 7 | 5 | 5 | 5 | 3 | 7 |

### Key facts present

| | Baseline | Better retrieval | Router | Agent |
|---|---|---|---|---|
| One article (31 facts) | 12 | 16 | 16 | 18 |
| Several articles (60 facts) | 12 | 23 | 23 | 27 |
| **All (91 facts)** | 24 | 39 | 39 | 45 |

### Needed articles found (of 62)

| | Baseline | Better retrieval | Agent |
|---|---|---|---|
| After the first search | – | – | 27 |
| After all searches | – | – | **41** |
| Reached the writer | 16 | 27 | 33 |

The extra searches find more. The agent also sees more paragraphs, so part of this gain is mechanical.

### Cost

| Per question | Baseline | Better retrieval | Router | Agent |
|---|---|---|---|---|
| Model calls | 1.00 | 1.00 | 1.95 | 3.00 |
| Tokens | 2,894 | 3,231 | 4,315 | 6,965 |
| Median model time | 1.3 s | 1.1 s | 1.9 s | 3.4 s |

**Conclusion:** Better retrieval is the default. It brings most of the gain for one model call.

## 12. Failure analysis

The rows behind this section are in `eval_runs/m7/FAILURES.md`.

### Where the agent's 6 extra key facts come from

| Source | Facts |
|---|---|
| Extra searches brought a needed article to the writer (5 questions) | +8 |
| Both systems sent the same set of articles, but the answers differ (4 questions) | +3 |
| The agent picked a better article from the first search (1 question) | +1 |
| A weaker answer (1 question) | −1 |
| The agent did not answer (3 questions) | −5 |
| **Total** | **+6** |

Extra searching helps. Failing to answer loses much of that gain, and the +3 may be chance.

### Wrong declines

The agent declined 18 times, 14 of them because it ran out of searches. 9 of those 14 were wrong:

- On 5, the search never found a needed article.
- On 4, a needed article was shown, but the agent did not see that it answered the question.

### Everyday words against legal words

For three questions, the needed article was followed through every step.

| Question | Everyday words | Legal words |
|---|---|---|
| CCTV photo sent to an employer (Article 5) | Not among the 20 candidates | 1st, with "purpose limitation" |
| Clinic sent results to another patient (Article 34) | 11th after reranking | 1st, with "personal data breach" |
| Husband allowed to watch workplace CCTV (Article 5) | Never a candidate, in 6 searches | Not tried |

The models and the index were the same, and only the words changed. In the third case, dense search did not have Article 5 in its first 100 results for 5 of the 6 searches. These questions were chosen because they had failed, so they explain the problem but do not measure how common it is.

![Test page, Agent selected, asked in everyday words whether a clinic that sent test results to another patient must say so and pay compensation. The decider's reply was invalid, so the fallback answered. It cites Articles 14, 82 and 80, not Article 34. One search is listed: the question itself.](images/clinic-everyday.png)

![Test page, Agent selected, asked the same in legal words, naming a personal data breach and its communication. The agent asks whether the breach is likely to result in a high risk, and gives no answer and no cited articles. Two searches are listed: the question, then "compensation breach personal data".](images/clinic-legal.png)

### Hard declines

The Baseline declined all 4 hard questions correctly, and Better retrieval none. The likely reason is uncomfortable: the Baseline declined because it found nothing useful, not because it understood the limit. Better search finds a *related* article, such as Article 22 for a UK case that UK law decides, and the writer then answers.

### Clarification

No system asked on any of the 8 questions that needed it. The agent asked twice on other questions, and both times it asked for a legal view or an opinion, not for a fact. In manual use it was not consistent on very vague questions: it asked on "Are they allowed to do that?" but answered "Can they keep it?" and "Do they have to delete it?" at once.

## 13. Serving and monitoring

**API**

| Endpoint | Behaviour |
|---|---|
| `POST /query` | Better retrieval, or the Baseline with `QUERY_SYSTEM=baseline` |
| `POST /agent/query` | The Agent. If its result is unusable, Better retrieval answers instead |
| `POST /eval/run` | Scores the system being served on the gold set |
| `GET /health` | State of the search stores, and which system is served |
| `GET /metrics` | Prometheus metrics |
| `/` | A small page for trying both systems |

The two query endpoints return a clear 503 when the search stores are down.

**Startup.** The app builds any missing index. A complete index is left alone, and an incomplete one is rebuilt. A rebuilt Better retrieval index was compared with the tested one: same documents, same rankings on the 35 gold questions, and the same writer input on all 62 test inputs. So the API serves the system that was measured.

**Live quality check.** Judging every answer would use too much of the free quota. When the best reranker score is below −0.5, a background thread asks the judge for a faithfulness score. A score of 3 or more is counted as a suspected *retrieval* failure, and a lower one as a suspected *writer* failure. The user never waits for it, and a failed judge call never affects the answer.

This check has three weaknesses:

- It labels every answer it judges as a failure, even a good one.
- Its threshold was set on the Baseline, using 35 questions.
- It relies on the faithfulness score, which agreed poorly with mine.

It is a signal for finding answers to review, not a measure of quality.

**Metrics.** Requests, latency per stage, retrieval scores, refusals, state of the stores, judge results, and the scores of the last evaluation.

## 14. What went wrong along the way

- **The first test set was too easy.** Recall@5 was 84% on model-written questions and 45% on real ones.
- **The Router was first tested with missing input.** On 18 of 62 inputs, it received no paragraphs. It was rerun with the same prompt, and only the corrected results are reported.
- **The Router's prompt discouraged asking.** It allowed an answer whenever a condition could be stated, which covers almost every unclear question. The prompt was already frozen, so it stayed.
- **A "more tolerant" reply format broke the agent.** The same prompt went from 8/20 to 17/20 when the stricter format came back. The better approach is to *ask* for a strict format and be tolerant when *reading* the reply.
- **Free services changed during the project.** Mistral ended its free API, and Groq reduced its limit to 100 requests per day and model. The agent's decisions moved to Cloudflare, with the same model. On the 46 Router decisions made on both, the two services agreed every time.
- **The best system had no endpoint.** After the final test, Better retrieval existed only in an evaluation script. It is now the default.

## 15. Limits and next steps

**Limits**

- The test is small, so only large differences can be detected.
- The labels and ratings come from one person who is not a lawyer.
- An early diagnosis looked at how the Baseline's search behaved on test questions. No setting was chosen from it, but the test set was not completely unseen.
- The knowledge base has no recitals, court rulings, guidance or national law.
- Citations show where an answer comes from, not that it is right.

**Next steps, in order**

1. **Rewrite the question into legal terms** and search with both versions. It targets the cause without rebuilding the index. It costs one more model call and may distort the facts, so the original question is kept too.
2. **Check that each cited article covers the situation,** and decline with a reason if it does not.
3. **Compare legal and general models of similar size** for embeddings and reranking.

The test questions have now been read, so any improvement needs new ones.

**For real use,** I would also add the laws that are missing, have lawyers write the test, protect the personal data in the questions, and keep a person responsible for every answer. A wrong but confident answer can do more harm than a refusal, so the more serious the use, the stricter the system should be.
