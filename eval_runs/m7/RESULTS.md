# M7: test run

62 inputs: 55 turn-1 rows and 7 clarify turn-2 rows. Read by D61. Numbers only.

## Main comparison 1: key facts present, Agent against Better retrieval

| n rows | n facts | Agent | Better retrieval | rows better | rows worse | rows equal | exact sign test p |
|---|---|---|---|---|---|---|---|
| 35 | 91 | 45/91 (49.5%) | 39/91 (42.9%) | 9 | 5 | 21 | 0.42395 |

## Main comparison 2: correct actions on turn 1, Agent against Router

| n | Agent | Router | always answer | rows better | rows worse | exact McNemar p |
|---|---|---|---|---|---|---|
| 55 | 36/55 (65.5%) | 35/55 (63.6%) | 35/55 (63.6%) | 5 | 4 | 1.0 |

## Actions per category (correct / n)

Router and Agent actions are end to end: an `answer` the writer abstains on counts as `decline` (D8).

| category | n | Baseline | Better retrieval | Router | Agent | always answer |
|---|---|---|---|---|---|---|
| answer_single | 14 | 8/14 (57.1%) | 10/14 (71.4%) | 10/14 (71.4%) | 10/14 (71.4%) | 14/14 (100.0%) |
| answer_multi | 21 | 17/21 (81.0%) | 18/21 (85.7%) | 18/21 (85.7%) | 19/21 (90.5%) | 21/21 (100.0%) |
| clarify | 8 | 0/8 (0.0%) | 0/8 (0.0%) | 0/8 (0.0%) | 0/8 (0.0%) | 0/8 (0.0%) |
| decline | 12 | 10/12 (83.3%) | 5/12 (41.7%) | 7/12 (58.3%) | 7/12 (58.3%) | 0/12 (0.0%) |
| all turn 1 | 55 | 35/55 (63.6%) | 33/55 (60.0%) | 35/55 (63.6%) | 36/55 (65.5%) | 35/55 (63.6%) |
| turn 2 | 7 | 5/7 (71.4%) | 5/7 (71.4%) | 5/7 (71.4%) | 3/7 (42.9%) | 7/7 (100.0%) |

## Confusion matrices: expected (rows) against actual (columns)

**Baseline, turn 1**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 25 | 0 | 10 | 0 | 35 |
| clarify | 5 | 0 | 3 | 0 | 8 |
| decline | 2 | 0 | 10 | 0 | 12 |

**Baseline, turn 2**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 5 | 0 | 2 | 0 | 7 |

**Better retrieval, turn 1**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 28 | 0 | 7 | 0 | 35 |
| clarify | 6 | 0 | 2 | 0 | 8 |
| decline | 7 | 0 | 5 | 0 | 12 |

**Better retrieval, turn 2**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 5 | 0 | 2 | 0 | 7 |

**Router, turn 1**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 28 | 0 | 7 | 0 | 35 |
| clarify | 6 | 0 | 2 | 0 | 8 |
| decline | 5 | 0 | 7 | 0 | 12 |

**Router, turn 2**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 5 | 0 | 2 | 0 | 7 |

**Agent, turn 1**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 29 | 1 | 5 | 0 | 35 |
| clarify | 6 | 0 | 2 | 0 | 8 |
| decline | 4 | 1 | 7 | 0 | 12 |

**Agent, turn 2**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 3 | 0 | 4 | 0 | 7 |

## Key facts

Headline: every answerable row, a row without an answer counts 0 facts (D46). Answered only: the rows the system answered. Score is 1-5.

| rows | system | headline facts | headline score | n | answered-only facts | answered-only score | n |
|---|---|---|---|---|---|---|---|
| turn 1, all answerable | Baseline | 24/91 (26.4%) | 2.06 | 35 | 24/68 (35.3%) | 2.48 | 25 |
| turn 1, all answerable | Better retrieval | 39/91 (42.9%) | 2.71 | 35 | 39/76 (51.3%) | 3.14 | 28 |
| turn 1, all answerable | Router | 39/91 (42.9%) | 2.71 | 35 | 39/76 (51.3%) | 3.14 | 28 |
| turn 1, all answerable | Agent | 45/91 (49.5%) | 2.97 | 35 | 45/78 (57.7%) | 3.38 | 29 |
| turn 1, single | Baseline | 12/31 (38.7%) | 2.57 | 14 | 12/19 (63.2%) | 3.75 | 8 |
| turn 1, single | Better retrieval | 16/31 (51.6%) | 2.93 | 14 | 16/24 (66.7%) | 3.70 | 10 |
| turn 1, single | Router | 16/31 (51.6%) | 2.93 | 14 | 16/24 (66.7%) | 3.70 | 10 |
| turn 1, single | Agent | 18/31 (58.1%) | 3.29 | 14 | 18/23 (78.3%) | 4.20 | 10 |
| turn 1, multi | Baseline | 12/60 (20.0%) | 1.71 | 21 | 12/49 (24.5%) | 1.88 | 17 |
| turn 1, multi | Better retrieval | 23/60 (38.3%) | 2.57 | 21 | 23/52 (44.2%) | 2.83 | 18 |
| turn 1, multi | Router | 23/60 (38.3%) | 2.57 | 21 | 23/52 (44.2%) | 2.83 | 18 |
| turn 1, multi | Agent | 27/60 (45.0%) | 2.76 | 21 | 27/55 (49.1%) | 2.95 | 19 |
| turn 2, all | Baseline | 2/15 (13.3%) | 1.43 | 7 | 2/11 (18.2%) | 1.60 | 5 |
| turn 2, all | Better retrieval | 3/15 (20.0%) | 1.71 | 7 | 3/11 (27.3%) | 2.00 | 5 |
| turn 2, all | Router | 3/15 (20.0%) | 1.71 | 7 | 3/11 (27.3%) | 2.00 | 5 |
| turn 2, all | Agent | 5/15 (33.3%) | 2.29 | 7 | 5/7 (71.4%) | 4.00 | 3 |
| turn 2, natural | Baseline | 0/7 (0.0%) | 1.00 | 3 | 0/5 (0.0%) | 1.00 | 2 |
| turn 2, natural | Better retrieval | 3/7 (42.9%) | 2.67 | 3 | 3/7 (42.9%) | 2.67 | 3 |
| turn 2, natural | Router | 3/7 (42.9%) | 2.67 | 3 | 3/7 (42.9%) | 2.67 | 3 |
| turn 2, natural | Agent | 3/7 (42.9%) | 2.67 | 3 | 3/5 (60.0%) | 3.50 | 2 |
| turn 2, derived | Baseline | 2/8 (25.0%) | 1.75 | 4 | 2/6 (33.3%) | 2.00 | 3 |
| turn 2, derived | Better retrieval | 0/8 (0.0%) | 1.00 | 4 | 0/4 (0.0%) | 1.00 | 2 |
| turn 2, derived | Router | 0/8 (0.0%) | 1.00 | 4 | 0/4 (0.0%) | 1.00 | 2 |
| turn 2, derived | Agent | 2/8 (25.0%) | 2.00 | 4 | 2/2 (100.0%) | 5.00 | 1 |

## Declines by difficulty (turn 1, correct / expected declines)

| difficulty | n | Baseline | Better retrieval | Router | Agent | always answer |
|---|---|---|---|---|---|---|
| easy | 2 | 2/2 (100.0%) | 2/2 (100.0%) | 2/2 (100.0%) | 2/2 (100.0%) | 0/2 (0.0%) |
| medium | 6 | 4/6 (66.7%) | 3/6 (50.0%) | 5/6 (83.3%) | 4/6 (66.7%) | 0/6 (0.0%) |
| hard | 4 | 4/4 (100.0%) | 0/4 (0.0%) | 0/4 (0.0%) | 1/4 (25.0%) | 0/4 (0.0%) |

## Why the Agent declined (every row whose final action is decline)

| reason | n | decline expected | decline not expected |
|---|---|---|---|
| another law | 1 | 1 | 0 |
| out of searches | 14 | 5 | 9 |
| fallback_form | 2 | 1 | 1 |
| writer abstention | 1 | 0 | 1 |
| other | 0 | 0 | 0 |

Agent rows: 62; `invalid`: 0; with `fallback_form`: 2; forced: 10; with a retry: 23.

## Clarify, natural and derived (correct action / n)

| rows | n | Baseline | Better retrieval | Router | Agent | always answer |
|---|---|---|---|---|---|---|
| natural, turn 1 | 4 | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) |
| natural, turn 2 | 3 | 2/3 (66.7%) | 3/3 (100.0%) | 3/3 (100.0%) | 2/3 (66.7%) | 3/3 (100.0%) |
| derived, turn 1 | 4 | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) |
| derived, turn 2 | 4 | 3/4 (75.0%) | 2/4 (50.0%) | 2/4 (50.0%) | 1/4 (25.0%) | 4/4 (100.0%) |

## Labelled articles (found / labelled)

A row that was not sent to the writer counts 0 in the writer's context.

| rows | system | n rows | after the first search | after all searches | in the writer's context |
|---|---|---|---|---|---|
| turn 1, answerable | Baseline | 35 | - | - | 16/62 (25.8%) |
| turn 1, answerable | Better retrieval | 35 | - | - | 27/62 (43.5%) |
| turn 1, answerable | Router | 35 | - | - | 27/62 (43.5%) |
| turn 1, answerable | Agent | 35 | 27/62 (43.5%) | 41/62 (66.1%) | 33/62 (53.2%) |
| turn 2 | Baseline | 7 | - | - | 2/13 (15.4%) |
| turn 2 | Better retrieval | 7 | - | - | 5/13 (38.5%) |
| turn 2 | Router | 7 | - | - | 5/13 (38.5%) |
| turn 2 | Agent | 7 | 5/13 (38.5%) | 5/13 (38.5%) | 4/13 (30.8%) |

## Calls, tokens and latency per question

LLM calls only (no judge, no retrieval or pacing time). A call replayed from the cache, or a Router row reusing Better retrieval's answer, carries the original call's tokens and latency.

| system | n | calls per question | decider calls | writer calls | tokens per question | tokens total | p50 s | p95 s |
|---|---|---|---|---|---|---|---|---|
| Baseline | 62 | 1.00 | 0 | 62 | 2,894 | 179,404 | 1.29 | 18.18 |
| Better retrieval | 62 | 1.00 | 0 | 62 | 3,231 | 200,309 | 1.09 | 1.75 |
| Router | 62 | 1.95 | 64 | 57 | 4,315 | 267,541 | 1.88 | 2.90 |
| Agent | 62 | 3.00 | 143 | 43 | 6,965 | 431,801 | 3.36 | 7.03 |

Decider neurons, from the recorded tokens: Router 1,599, Agent 5,481. Agent writer answers served from the cache: 1/43.

## Faithfulness (secondary, D44)

Judge-author agreement on pass/fail: κ = 0.194 (n=25); the judge is more lenient than the author. Not used to claim that one system beats another.

| system | turn | mean 1-5 | pass (>= 4) | n |
|---|---|---|---|---|
| Baseline | 1 | 4.00 | 16/25 (64.0%) | 25 |
| Baseline | 2 | 3.60 | 2/5 (40.0%) | 5 |
| Better retrieval | 1 | 3.89 | 17/28 (60.7%) | 28 |
| Better retrieval | 2 | 2.80 | 1/5 (20.0%) | 5 |
| Router | 1 | 3.89 | 17/28 (60.7%) | 28 |
| Router | 2 | 2.80 | 1/5 (20.0%) | 5 |
| Agent | 1 | 3.76 | 17/29 (58.6%) | 29 |
| Agent | 2 | 4.33 | 2/3 (66.7%) | 3 |

## Traces

`agent_traces.jsonl`: one line per input with the Agent's full decision record, writer input and answer, key facts and judge verdicts.
