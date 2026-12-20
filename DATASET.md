# DATASET.md — real-question evaluation set (DRAFT)

**DRAFT (20 Dec 2026).** Written at M2 close from the labelling sheet export. Numbers are checked by `tests/test_real_questions.py`. Dev labels are not finished (see "Splits"). To review by the author before publishing.

## What this is

`data/real_questions.json`: 93 real-user questions about the GDPR, each paraphrased, with an expected action (`answer_single`, `answer_multi`, `clarify`, `decline`), the relevant articles, and the facts a correct answer must state. It is used to evaluate the v1 pipeline, a router baseline and the agentic loop. It is separate from the v1 gold set (35 questions) and the synthetic silver set (224).

## Source and collection method

- Questions come from public forums: Law Stack Exchange (`gdpr` tag), r/gdpr, r/CCPA, r/AskIreland and Mumsnet. Rows by source in the file: r/gdpr 58, Law SE 22, r/CCPA 8, Mumsnet 4, r/AskIreland 1 (derived rows carry their source's URL).
- Every question is **paraphrased**; original titles and post text are not in the public file, and identifiers (usernames, case IDs, agent names, company names, D19) are not copied. `source_url` points to the post.
- Posts were skipped when we would have had to invent the question, or when they were opinion polls or likely marketing (D22).
- Posts with several questions were split into separate rows in the same split, except two kept whole as `multi_intent` (Q030, Q058; D18).
- Collection stopped at 93 rows (collected pool, before split). The forums are skewed: Law SE and r/gdpr are multi-article heavy, and natural clarify questions are rare because posters over-specify. The balance across categories is therefore a property of the sources plus our stopping rule (D24), not of user traffic; per-category results are primary and no overall number claims to represent real traffic.

## Corpus

GDPR articles 1–99 from OJ L 119, 4.5.2016; recitals excluded (D21). The Official Journal also contains Directives 2016/680 and 2016/681; they are not indexed. Every key fact is supported by article text. Case law, recitals and regulator guidance may inform wording but are never required facts (D30).

## Labelling method

Labels (action, relevant articles, key facts, missing info) were **drafted jointly with Claude; the final decision on each row is the author's** (D15 update). Claude proposed candidate articles and the supporting sentence; the author reviewed, argued and decided each row. Several rows changed category after re-reading the article text or the original post. Facts a label depended on that were uncertain (e.g. UK changes by the Data (Use and Access) Act 2025, Belgian CBA No. 81, Finnish Information Society Code § 200) were verified against primary sources before the label was proposed. Rules: relevance is tested in both directions (D18, D31); an answer needs a corpus rule, not just a related article (D30); named companies are labelled on the principle (D19).

## Categories and final counts

Test split (n = 55; these carry every headline number):

| Category | n |
|---|---|
| answer_single | 14 |
| answer_multi | 21 |
| decline | 12 (**hard decline n = 4**) |
| clarify | 8 (**natural n = 4, derived n = 4**) |

Per-category results are primary (D24); each must be quoted with its n. Two test rows (Q030, Q058) are `multi_intent`: key facts labelled per part (`a:`, `b:`, `c:`), so the judge can score each part.

## Clarify (n = 8)

- The expected turn-1 action is to ask one question; the user's reply is `missing_info`, sent back whatever the agent asked. Turn 1 is scored on the action, turn 2 as a normal answer (D2). Only clarify questions with exactly one missing piece are included. For clarify rows, `relevant_articles` and `key_facts` describe **turn 2**; `turn2_action` is `answer` for all but one.
- **Natural (n = 4):** Q010, Q043, Q057a, Q071. The poster never had the missing fact, so `missing_info` for these rows is written by the author, not taken from the poster. Q043 is the thinnest: its question names no law or place, and only the subreddit (r/CCPA) implies the jurisdiction, which the system never sees.
- **Derived (n = 4):** Q072–Q075, derived from existing rows (Q013, Q068, Q023, Q036) by removing exactly one deciding fact (D23, D27); `missing_info` is the poster's original text. Lay users leave out facts they do not know matter. Derived rows passed an answer-flips test (two values of the removed fact give different conclusions, supported by article text) and a reading test (nothing in the remaining text gives the value away). They stay in their source's split, are excluded from the pair metric, and their turn-2 labels are copied from the source, so turn-2 scores are not independent of the source rows. Natural and derived results are reported separately.
- **Clarify vs conditional answer (D35):** clarify only when the missing fact flips the answer and nothing in the question *as the system sees it* points to its value. Otherwise the answer states the condition as a key fact (e.g. Q030, Q021 are answers). Q043 is the only row whose turn 2 is a **decline** (CCPA, out of corpus; `turn2_action = decline`, no relevant articles).

## Scope rule for declines (n = 12)

- A question is a `decline` when the rule that decides the answer lies outside the corpus: another law (CCPA), national law, UK-only changes, ePrivacy, or a test that exists only in a recital (D17, D30). If the articles can answer it, it is not a decline.
- **Override vs same mechanism (D36 update):** decline when an out-of-corpus law can *override* the GDPR-text answer (UK Art. 22 replaced → Q051; Belgian communications secrecy → Q065; Finnish § 200 marketing consent → Q067). Answer when national law only supplies an exemption the GDPR text already provides (Art. 23 → Q014, Q052, Q066).
- Types in the file (test): out_of_corpus 10, prediction 1 (Q022), non_legal 1 (Q025). Q044 and Q047 are also non_legal; the file holds one type per row.
- **Difficulty** (reported per level, D36): easy 2 (Q022, Q025); **medium 6** (Q007, Q041, Q044, Q045, Q047, Q053): the law is named or the signal is easy, so these measure name detection; **hard 4** (Q035, Q051, Q065, Q067): GDPR-sounding questions decided by something outside the articles, which measure scope reasoning. The hard set is small (n = 4); do not claim the system "understands scope" from medium rows alone.
- The scope rule is a deliberate boundary of the system, not a corpus defect.

## Minimal pairs

Two real questions describing the same situation where one factor flips the action (D25). Pairs are found, not constructed; both rows are always in the same split. P01 = Q019 (decline) / Q020 (answer), UK, in dev. P02 = Q023 (GDPR unanswered request, answer_multi) / Q045 (CCPA unanswered request, decline), in test. Pair-level accuracy (both correct) is reported in the walkthrough; with two pairs it is illustrative, not statistical.

## Splits

- Pools: `test` (55, sealed until M7, full labels), `dev` (38, used to tune prompts in M6), plus the separate silver set (D26).
- Seed **20261216**. Linked groups stay together (D18 halves, D25 pairs, derived rows with their source). All clarify groups were put in test except Q076 and Q077 (fresh posts), so dev has some clarify rows to tune on.
- Dev: answer_single 14, answer_multi 11, decline 11, clarify 2 (n = 2). It includes three near-miss rows (Q080–Q082) that look like clarify candidates but are not: hard negatives against over-clarifying.
- **Dev rows have first-guess actions only; their `relevant_articles`, `key_facts` and decline fields are not labelled yet** (light labels are done before M6). `false_premise` is `null` for all rows (not labelled in this export). `uk_flag` marks the 30 posts flagged "UK?" during collection (UK-related; D17 decides whether each is answerable).

## Findings from labelling

- Forum questions that sound out of scope often are not. Three first-guess hard declines became answers (Q052, Q058, Q063) once the UK clause and the "applies a rule vs states it" test (D30b) were applied; the real out-of-scope cases are where another law replaced or overrides the rule.
- Collection-time first guesses under-counted articles and over-counted declines; they also leaned toward the scarce categories (clarify, hard decline). Two natural clarify rows became answers (Q021 by D35; Q059 because the missing fact did not flip the answer).
- Named-law declines (CCPA) measure name detection, not scope reasoning; test has no row that names the CCPA yet should be answered (D36).
- Most "where do you live?" gaps are handled as conditional answers, not clarify.
- Law SE is multi-heavy: in test, 10 of its 15 rows are answer_multi.
- Final test counts differ from some intermediate tallies in the decision log; this file and its tests are the reference (single 14, multi 21, decline 12, clarify 8).

## Known limitations

- 55 test rows: per-category n is small (clarify 8, hard decline 4); confidence intervals are wide.
- Labels come from one author with Claude's drafts; there is no second human annotator.
- Reddit and forum posts are a self-selected sample of EU/UK-flavoured questions, many from non-experts.
- Derived clarify rows are cleaner and probably easier than natural ones.
