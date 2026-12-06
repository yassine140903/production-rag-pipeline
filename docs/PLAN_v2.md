# PLAN — GDPR Assistant v2 (3–29 Dec 2026)

Decisions live in `DECISIONS.md`. ~14 working days spread over ~4 calendar weeks. Each milestone = one scoped Claude Code session, reviewed together after.

---

## M0 — Decisions + prep ✅ (1–2 Dec)
All decisions settled (see DECISIONS.md). Remaining repo tasks go to Claude Code with M1: tag `v1-pipeline`, create `agentic`, README fixes, write `DECISIONS.md` into the repo.

## M1 — Eval infrastructure + mechanics spike (from 3 Dec, low focus)
- LLM call cache keyed by prompt hash + model name.
- Dataset schema v2: `expected_action`, `relevant_articles`, `key_facts`, `missing_info`, `source_url`, `intent_id`, `split`.
- Day-1 spike: local 3–4B decider vs mistral-small on ~20 stratified prompts → valid tool calls (≥18/20 required), seconds/step.
- Connect second judge provider; check its free-tier limits.
**Done when:** cache tested, schema validates, spike numbers recorded.

## M2 — Real-question dataset (collection from 3 Dec; labelling 9–15 Dec)
1. Collect ~150 questions with source URLs (low focus, start now).
2. Merge into intents, count frequency.
3. Label in stratified rounds of 20 (7/5/4/4): articles, key facts, `missing_info` for clarify, reference answers from ICO/CNIL/EDPB.
4. Paraphrase for the public repo; write `DATASET.md`.
**Done when:** ≥60 questions (target 80), schema-valid, shares within ±5%.

## M3 — Judge validation + decider choice
- Run v1 on the real set (cached).
- Pick 40 answers per D9; rate blind.
- Two judges grade the same 40 → agreement for each → choose and freeze per D9b. Binary rubric if both agree poorly.
- Run both deciders on the full real set → apply D10b rule.
**Done when:** judge chosen with agreement number + n; decider chosen with the McNemar/accuracy numbers.

## M4 — Retrieval ablation
- dense / BM25 / RRF / RRF + rerank; `k` ∈ {10, 30, 60, 100}; weighted RRF.
- Tune on silver; report on gold + real answerable vs default `k=60` (D6).
- Optional: re-check the −0.5 feedback threshold on real questions.
**Done when:** table (counts + %), justification paragraph, chosen config in DECISIONS.md.

## M5 — Baselines
- v1 scored: action accuracy per category (D8 mapping), correctness + faithfulness, Recall@5 + all-found rate.
- Router built (same decider as agent) and scored the same way, incl. turn 2 (D5b).
**Done when:** baseline report with a confusion matrix per system.

## M6 — Agent loop
- 4 tools (D11), max 4 steps, forced final answer/decline.
- Deterministic citation self-check (citations must be retrieved articles), one retry.
- No-new-chunks detection; full trace logging.
- `POST /agent/query`; `/query` unchanged.
- Unit tests with mocked LLMs.
**Done when:** tests pass, 5 hand-picked questions run end-to-end with traces.

## M7 — Agent evaluation
- v1 vs router vs agent: confusion matrices, correctness/faithfulness, Recall@5 + all-found, tool calls, p50/p95 latency, API calls/question.
- 5–10 failures with trace + cause.
- Every headline number states its n.
**Done when:** results table + failure analysis written.

## M8 — Write-up + spoken walkthrough
- README v2 section: dataset method, judge agreement, ablation, agent design + alternatives, results, known failures.
- Record 2-min and 5-min walkthroughs; rehearse the "why" questions.
- Merge `agentic` → `main`.
**Done when:** README merged, recordings exist.

---

## Checkpoints

| Date | Must be done | If not |
|---|---|---|
| Tue 15 Dec | M1 + dataset ≥60 | Stop labelling at 60, move on |
| Tue 22 Dec | M3, M4, M5 done (judge, ablation, decider, v1 + router scored) | Cut weighted RRF + threshold re-check |
| Tue 29 Dec | M6–M8 done | Drop the 5-min recording |

## Cut list (cut from the top)
1. Weighted RRF (keep the k sweep)
2. −0.5 threshold re-check
3. 80 → 60 questions
4. 5-min recording
5. Grafana agent metrics

**Never cut:** judge validation, router baseline, failure analysis.

## Out of scope
GraphRAG, multimodal, multi-turn beyond one clarification round, UI, fine-tuning, self-reported confidence scores.
