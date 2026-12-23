# M5: baselines on test

**C: router on retrieval v2 (input defect, rerun pending): 59/62 rows; missing (writer call pending): Q073 t1, Q074 t1, Q075 t1.**

## Actions

C's actions are end-to-end, not the router's choice alone: when the router chose "answer" and the writer abstained, the row counts as `decline` (10 of C's 59 rows).

### Turn 1: confusion matrix, expected (rows) vs actual (columns)

**A: v1 as shipped**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 25 | 0 | 10 | 0 | 35 |
| clarify | 5 | 0 | 3 | 0 | 8 |
| decline | 2 | 0 | 10 | 0 | 12 |

**B: v1 + retrieval v2**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 28 | 0 | 7 | 0 | 35 |
| clarify | 6 | 0 | 2 | 0 | 8 |
| decline | 7 | 0 | 5 | 0 | 12 |

**C: router on retrieval v2 (input defect, rerun pending)**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 28 | 0 | 7 | 0 | 35 |
| clarify | 4 | 0 | 1 | 0 | 5 |
| decline | 5 | 0 | 7 | 0 | 12 |

### Clarify turn 2: confusion matrix, expected (rows) vs actual (columns)

**A: v1 as shipped**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 5 | 0 | 2 | 0 | 7 |

**B: v1 + retrieval v2**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 5 | 0 | 2 | 0 | 7 |

**C: router on retrieval v2 (input defect, rerun pending)**

| expected \ actual | answer | clarify | decline | invalid | n |
|---|---|---|---|---|---|
| answer | 5 | 0 | 2 | 0 | 7 |

## Action accuracy per category

| category | A: v1 as shipped | B: v1 + retrieval v2 | C: router on retrieval v2 (input defect, rerun pending) |
|---|---|---|---|
| answer_single | 8/14 (57.1%) | 10/14 (71.4%) | 10/14 (71.4%) |
| answer_multi | 17/21 (81.0%) | 18/21 (85.7%) | 18/21 (85.7%) |
| clarify | 0/8 (0.0%) | 0/8 (0.0%) | 0/5 (0.0%) |
| decline | 10/12 (83.3%) | 5/12 (41.7%) | 7/12 (58.3%) |
| all turn 1 | 35/55 (63.6%) | 33/55 (60.0%) | 35/52 (67.3%) |
| clarify turn 2 | 5/7 (71.4%) | 5/7 (71.4%) | 5/7 (71.4%) |

## Declines by difficulty (turn 1, correct / expected declines)

| difficulty | A: v1 as shipped | B: v1 + retrieval v2 | C: router on retrieval v2 (input defect, rerun pending) |
|---|---|---|---|
| easy | 2/2 (100.0%) | 2/2 (100.0%) | 2/2 (100.0%) |
| medium | 4/6 (66.7%) | 3/6 (50.0%) | 5/6 (83.3%) |
| hard | 4/4 (100.0%) | 0/4 (0.0%) | 0/4 (0.0%) |

## Clarify: natural vs derived (correct action)

| rows | A: v1 as shipped | B: v1 + retrieval v2 | C: router on retrieval v2 (input defect, rerun pending) |
|---|---|---|---|
| natural, turn 1 | 0/4 (0.0%) | 0/4 (0.0%) | 0/4 (0.0%) |
| natural, turn 2 | 2/3 (66.7%) | 3/3 (100.0%) | 3/3 (100.0%) |
| derived, turn 1 | 0/4 (0.0%) | 0/4 (0.0%) | 0/1 (0.0%) |
| derived, turn 2 | 3/4 (75.0%) | 2/4 (50.0%) | 2/4 (50.0%) |

## Correctness (headline metric, D44)

Headline: every answerable row; a row without an answer counts 0 key facts (D46). "Answered only" covers the rows the system answered. Score is 1-5 (D9c).

| rows | system | headline score | headline key facts | n | answered-only score | answered-only key facts | n |
|---|---|---|---|---|---|---|---|
| Turn 1, all answerable | A: v1 as shipped | 2.06 | 24/91 (26.4%) | 35 | 2.48 | 24/68 (35.3%) | 25 |
| Turn 1, all answerable | B: v1 + retrieval v2 | 2.71 | 39/91 (42.9%) | 35 | 3.14 | 39/76 (51.3%) | 28 |
| Turn 1, all answerable | C: router on retrieval v2 (input defect, rerun pending) | 2.71 | 39/91 (42.9%) | 35 | 3.14 | 39/76 (51.3%) | 28 |
| Turn 1, single | A: v1 as shipped | 2.57 | 12/31 (38.7%) | 14 | 3.75 | 12/19 (63.2%) | 8 |
| Turn 1, single | B: v1 + retrieval v2 | 2.93 | 16/31 (51.6%) | 14 | 3.70 | 16/24 (66.7%) | 10 |
| Turn 1, single | C: router on retrieval v2 (input defect, rerun pending) | 2.93 | 16/31 (51.6%) | 14 | 3.70 | 16/24 (66.7%) | 10 |
| Turn 1, multi | A: v1 as shipped | 1.71 | 12/60 (20.0%) | 21 | 1.88 | 12/49 (24.5%) | 17 |
| Turn 1, multi | B: v1 + retrieval v2 | 2.57 | 23/60 (38.3%) | 21 | 2.83 | 23/52 (44.2%) | 18 |
| Turn 1, multi | C: router on retrieval v2 (input defect, rerun pending) | 2.57 | 23/60 (38.3%) | 21 | 2.83 | 23/52 (44.2%) | 18 |
| Clarify turn 2 | A: v1 as shipped | 1.43 | 2/15 (13.3%) | 7 | 1.60 | 2/11 (18.2%) | 5 |
| Clarify turn 2 | B: v1 + retrieval v2 | 1.71 | 3/15 (20.0%) | 7 | 2.00 | 3/11 (27.3%) | 5 |
| Clarify turn 2 | C: router on retrieval v2 (input defect, rerun pending) | 1.71 | 3/15 (20.0%) | 7 | 2.00 | 3/11 (27.3%) | 5 |

## Faithfulness (answered answerable rows)

Judge-vs-author agreement on pass/fail is κ = 0.194 (n=25), close to none, and the judge is more lenient than the author, so these scores are probably too high. They are never used to claim one system beats another (D44).

| system | turn | mean 1-5 | pass (>= 4) | n |
|---|---|---|---|---|
| A: v1 as shipped | 1 | 4.00 | 16/25 (64.0%) | 25 |
| A: v1 as shipped | 2 | 3.60 | 2/5 (40.0%) | 5 |
| B: v1 + retrieval v2 | 1 | 3.89 | 17/28 (60.7%) | 28 |
| B: v1 + retrieval v2 | 2 | 2.80 | 1/5 (20.0%) | 5 |
| C: router on retrieval v2 (input defect, rerun pending) | 1 | 3.89 | 17/28 (60.7%) | 28 |
| C: router on retrieval v2 (input defect, rerun pending) | 2 | 2.80 | 1/5 (20.0%) | 5 |

## Retrieval (answerable rows; C retrieves exactly as B)

| turn | system | writer-context recall | Recall@5 | all-found@5 (multi) | all-found in context (multi) | n |
|---|---|---|---|---|---|---|
| 1 | A: v1 as shipped | 32.4% | 44.8% | 2/21 | 2/21 | 35 |
| 1 | B: v1 + retrieval v2 | 49.5% | 49.5% | 2/21 | 2/21 | 35 |
| 1 | C: router on retrieval v2 (input defect, rerun pending) | 49.5% | 49.5% | 2/21 | 2/21 | 35 |
| 2 | A: v1 as shipped | 11.9% | 19.0% | 0/4 | 0/4 | 7 |
| 2 | B: v1 + retrieval v2 | 38.1% | 38.1% | 1/4 | 1/4 | 7 |
| 2 | C: router on retrieval v2 (input defect, rerun pending) | 38.1% | 38.1% | 1/4 | 1/4 | 7 |

## Rows where headline correctness changed, A -> B

Up: 17, down: 6.

| id | turn | direction | A | B |
|---|---|---|---|---|
| Q001 | 1 | up | 0/2 facts, score 1 | 1/2 facts, score 3 |
| Q003b | 1 | down | 1/2 facts, score 3 | 0/2 facts, score 1 (no answer) |
| Q004 | 1 | up | 0/3 facts, score 1 (no answer) | 2/3 facts, score 4 |
| Q005 | 1 | up | 2/3 facts, score 4 | 3/3 facts, score 5 |
| Q010 | 2 | up | 0/2 facts, score 1 (no answer) | 2/2 facts, score 5 |
| Q011 | 1 | up | 0/2 facts, score 1 | 1/2 facts, score 3 |
| Q012 | 1 | up | 2/3 facts, score 4 | 3/3 facts, score 5 |
| Q014 | 1 | down | 1/4 facts, score 2 | 0/4 facts, score 1 |
| Q021 | 1 | up | 0/3 facts, score 1 | 2/3 facts, score 4 |
| Q031a | 1 | up | 1/2 facts, score 3 | 2/2 facts, score 5 |
| Q031c | 1 | up | 0/3 facts, score 1 | 1/3 facts, score 2 |
| Q040 | 1 | up | 0/3 facts, score 1 (no answer) | 2/3 facts, score 4 |
| Q049 | 1 | down | 2/2 facts, score 5 | 0/2 facts, score 1 (no answer) |
| Q050 | 1 | up | 1/3 facts, score 2 | 2/3 facts, score 4 |
| Q055 | 1 | up | 0/2 facts, score 1 (no answer) | 2/2 facts, score 5 |
| Q057b | 1 | up | 0/2 facts, score 1 (no answer) | 2/2 facts, score 5 |
| Q058 | 1 | up | 1/3 facts, score 2 | 2/3 facts, score 4 |
| Q060 | 1 | down | 2/2 facts, score 5 | 0/2 facts, score 1 |
| Q066 | 1 | up | 0/3 facts, score 1 | 1/3 facts, score 2 |
| Q070 | 1 | up | 0/3 facts, score 1 (no answer) | 3/3 facts, score 5 |
| Q071 | 2 | up | 0/3 facts, score 1 | 1/3 facts, score 2 |
| Q074 | 2 | down | 2/3 facts, score 4 | 0/3 facts, score 1 (no answer) |
| Q078 | 1 | down | 1/3 facts, score 2 | 0/3 facts, score 1 (no answer) |

## Requests, tokens and latency per role

Counted from the run records, so cached replays show the original call's tokens and latency.

| role | requests | tokens | p50 s | p95 s | n records |
|---|---|---|---|---|---|
| writer (A) | 62 | 179,404 | 1.29 | 18.18 | 62 |
| writer (B) | 62 | 200,309 | 1.09 | 1.75 | 62 |
| decider (C) | 62 | 65,303 | 0.42 | 0.76 | 62 |
| writer (C) | 0 | 0 | - | - | reuses B |
| judge (A) | 30 | 115,306 | 1.44 | 2.43 | 30 |
| judge (B) | 33 | 134,901 | 1.29 | 1.93 | 33 |
| judge (C) | 0 | 0 | - | - | identical to B: reused |

## Notes (hand-written, kept on rerun)

- **B is complete (62/62, 23 Dec). C is still 59/62** (input defect, rerun pending). B's last three rows are Q073, Q074, Q075 turn 1 (all expected `clarify`): the writer declined Q073 and answered Q074 and Q075, so all three count as wrong. B turn-1 action accuracy over 55 rows is **33/55 (60.0%)**, against A 35/55 (63.6%). Clarify turn-1 rows are outside the correctness, faithfulness and retrieval metrics, so those B numbers did not change.
- Side check, **not part of any metric** (`judge_clarify_t1_extra.jsonl`): the frozen judge on B's two answered clarify turn-1 answers, against the rows' key facts. Q074: correctness 4, faithfulness 5 (2/3 facts). Q075: correctness 1, faithfulness 2 (0/2 facts, one contradicted: the answer says GDPR protects only people in the Union).
- **Declines got worse with better retrieval.** Correct declines: A 10/12, B 5/12, C 7/12; hard declines 4/4 -> 0/4 in both B and C. Likely reading, not tested: v2 puts more on-topic articles in the context, so the writer (and the router on 'answer') no longer abstains on questions whose deciding rule is outside the GDPR. A's hard-decline score may owe much to weak retrieval. n=4 hard.
- **Router decisions did not move.** All 62 actions equal the M3 router run, although none of the passage lists is the same (62 live calls). No clarify in 62 decisions (known flaw of the frozen prompt, D10b note).
- Router input: paragraph chunks only. Expansion hits were skipped on 62/62 rows and whole-article parent documents on 14/62. The M3 router input did include parent documents (35/62 rows).
- One run per system, no significance test; differences on n=35 and n=7 are small samples.
- Latency is per call as recorded and excludes pacing waits; cached judge rows (25 of A's 30) show the original call.
- **Correction (22 Dec, found in M6a): C's router often had few or no passages.** Expansion documents take most of the 20-hit pool, and after skipping them fewer than 5 paragraph chunks remain. Passages per row (n=62): 0 on 18 rows, 1 on 9, 2 on 12, 3 on 4, 4 on 5, 5 on 14. C is therefore not "the router on 5 retrieval-v2 chunks". B and every retrieval metric are unaffected. The unchanged router decisions are weak evidence about whether it reads passages.
