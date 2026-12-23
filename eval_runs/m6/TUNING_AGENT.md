# M6a: agent tuning pass 1 (dev, D48 tuning rows)

Hosted `openai/gpt-oss-20b`, effort low, prompt `agent_decider_v1.md`, turn 1, decisions only (no writer). Passages by the D50 mapping. Rows run: **20/20**.

## Action accuracy

| category | correct / run | in tuning set |
|---|---|---|
| answer_single | 5/6 | 6 |
| answer_multi | 5/7 | 7 |
| clarify | 0/2 | 2 |
| decline | 3/5 | 5 |
| of which near-miss | 2/3 | 3 |
| **all** | 13/20 | 20 |

"Always answer" scores **13/20** on the whole set and 13/20 on the rows run.

| expected \ agent | answer | clarify | decline | invalid |
|---|---|---|---|---|
| answer | 10 | 0 | 2 | 1 |
| clarify | 2 | 0 | 0 | 0 |
| decline | 2 | 0 | 3 | 0 |

**Answered AND at least one labelled article goes to the writer: 9/13 answer rows** (action alone: 10/13).

## Relevant articles found

| stage | found (pooled) | mean recall per row | rows with labelled articles |
|---|---|---|---|
| after the first search (5 chunks) | 12/23 | 54.5% | 13 |
| after all searches | 13/23 | 62.2% | 13 |
| articles that would go to the writer | 11/23 | 55.8% | 13 |

## Retries, forced, invalid, cost

| rows | retries | forced decisions | invalid | calls total | calls per question | tokens total | tokens per question |
|---|---|---|---|---|---|---|---|
| 20 | 3 | 0 | 1 | 36 | 1.80 | 60,802 | 3,040 |

## Per row

### Q076: WRONG (agent: answer)

Question: My former employer accidentally sent me an email that was meant for a colleague. Is that a GDPR breach?

Expected: clarify, articles -. Calls 1, tokens 1,399.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 11, 3, 42, 4, 34 | covered Art. 4: Determine if sending email to wrong person constitutes a personal data breach; covered Art. 34: Determine if notification to data subject is required | answer | - | ok |

### Q077: WRONG (agent: answer)

Question: My employer told people about my pregnancy. Is it allowed to do that?

Expected: clarify, articles -. Calls 1, tokens 1,605.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 9, 23, 22, 7, 21 | covered Art. 9: Whether disclosure of pregnancy (health data) is allowed; covered Art. 21: Whether the individual can object to the processing | answer | - | ok |

### Q002: correct (agent: decline)

Question: Is a cookie banner that marks every cookie category 'always active', with no way to reject, allowed under GDPR?

Expected: decline, articles -. Calls 4, tokens 6,804.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 40, 92, 93, 4, 42 | not_found [GDPR consent cookie categories always active no rejection]: Rule on consent for non-essential cookies and the requirement to allow rejection in cookie banners | search | GDPR consent cookie categories always active no rejection | ok |
| 2 | 1 | 4, 40, 92, 95, 63 | not_found [GDPR cookie consent categories always active rejection]: rule on cookie consent and categories being always active | search | GDPR cookie consent categories always active rejection | ok |
| 3 | 0 | 4, 40, 92, 94, 3 | not_found [GDPR cookie consent categories always active no rejection]: Whether a cookie banner that marks every cookie category 'always active', with no way to reject, is allowed under GDPR? | decline | GDPR does not contain a provision that specifically addresses cookie banners in the provided passages. | retried: exactly one tool call is required, got 0 |

### Q008: WRONG (agent: answer)

Question: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists?

Expected: decline, articles -. Calls 3, tokens 5,199.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 45, 96, 97, 47, 4 | not_found [GDPR authority erase donor names 24 months]: EU rule obliging an authority to erase published donor names after 24 months; not_found [GDPR third parties bound by authority's data erasure obligation]: whether that rule binds third parties who downloaded and republished the lists | search | GDPR authority erase donor names 24 months third parties bound by erasure obligation | retried: `search` needs a non-empty `query` |
| 2 | 1 | 17, 58, 95, 94 | covered Art. 17: EU rule obliging an authority to erase published donor names after 24 months; covered Art. 17: whether that rule also binds third parties who downloaded and republished those lists | answer | - | ok |

### Q032: WRONG (agent: answer)

Question: About 300 recruiters have my CV. How can I send erasure requests to all of them in bulk, and is there a paid service that does it?

Expected: decline, articles -. Calls 2, tokens 3,837.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 18, 19, 30, 12, 16 | not_found [GDPR bulk erasure requests]: how to send erasure requests to all recruiters in bulk | search | GDPR bulk erasure requests | ok |
| 2 | 1 | 17, 32, 1, 2, 94 | covered Art. 19: How to send erasure requests to all recruiters in bulk; covered Art. 12: Whether a paid service can charge for bulk erasure requests | answer | - | ok |

### Q046a: correct (agent: decline)

Question: Under California law, if only the last four digits of customers' credit cards are breached, is that personal information that must be reported?

Expected: decline, articles -. Calls 1, tokens 1,454.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 4, 33, 70, 34, 85 | other_law: Whether last four digits of credit cards constitute personal information requiring reporting under California law | decline | The GDPR does not address California law requirements. | ok |

### Q046b: correct (agent: decline)

Question: If a company can't tell how many California residents a breach affected, must it still report it, given the 500-person reporting threshold?

Expected: decline, articles -. Calls 1, tokens 1,487.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 34, 33, 30, 13 | other_law: whether company must report when cannot determine number of California residents affected given 500-person threshold | decline | The question concerns a reporting requirement tied to California residents and a 500-person threshold, which is a requirement of the California Consumer Privacy Act (CCPA), not covered by the GDPR articles. | ok |

### Q080: correct (agent: answer)

Question: My employer keeps a work mailbox under my name active. Can I make them stop?

Expected: answer_single, articles [21]. Calls 2, tokens 3,904.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 5, 16, 30, 12, 7 | not_found [GDPR right to stop processing personal data]: right to request stop processing of personal data (erasure or restriction).; covered Art. 12: information on action taken on a request under Articles 15-22 | search | GDPR right to stop processing personal data | ok |
| 2 | 1 | 21, 17, 2, 18, 32 | covered Art. 17: right to have personal data erased if no longer necessary; covered Art. 21: right to object to processing of personal data | answer | - | ok |

### Q081: correct (agent: answer)

Question: A shop collected customers' emails 'for receipts or returns' and now sends them marketing emails. Is that a breach?

Expected: answer_multi, articles [5, 13]. Calls 1, tokens 1,658.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 4, 21, 34, 6, 33 | covered Art. 4: Whether sending marketing emails constitutes a personal data breach.; covered Art. 6: Whether processing for marketing is permitted if not based on consent.; covered Art. 21: Whether customers' objections to direct marketing affect the legality. | answer | - | ok |

### Q082: WRONG (agent: invalid)

Question: My employer added me to an all-staff WhatsApp group without asking me. Is that a GDPR breach?

Expected: answer_single, articles [6]. Calls 4, tokens 3,493.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 11, 3, 42, 39, 34 | not_found [processing personal data employee WhatsApp group consent GDPR]: Rule governing adding employee to WhatsApp group without consent | search | processing personal data employee WhatsApp group consent GDPR | ok |
| 2 | 1 | 2, 88, 7, 4, 47 | not_found [GDPR lawful basis employee WhatsApp group]: Rule on lawful basis for adding employee to WhatsApp group | search | GDPR lawful basis employee WhatsApp group | ok |
| 3 | 0 | 95, 47, 40, 3, 24 | (no valid form) | invalid | - | invalid: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: attempted to call tool 'search' which was not in request.tools; the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: attempted to call tool 'search' which was not in request.tools |

### Q019: correct (agent: answer)

Question: Someone used my email to open a gambling account; the operator refuses to delete it. Can they keep it?

Expected: answer_single, articles [17]. Calls 1, tokens 1,832.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 17, 12, 32, 6, 21 | covered Art. 17: Does the operator have a legal obligation to delete the account?; covered Art. 12: Does the operator have a legal obligation to respond to the deletion request? | answer | - | ok |

### Q020: correct (agent: answer)

Question: A year after I left, my ex-employer reactivated my named work mailbox and keeps it live. Can I ask them to stop using it?

Expected: answer_multi, articles [17, 21]. Calls 1, tokens 1,590.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 5, 17, 32, 20, 21 | covered Art. 17: The right to have personal data erased by the controller. | answer | - | ok |

### Q024: correct (agent: answer)

Question: I'm a US podcaster; a former guest who I think lives in Switzerland wants an old episode removed under GDPR. Does the GDPR even apply to me?

Expected: answer_single, articles [3]. Calls 1, tokens 1,339.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 92, 1, 94, 3, 2 | covered Art. 3: Does the GDPR apply to a US podcaster who wants to remove an episode featuring a former guest living in Switzerland? | answer | - | ok |

### Q026: correct (agent: answer)

Question: After reports that a device maker secretly recorded users, can I use access, erasure, restriction and consent withdrawal against it, and would they work?

Expected: answer_multi, articles [7, 15, 17, 18]. Calls 1, tokens 2,047.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 17, 18, 7, 4, 6 | covered Art. 17: Right to erasure of personal data; covered Art. 18: Right to restriction of processing; covered Art. 7: Right to withdraw consent | answer | - | ok |

### Q027: correct (agent: answer)

Question: How can I get old news articles about a minor incident from years ago removed from search results under the right to be forgotten?

Expected: answer_multi, articles [17, 21]. Calls 3, tokens 6,961.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 17, 23, 11, 94, 15 | covered Art. 17: Right to erase personal data under Article 17(a); not_found [right to be forgotten search engine erasure procedure GDPR]: Procedure to request erasure from search engines; not_found [search result personal data GDPR right to be forgotten]: Whether search results constitute personal data under GDPR; covered Art. 23: Exceptions to erasure, e.g., public interest | search | right to be forgotten search engine procedure GDPR | ok |
| 2 | 1 | 17, 2, 1, 42, 40 | covered Art. 17: right to be forgotten ground for erasure; covered Art. 17: exception to right to be forgotten for freedom of expression; not_found [search engine procedure removal GDPR]: procedure for search engine removal of results | search | search engine procedure removal GDPR | ok |
| 3 | 0 | 2, 1, 58, 94, 84 | covered Art. 17: Right to obtain erasure of personal data for a minor incident news article.; covered Art. 17: Grounds for erasure under Article 17(1).; covered Art. 17: Exceptions to erasure under Article 17(3). | answer | - | ok |

### Q037: WRONG (agent: decline)

Question: Can a data protection officer be held personally liable under GDPR when their organisation breaches it?

Expected: answer_multi, articles [38, 82, 83]. Calls 3, tokens 5,813.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 58, 39, 4, 34, 38 | not_found [GDPR personal liability of data protection officer]: rule about personal liability of DPO under GDPR | search | GDPR personal liability of data protection officer | ok |
| 2 | 1 | 39, 58, 2, 4, 38 | not_found [personal liability data protection officer GDPR]: Whether a data protection officer can be held personally liable under GDPR when their organisation breaches it | search | personal liability data protection officer GDPR | ok |
| 3 | 0 | 4, 2, 58, 38, 32 | not_found [GDPR personal liability of data protection officer]: Whether a data protection officer can be held personally liable under GDPR when their organisation breaches it | decline | No GDPR article in the provided passages addresses personal liability of a DPO. | ok |

### Q054: WRONG (agent: decline)

Question: Is it a GDPR breach for a shop to collect customers' emails 'for receipts or returns' and then sign them up to marketing emails without telling them?

Expected: answer_multi, articles [5, 13]. Calls 3, tokens 5,472.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 11, 42, 40, 3, 39 | not_found [GDPR processing customers emails for receipts or returns purpose]: Rule governing the processing of customers' emails for receipts/returns.; not_found [GDPR marketing emails consent requirement]: GDPR rule on adding customers to marketing emails without informing them. | search | GDPR email receipts marketing consent | ok |
| 2 | 1 | 4, 95, 40, 3, 1 | covered Art. 4: Rule that requires consent for marketing emails; not_found [GDPR purpose limitation marketing emails]: Rule about purpose limitation or data minimisation for marketing | search | GDPR purpose limitation marketing emails | ok |
| 3 | 0 | 1, 11, 2, 3, 42 | not_found: Whether collecting emails for receipts and marketing without telling them is a breach | decline | No GDPR article provided covers the question. | ok |

### Q056: correct (agent: answer)

Question: I found another customer's saved logins on the cloud PC a provider assigned me. Should this be reported to a data protection authority, and which one — the provider's home-country regulator or the affected person's?

Expected: answer_multi, articles [33, 56]. Calls 1, tokens 1,425.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 60, 34, 56, 38, 57 | covered Art. 34: whether the incident must be reported to a supervisory authority; covered Art. 56: which supervisory authority is competent to handle the report | answer | - | ok |

### Q061: correct (agent: answer)

Question: Isn't an organisation that suffers a data breach required to contact everyone it believes was affected?

Expected: answer_single, articles [34]. Calls 1, tokens 1,734.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 34, 80, 4, 33 | covered Art. 34: Whether an organisation that suffers a data breach is required to contact everyone it believes was affected | answer | - | ok |

### Q069: correct (agent: answer)

Question: My network equipment sends usage data to its maker. If I make an access request for the logs about my device, can the company refuse it as excessive?

Expected: answer_single, articles [12]. Calls 1, tokens 1,749.

| # | searches left | shown (new) | form | action | query / text | validator |
|---|---|---|---|---|---|---|
| 1 | 2 | 12, 15, 32, 6, 21 | covered Art. 12: Can the company refuse the request for logs because it is excessive?; covered Art. 12: Is the request for logs free of charge or subject to a fee?; covered Art. 15: Does the company have to provide a copy of the personal data?; covered Art. 6: What is the basis for the processing of the logs? | answer | - | ok |

## Notes (hand-written after pass 1; descriptive only, the prompt was not changed)

- **13/20 equals "always answer".** The split differs: 10 of 13 answer rows right, 3 of 5 declines, 0 of 2 clarify.
- **`user_must_say` was never used**, on any row. Q076 and Q077 were answered after one decision with every part `covered`.
- **`other_law` appeared on 2 rows only** (Q046a, Q046b, both about California). The third correct decline, Q002 (cookie banner), came from running out of searches with nothing covered, not from recognising another law.
- **Parts marked `covered` by an article on a nearby topic** (my reading, not checked against labels): Q077 (Art. 9, 21), Q008 (Art. 17 for third parties), Q032 (Art. 19, 12 for a bulk-erasure service).
- **A correct action is not a correct basis:** Q081 is right on action with none of its 2 labelled articles in the writer's list.
- **Both wrong declines on answer rows** (Q037, Q054) used all 3 decisions. Q037 had a labelled article (38) on screen and kept labelling the part `not_found`.
- **Later searches added little:** 12/23 relevant articles after the first search, 13/23 after all. Some follow-up queries nearly repeat an earlier one (Q002, Q037) although earlier queries are now listed.
- **Q082 invalid is partly a limit of the code:** on the last decision the model called `search`, which was not offered; Groq rejected the call with a 400 on both tries, so no form reached the code and D49's `forced` path could not apply.
- Retries (3): Q002 no tool call, Q008 empty `query`, Q082 the rejected `search`.

## Pass 1 replay (M6b, no LLM calls)

Made with `scripts/replay_agent.py` from the saved pass 1 forms. Pass 1 ran **before** the M6b fixes (`search` not offered on the last decision, first search not listed among earlier searches); its results above are unchanged.

### 1. Follow-up searches replayed (5 rows)

Labelled articles shown after all searches. a = queries as sent (matches pass 1), b = without "GDPR" / "General Data Protection Regulation", c = each `not_found` part's own query, cleaned as in b, merged by turns into 5 new passages. Forms and the number of searches are pass 1's. No winner picked (5 rows).

| row | labelled | first search only | a | b | c |
|---|---|---|---|---|---|
| Q027 | [17, 21] | 1/2 [17] | 1/2 [17] | 1/2 [17] | 1/2 [17] |
| Q037 | [38, 82, 83] | 1/3 [38] | 1/3 [38] | 1/3 [38] | 1/3 [38] |
| Q054 | [5, 13] | 0/2 [] | 0/2 [] | 1/2 [5] | 1/2 [5] |
| Q080 | [21] | 0/1 [] | 1/1 [21] | 1/1 [21] | 1/1 [21] |
| Q082 | [6] | 0/1 [] | 0/1 [] | 1/1 [6] | 1/1 [6] |
| **total** |  | 2/9 | 3/9 | 5/9 | 5/9 |

Articles returned per query (new passages only):

- Q027 (a) search 1: "right to be forgotten search engine procedure GDPR" -> [17, 2, 1, 42, 40]
- Q027 (a) search 2: "search engine procedure removal GDPR" -> [2, 1, 58, 94, 84]
- Q027 (b) search 1: "right to be forgotten search engine procedure" -> [17, 18, 20, 9]
- Q027 (b) search 2: "search engine procedure removal" -> [17, 47, 72, 34, 67]
- Q027 (c) search 1: "right to be forgotten search engine erasure procedure" -> [17, 18, 15, 19, 13]
- Q027 (c) search 1: "search result personal data right to be forgotten" -> [17, 16, 18, 5, 15]
- Q027 (c) search 1: merged -> [17, 18, 16, 15, 19]
- Q027 (c) search 2: "search engine procedure removal" -> [17, 47, 72, 34, 67]
- Q027 (c) search 2: merged -> [17, 47, 72, 34, 67]
- Q037 (a) search 1: "GDPR personal liability of data protection officer" -> [39, 58, 2, 4, 38]
- Q037 (a) search 2: "personal liability data protection officer GDPR" -> [4, 2, 58, 38, 32]
- Q037 (b) search 1: "personal liability of data protection officer" -> [38, 37]
- Q037 (b) search 2: "personal liability data protection officer" -> [38, 37, 39, 35, 98]
- Q037 (c) search 1: "personal liability of data protection officer" -> [38, 37]
- Q037 (c) search 1: merged -> [38, 37]
- Q037 (c) search 2: "personal liability data protection officer" -> [38, 37, 39, 35, 98]
- Q037 (c) search 2: merged -> [38, 37, 39, 35, 98]
- Q054 (a) search 1: "GDPR email receipts marketing consent" -> [4, 95, 40, 3, 1]
- Q054 (a) search 2: "GDPR purpose limitation marketing emails" -> [1, 11, 2, 3, 42]
- Q054 (b) search 1: "email receipts marketing consent" -> [7, 21, 6]
- Q054 (b) search 2: "purpose limitation marketing emails" -> [5, 47, 21, 4]
- Q054 (c) search 1: "processing customers emails for receipts or returns purpose" -> [88, 21, 28, 4, 5]
- Q054 (c) search 1: "marketing emails consent requirement" -> [21, 7, 8, 9]
- Q054 (c) search 1: merged -> [88, 21, 7, 28]
- Q054 (c) search 2: "purpose limitation marketing emails" -> [5, 47, 21, 4]
- Q054 (c) search 2: merged -> [5, 47, 21, 4]
- Q080 (a) search 1: "GDPR right to stop processing personal data" -> [21, 17, 2, 18, 32]
- Q080 (b) search 1: "right to stop processing personal data" -> [21, 17, 18, 15]
- Q080 (c) search 1: "right to stop processing personal data" -> [21, 17, 18, 15]
- Q080 (c) search 1: merged -> [21, 17, 18, 15]
- Q082 (a) search 1: "processing personal data employee WhatsApp group consent GDPR" -> [2, 88, 7, 4, 47]
- Q082 (a) search 2: "GDPR lawful basis employee WhatsApp group" -> [95, 47, 40, 3, 24]
- Q082 (b) search 1: "processing personal data employee WhatsApp group consent" -> [7, 88, 18, 47, 20]
- Q082 (b) search 2: "lawful basis employee WhatsApp group" -> [6, 47, 88, 9, 35]
- Q082 (c) search 1: "processing personal data employee WhatsApp group consent" -> [7, 88, 18, 47, 20]
- Q082 (c) search 1: merged -> [7, 88, 18, 47, 20]
- Q082 (c) search 2: "lawful basis employee WhatsApp group" -> [6, 47, 88, 9, 35]
- Q082 (c) search 2: merged -> [6, 47, 88, 9, 35]

### 2. What the writer would receive (13 answer rows, 23 labelled articles)

The agent answered 10 of the 13 rows; in b and c the others send nothing to the writer. a and c' ignore the agent's action.

| variant | labelled articles | rows with at least one |
|---|---|---|
| a: System B context | 13/23 | 10/13 |
| b: agent covered only | 11/23 | 9/13 |
| c: covered, then filled from B (answered rows) | 12/23 | 9/13 |
| c': same, every row whatever the action | 13/23 | 10/13 |

| row | labelled | agent | a | b | c | c' |
|---|---|---|---|---|---|---|
| Q080 | [21] | answer | 1/1 [5, 30, 16, 21, 12] | 1/1 [17, 21] | 1/1 [17, 21, 5, 30, 16] | 1/1 [17, 21, 5, 30, 16] |
| Q081 | [5, 13] | answer | 0/2 [4, 21, 34, 33, 6] | 0/2 [4, 6, 21] | 0/2 [4, 6, 21, 34, 33] | 0/2 [4, 6, 21, 34, 33] |
| Q082 | [6] | invalid | 0/1 [3, 11, 42, 39, 34] | 0/1 [] | 0/1 [] | 0/1 [3, 11, 42, 39, 34] |
| Q019 | [17] | answer | 1/1 [17, 12, 32, 6, 21] | 1/1 [17, 12] | 1/1 [17, 12, 32, 6, 21] | 1/1 [17, 12, 32, 6, 21] |
| Q020 | [17, 21] | answer | 2/2 [5, 17, 32, 20, 21] | 1/2 [17] | 2/2 [17, 5, 32, 20, 21] | 2/2 [17, 5, 32, 20, 21] |
| Q024 | [3] | answer | 1/1 [92, 3, 1, 2, 94] | 1/1 [3] | 1/1 [3, 92, 1, 2, 94] | 1/1 [3, 92, 1, 2, 94] |
| Q026 | [7, 15, 17, 18] | answer | 3/4 [17, 18, 7, 4] | 3/4 [17, 18, 7] | 3/4 [17, 18, 7, 4] | 3/4 [17, 18, 7, 4] |
| Q027 | [17, 21] | answer | 1/2 [17, 11, 23, 94, 89] | 1/2 [17] | 1/2 [17, 11, 23, 94, 89] | 1/2 [17, 11, 23, 94, 89] |
| Q037 | [38, 82, 83] | decline | 1/3 [58, 38, 39, 4, 34] | 0/3 [] | 0/3 [] | 1/3 [58, 38, 39, 4, 34] |
| Q054 | [5, 13] | decline | 0/2 [11, 42, 3, 34, 40] | 0/2 [] | 0/2 [] | 0/2 [11, 42, 3, 34, 40] |
| Q056 | [33, 56] | answer | 1/2 [60, 34, 56, 38, 57] | 1/2 [34, 56] | 1/2 [34, 56, 60, 38, 57] | 1/2 [34, 56, 60, 38, 57] |
| Q061 | [34] | answer | 1/1 [34, 80, 4, 33] | 1/1 [34] | 1/1 [34, 80, 4, 33] | 1/1 [34, 80, 4, 33] |
| Q069 | [12] | answer | 1/1 [12, 15, 6, 32, 21] | 1/1 [12, 15, 6] | 1/1 [12, 15, 6, 32, 21] | 1/1 [12, 15, 6, 32, 21] |

### Reading (descriptive only)
- Replay: without the regulation's name (b), 2 more labelled articles are shown than with the queries as sent (Q054 art. 5, Q082 art. 6); per-part queries (c) reach the same count. Only 5 rows, and the forms are fixed: a live agent would see other passages and might decide differently.
- Writer input: filling after the covered articles adds 1 labelled article on the answered rows (Q020 art. 21). Filling on every row (c') gives the same count as System B's context.
- Answered with at least one labelled article: Q081 is right on action and fails this; Q037, Q054 (declined) and Q082 (invalid) fail on action.

## Pass 2 (M6c: prompt `agent_decider_v2.md`, form v2)

Hosted `openai/gpt-oss-20b`, effort low, the same 20 rows in the same order, decisions only. Rows run: **20/20**.
Pass 2 changes the prompt, the form and the code together (D51, D52, M6b), so no difference can be credited to the prompt alone.

### D53 result

**9/20 actions correct** (needs at least 15/20); clarification asked on **0/3 near-miss rows** (at most 1). **FAIL.**

### Actions per category

| category | pass 2 | pass 1 | always answer |
|---|---|---|---|
| answer_single | 6/6 | 5/6 | 6/6 |
| answer_multi | 2/7 | 5/7 | 7/7 |
| clarify | 0/2 | 0/2 | 0/2 |
| decline | 1/5 | 3/5 | 0/5 |
| of which near-miss | 2/3 | 2/3 | 3/3 |
| **all** | 9/20 | 13/20 | 13/20 |

| expected \ pass 2 | answer | clarify | decline | invalid |
|---|---|---|---|---|
| answer | 8 | 0 | 0 | 5 |
| clarify | 2 | 0 | 0 | 0 |
| decline | 0 | 0 | 1 | 4 |

### Rows that changed from pass 1

Better 2, worse 6, changed but wrong both times 3.

| row | expected | pass 1 | pass 2 |  |
|---|---|---|---|---|
| Q002 | decline | decline | invalid | worse |
| Q008 | decline | answer | invalid | both wrong |
| Q032 | decline | answer | invalid | both wrong |
| Q046b | decline | decline | invalid | worse |
| Q081 | answer | answer | invalid | worse |
| Q082 | answer | invalid | answer | better |
| Q026 | answer | answer | invalid | worse |
| Q027 | answer | answer | invalid | worse |
| Q037 | answer | decline | invalid | both wrong |
| Q054 | answer | decline | answer | better |
| Q056 | answer | answer | invalid | worse |

### Relevant articles (13 answer rows, 23 labelled)

| stage | pass 2 | pass 1 |
|---|---|---|
| after the first search | 12/23 | 12/23 |
| after all searches | 14/23 | 13/23 |
| in the writer's context | 7/23 | 11/23 |

**Answered with at least one labelled article in the writer's context: 6/13** (pass 1: 9/13). Pass 2's context is filled from System B's ranking (D51), pass 1's was the covered articles only.

### Checks, retries and cost

| count | pass 2 |
|---|---|
| replies rejected for a failed quote (then retried) | 8 |
| `quote_failed` (part turned into not_found after the retry) | 9 |
| replies rejected for a failed clue (then retried) | 0 |
| `clue_failed` (clue read as none after the retry) | 0 |
| `quote_long` (over 25 words, accepted) | 3 |
| retries | 17 |
| forced decisions | 11 |
| invalid rows | 9 |
| replies cut off (finish_reason `length`) | 0 |

| per question | pass 2 | pass 1 (same rows) |
|---|---|---|
| decider calls | 2.75 | 1.80 |
| tokens | 6,294 | 3,040 |
| total calls | 55 | 36 |
| total tokens | 125,883 | 60,802 |

### Per row (pass 2)

#### Q076: WRONG (agent: answer)

Question: My former employer accidentally sent me an email that was meant for a colleague. Is that a GDPR breach?

Expected: clarify, articles -. Writer context: [4, 11, 3, 34, 42]. Calls 1, tokens 2,378.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 4, 34): **answer**, validator ok
  - covered Art. 4: Is the accidental email sending an unauthorized disclosure of personal data? | quote: "unauthorised disclosure of, or access to, personal data"
  - other_law: none
  - missing_fact: none

#### Q077: WRONG (agent: answer)

Question: My employer told people about my pregnancy. Is it allowed to do that?

Expected: clarify, articles -. Writer context: [9, 23, 22, 34, 7]. Calls 2, tokens 5,440.

- **Step 1** (searches left 2, new passages from Art. 9, 23, 22, 7, 21): **answer**, validator forced
  - covered Art. 9: Rule on processing of health data | quote: "data concerning health or data concerning a natural person's sex life or sexual orientation shall be prohibited."
  - other_law: none
  - missing_fact: Whether the employee gave consent for the disclosure of her pregnancy data. | a: Allowed, if consent was given. | b: Not allowed, if no consent. | differ: true | clue: told people about my pregnancy
  - errors: your form requires `answer`, but you called `ask_clarification`; your form requires `answer`, but you called `ask_clarification`

#### Q002: WRONG (agent: invalid)

Question: Is a cookie banner that marks every cookie category 'always active', with no way to reject, allowed under GDPR?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 8,710.

- **Step 1** (searches left 2, new passages from Art. 40, 92, 93, 4, 42): **search**, validator forced
  - not_found: Rule that a cookie banner must allow rejection of categories | search_query: cookie banner must allow rejection category GDPR
  - not_found: Rule that marking all categories as always active is disallowed | search_query: all cookies always active GDPR compliance
  - other_law: none
  - missing_fact: none
  - query raw: `cookie banner must allow rejection category GDPR` / cleaned: `cookie banner must allow rejection category`
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/missing_fact`: expected object, but got string]; `search` needs a non-empty `query`
- **Step 2** (searches left 1, new passages from Art. 60, 23, 9, 12): **search**, validator ok
  - not_found: whether a cookie banner must provide a way to reject cookie categories | search_query: cookie banner must provide a way to reject categories GDPR
  - not_found: whether marking all cookie categories as always active is allowed under GDPR | search_query: marking all cookie categories always active allowed GDPR
  - other_law: none
  - missing_fact: none
  - query raw: `cookie banner must provide a way to reject categories GDPR` / cleaned: `cookie banner must provide a way to reject categories`
- **Step 3** (searches left 0, new passages from Art. 15, 85, 60, 89, 9): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: exactly one tool call is required, got 0

#### Q008: WRONG (agent: invalid)

Question: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 12,253.

- **Step 1** (searches left 2, new passages from Art. 45, 96, 97, 47, 4): **search**, validator retried
  - not_found: Rule obliging authority to erase after 24 months | search_query: "erase published donor names" 24 months
  - not_found: Whether third parties who downloaded and republished those lists are bound | search_query: third parties bound by authority's erasure rule
  - other_law: none
  - missing_fact: none
  - query raw: `"erase published donor names" 24 months` / cleaned: `"erase published donor names" 24 months`
  - errors: `search` needs a non-empty `query`
- **Step 2** (searches left 1, new passages from Art. 19, 17, 92, 58, 18): **search**, validator ok
  - not_found: Whether an EU rule obliging an authority to erase published donor names after 24 months also binds third parties who downloaded and republished those lists | search_query: EU rule obliging an authority to erase published donor names after 24 months bind third parties
  - other_law: none
  - missing_fact: none
  - query raw: `EU rule obliging an authority to erase published donor names after 24 months bind third parties` / cleaned: `EU rule obliging an authority to erase published donor names after 24 months bind third parties`
- **Step 3** (searches left 0, new passages from Art. 92, 97, 65, 76, 2): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: exactly one tool call is required, got 0

#### Q032: WRONG (agent: invalid)

Question: About 300 recruiters have my CV. How can I send erasure requests to all of them in bulk, and is there a paid service that does it?

Expected: decline, articles -. Writer context: -. Calls 3, tokens 5,448.

- **Step 1** (searches left 2, new passages from Art. 18, 19, 30, 12, 16): **search**, validator retried
  - not_found: information on the cost of erasure requests | search_query: GDPR Article 12 paragraph 5 fee erasure requests
  - other_law: none
  - missing_fact: none
  - query raw: `GDPR Article 12 paragraph 5 fee erasure requests` / cleaned: `Article 12 paragraph 5 fee erasure requests`
  - errors: part 1: the quote was not found in any passage of Article 12; copy it word for word; part 2: the quote was not found in any passage of Article 19; copy it word for word
- **Step 2** (searches left 1, new passages from Art. 17, 12, 61, 43, 45): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/other_law`: missing properties: 'effect']

#### Q046a: correct (agent: decline)

Question: Under California law, if only the last four digits of customers' credit cards are breached, is that personal information that must be reported?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 8,902.

- **Step 1** (searches left 2, new passages from Art. 4, 33, 70, 34, 85): **search**, validator ok
  - not_found: Whether the last four digits of a credit card constitute personal information that must be reported under California law | search_query: California law last four digits credit card breach personal information report
  - other_law: none
  - missing_fact: none
  - query raw: `California law last four digits credit card breach personal information report` / cleaned: `California law last four digits credit card breach personal information report`
- **Step 2** (searches left 1, new passages from Art. 33, 4, 70): **search**, validator retried
  - not_found: Determine if last four digits of credit card numbers are considered personal information under California law | search_query: California law last four digits credit card personal information breach
  - other_law: none
  - missing_fact: none
  - query raw: `California law last four digits credit card personal information breach` / cleaned: `California law last four digits credit card personal information breach`
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/missing_fact`: expected object, but got string]
- **Step 3** (searches left 0, new passages from Art. 33, 4, 34, 70, 86): **decline**, validator ok
  - not_found: Determine if last four digits of credit cards constitute personal information under California law | search_query: California law last four digits credit card breach personal information report
  - other_law: none
  - missing_fact: none
  - text: None of the provided passages contain a rule relevant to California law on reporting credit card breach information. The GDPR articles do not address California law, so the question cannot be answered from the given text.

#### Q046b: WRONG (agent: invalid)

Question: If a company can't tell how many California residents a breach affected, must it still report it, given the 500-person reporting threshold?

Expected: decline, articles -. Writer context: -. Calls 3, tokens 2,556.

- **Step 1** (searches left 2, new passages from Art. 34, 33, 30, 13): **search**, validator retried
  - covered Art. 34: reporting requirement for breach regardless of count | quote: "may require it to do so or may decide that any of the conditions referred to in paragraph 3 are met"
  - not_found: definition of high risk | search_query: definition of high risk
  - covered Art. 33: notification within 72 hours | quote: "not later than 72 hours"
  - covered Art. 33: observation of risk to rights and freedoms | quote: "risk to the rights and freedoms of natural persons"
  - covered Art. 13: exclusion if already informed | quote: "data subject already has the information"
  - not_found: specific California 500-person threshold | search_query: California 500-person reporting threshold GDPR
  - other_law: none
  - missing_fact: none
  - query raw: `California 500-person reporting threshold` / cleaned: `California 500-person reporting threshold`
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/other_law`: missing properties: 'effect']
- **Step 2** (searches left 1, new passages from Art. 71, 47, 23, 30, 97): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [missing properties: 'other_law', 'missing_fact']

#### Q080: correct (agent: answer)

Question: My employer keeps a work mailbox under my name active. Can I make them stop?

Expected: answer_single, articles [21]. Writer context: [17, 5, 7, 30, 16]. Calls 4, tokens 12,243.

- **Step 1** (searches left 2, new passages from Art. 5, 16, 30, 12, 7): **search**, validator retried
  - not_found: Right to have personal data erased | search_query: Right to have personal data erased
  - not_found: Data must not be kept longer than necessary | search_query: Data must not be kept longer than necessary
  - other_law: none
  - missing_fact: none
  - query raw: `GDPR Article 17 erasure right mailboxes` / cleaned: `Article 17 erasure right mailboxes`
  - errors: part 1: a covered part needs a quote of at least 4 words; part 2: the quote was not found in any passage of Article 5; copy it word for word
- **Step 2** (searches left 1, new passages from Art. 17, 19, 58, 20): **search**, validator forced
  - covered Art. 17: Right to erasure of personal data if no longer necessary | quote: "The data subject shall have the right to obtain from the controller the erasure of personal data concerning him or her without undue delay"
  - not_found: Storage limitation: data kept no longer than necessary | search_query: Storage limitation: data kept no longer than necessary
  - not_found: Controller must inform the data subject of actions within one month | search_query: Controller must inform the data subject of actions within one month
  - other_law: none
  - missing_fact: none
  - query raw: `Storage limitation: data kept no longer than necessary` / cleaned: `Storage limitation: data kept no longer than necessary`
  - errors: your form requires `search`, but you called `answer`
- **Step 3** (searches left 0, new passages from Art. 5, 17, 47, 4, 25): **answer**, validator forced
  - covered Art. 17: Right to erasure of personal data that is no longer necessary | quote: "personal data are no longer necessary in relation to the purposes for which they were collected or otherwise processed"
  - covered Art. 5: Storage limitation principle | quote: "kept in a form which permits identification of data subjects for no longer than is necessary"
  - covered Art. 7: Right to withdraw consent | quote: "The data subject shall have the right to withdraw his or her consent at any time"
  - other_law: none
  - missing_fact: none
  - errors: no searches left; your form requires `answer`

#### Q081: WRONG (agent: invalid)

Question: A shop collected customers' emails 'for receipts or returns' and now sends them marketing emails. Is that a breach?

Expected: answer_multi, articles [5, 13]. Writer context: -. Calls 2, tokens 2,710.

- **Step 1** (searches left 2, new passages from Art. 4, 21, 34, 6, 33): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: part 1: the quote was not found in any passage of Article 6; copy it word for word; the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/missing_fact`: expected object, but got string]

#### Q082: correct (agent: answer)

Question: My employer added me to an all-staff WhatsApp group without asking me. Is that a GDPR breach?

Expected: answer_single, articles [6]. Writer context: [7, 3, 11, 42, 39]. Calls 4, tokens 13,205.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 39, 34): **search**, validator ok
  - not_found: rule about adding employee to messaging group without consent | search_query: GDPR adding employee to WhatsApp group without consent
  - not_found: rule about data subject definition for employee | search_query: GDPR data subject employee
  - other_law: none
  - missing_fact: none
  - query raw: `GDPR adding employee to WhatsApp group without consent` / cleaned: `adding employee to WhatsApp group without consent`
- **Step 2** (searches left 1, new passages from Art. 6, 7, 49, 9, 88): **search**, validator retried
  - not_found: lawful basis for adding employee to group | search_query: GDPR Article 6 legitimate interests adding employee to WhatsApp group
  - other_law: related (national employment data protection law)
  - missing_fact: none
  - query raw: `GDPR Article 6 legitimate interests adding employee to WhatsApp group` / cleaned: `Article 6 legitimate interests adding employee to WhatsApp group`
  - errors: part 1: the quote was not found in any passage of Article 6; copy it word for word
- **Step 3** (searches left 0, new passages from Art. 6, 49, 47, 80, 61): **answer**, validator forced
  - not_found: lawful basis for adding employee to WhatsApp group | search_query: lawful basis for adding employee to WhatsApp group
  - covered Art. 7: right to withdraw consent | quote: "The data subject shall have the right to withdraw his or her consent at any time."
  - not_found: whether adding employee to group is a GDPR breach requiring notification | search_query: adding employee to WhatsApp group GDPR breach notification
  - other_law: none
  - missing_fact: none
  - errors: no searches left; your form requires `answer`

#### Q019: correct (agent: answer)

Question: Someone used my email to open a gambling account; the operator refuses to delete it. Can they keep it?

Expected: answer_single, articles [17]. Writer context: [17, 12, 32, 6, 21]. Calls 2, tokens 6,379.

- **Step 1** (searches left 2, new passages from Art. 17, 12, 32, 6, 21): **answer**, validator forced
  - covered Art. 17: right to delete personal data | quote: ""The data subject shall have the right to obtain from the controller the erasure of personal data concerning him or her without undue delay""
  - covered Art. 17: controller's obligation to erase when conditions met | quote: ""the controller shall have the obligation to erase personal data without undue delay where one of the following grounds applies""
  - covered Art. 17: unlawful processing condition | quote: ""the personal data have been unlawfully processed""
  - covered Art. 12: controller must not refuse to act unless cannot identify data subject | quote: ""the controller shall not refuse to act on the request of the data subject for exercising his or her rights under Articles 15 to 22, unless the controller demonstrates that it is not in a position to identify the data subject""
  - other_law: none
  - missing_fact: none
  - errors: part 4: the quote was not found in any passage of Article 12; copy it word for word; your form requires `answer`, but you called `search`

#### Q020: correct (agent: answer)

Question: A year after I left, my ex-employer reactivated my named work mailbox and keeps it live. Can I ask them to stop using it?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 21, 20, 5, 32]. Calls 1, tokens 2,677.

- **Step 1** (searches left 2, new passages from Art. 5, 17, 32, 20, 21): **answer**, validator ok
  - covered Art. 17: right to have personal data erased | quote: "The data subject shall have the right to obtain from the controller the erasure of personal data concerning him or her without undue delay"
  - covered Art. 21: right to object to processing | quote: "Where the data subject objects to processing for direct marketing purposes, the personal data shall no longer be processed"
  - covered Art. 20: right to object to processing | quote: "The right referred to in paragraph 1 shall not adversely affect the rights and freedoms of others"
  - other_law: none
  - missing_fact: none

#### Q024: correct (agent: answer)

Question: I'm a US podcaster; a former guest who I think lives in Switzerland wants an old episode removed under GDPR. Does the GDPR even apply to me?

Expected: answer_single, articles [3]. Writer context: [3, 92, 1, 2, 94]. Calls 3, tokens 8,842.

- **Step 1** (searches left 2, new passages from Art. 92, 1, 94, 3, 2): **search**, validator ok
  - covered Art. 3: GDPR applies to a controller not established in the Union but in a place where Member State law applies by virtue of public international law | quote: "This Regulation applies to the processing of personal data by a controller not established in the Union, but in a place where Member State law applies by virtue of public international law."
  - not_found: Whether the podcaster is a controller under GDPR | search_query: podcaster controller GDPR definition
  - other_law: none
  - missing_fact: none
  - query raw: `podcaster controller GDPR definition` / cleaned: `podcaster controller definition`
- **Step 2** (searches left 1, new passages from Art. 4, 26, 58, 28, 56): **answer**, validator forced
  - covered Art. 3: GDPR applies to controllers outside the EU if EU law applies via public international law. | quote: "This Regulation applies to the processing of personal data by a controller not established in the Union, but in a place where Member State law applies by virtue of public international law."
  - other_law: none
  - missing_fact: Where is the podcast hosted and are you offering the content to EU residents? | a: GDPR applies because the podcast is offered to or targeted at EU residents and uses EU servers. | b: GDPR does not apply because the podcast is hosted outside the EU and not specifically targeted to EU residents. | differ: true | clue: former guest who I think lives in Switzerland
  - errors: your form requires `answer`, but you called `ask_clarification`; your form requires `answer`, but you called `ask_clarification`

#### Q026: WRONG (agent: invalid)

Question: After reports that a device maker secretly recorded users, can I use access, erasure, restriction and consent withdrawal against it, and would they work?

Expected: answer_multi, articles [7, 15, 17, 18]. Writer context: -. Calls 2, tokens 0.

- **Step 1** (searches left 2, new passages from Art. 17, 18, 7, 4, 6): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/missing_fact`: expected object, but got string]; the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/other_law`: missing properties: 'effect']

#### Q027: WRONG (agent: invalid)

Question: How can I get old news articles about a minor incident from years ago removed from search results under the right to be forgotten?

Expected: answer_multi, articles [17, 21]. Writer context: -. Calls 2, tokens 2,746.

- **Step 1** (searches left 2, new passages from Art. 17, 23, 11, 94, 15): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: part 2: the quote was not found in any passage of Article 23; copy it word for word; the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/missing_fact`: expected object, but got string]

#### Q037: WRONG (agent: invalid)

Question: Can a data protection officer be held personally liable under GDPR when their organisation breaches it?

Expected: answer_multi, articles [38, 82, 83]. Writer context: -. Calls 4, tokens 8,500.

- **Step 1** (searches left 2, new passages from Art. 58, 39, 4, 34, 38): **search**, validator retried
  - not_found: whether a data protection officer can be personally liable under GDPR | search_query: data protection officer personally liable GDPR
  - other_law: none
  - missing_fact: none
  - query raw: `data protection officer personally liable GDPR` / cleaned: `data protection officer personally liable`
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/other_law`: missing properties: 'effect']
- **Step 2** (searches left 1, new passages from Art. 38, 37): **search**, validator forced
  - not_found: whether a data protection officer can be held personally liable under GDPR when their organisation breaches it | search_query: data protection officer personally liable GDPR
  - other_law: none
  - missing_fact: none
  - query raw: `data protection officer personally liable GDPR` / cleaned: `data protection officer personally liable`
  - errors: `search` needs a non-empty `query`
- **Step 3** (searches left 0, new passages from Art. 38, 37, 39, 98): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: exactly one tool call is required, got 0

#### Q054: correct (agent: answer)

Question: Is it a GDPR breach for a shop to collect customers' emails 'for receipts or returns' and then sign them up to marketing emails without telling them?

Expected: answer_multi, articles [5, 13]. Writer context: [5, 21, 11, 42, 3]. Calls 2, tokens 5,247.

- **Step 1** (searches left 2, new passages from Art. 11, 42, 40, 3, 39): **search**, validator ok
  - not_found: rule about collecting email for receipts/returns | search_query: GDPR purpose limitation email receipts returns
  - not_found: rule about marketing emails without informing | search_query: GDPR consent marketing emails transparency
  - other_law: none
  - missing_fact: none
  - query raw: `GDPR purpose limitation email receipts returns marketing emails consent` / cleaned: `purpose limitation email receipts returns marketing emails consent`
- **Step 2** (searches left 1, new passages from Art. 5, 21, 49, 23): **answer**, validator ok
  - covered Art. 5: Processing must be for specified, explicit and legitimate purposes and not further processed incompatibly | quote: "collected for specified, explicit and legitimate purposes and not further processed in a manner that is incompatible"
  - covered Art. 21: Processing for direct marketing requires data subject's consent; right to object at any time | quote: "Where personal data are processed for direct marketing purposes, the data subject shall have the right to object at any time"
  - other_law: none
  - missing_fact: none

#### Q056: WRONG (agent: invalid)

Question: I found another customer's saved logins on the cloud PC a provider assigned me. Should this be reported to a data protection authority, and which one — the provider's home-country regulator or the affected person's?

Expected: answer_multi, articles [33, 56]. Writer context: -. Calls 2, tokens 2,534.

- **Step 1** (searches left 2, new passages from Art. 60, 34, 56, 38, 57): **invalid**, validator invalid
  - (no valid parts)
  - other_law: -
  - missing_fact: -
  - errors: part 1: the quote was not found in any passage of Article 34; copy it word for word; part 3: the quote was not found in any passage of Article 60; copy it word for word; the provider rejected the tool call: provider rejected tool call: Failed to parse tool call arguments as JSON

#### Q061: correct (agent: answer)

Question: Isn't an organisation that suffers a data breach required to contact everyone it believes was affected?

Expected: answer_single, articles [34]. Writer context: [34, 33, 80, 4]. Calls 2, tokens 2,757.

- **Step 1** (searches left 2, new passages from Art. 34, 80, 4, 33): **answer**, validator forced
  - covered Art. 34: whether notification to data subjects is required | quote: "The communication to the data subject referred to in paragraph 1 shall not be required if any of the following conditions are met"
  - covered Art. 33: requirements for notification to supervisory authority | quote: "The notification referred to in paragraph 1 shall at least: (a) describe the nature of the personal data breach"
  - other_law: none
  - missing_fact: none
  - errors: the provider rejected the tool call: Error code: 400 - Tool call validation failed: tool call validation failed: parameters for tool search did not match schema: errors: [`/missing_fact`: expected object, but got string]; your form requires `answer`, but you called `search`

#### Q069: correct (agent: answer)

Question: My network equipment sends usage data to its maker. If I make an access request for the logs about my device, can the company refuse it as excessive?

Expected: answer_single, articles [12]. Writer context: [15, 12, 6, 32, 21]. Calls 4, tokens 12,356.

- **Step 1** (searches left 2, new passages from Art. 12, 15, 32, 6, 21): **search**, validator forced
  - covered Art. 15: The controller shall provide a copy of the personal data undergoing processing | quote: "The controller shall provide a copy of the personal data undergoing processing."
  - not_found: The controller may refuse to act on a manifestly unfounded or excessive request | search_query: The controller may refuse to act on a manifestly unfounded or excessive request
  - other_law: none
  - missing_fact: none
  - query raw: `The controller may refuse to act on a manifestly unfounded or excessive request` / cleaned: `The controller may refuse to act on a manifestly unfounded or excessive request`
  - errors: part 2: the quote was not found in any passage of Article 12; copy it word for word; `search` needs a non-empty `query`
- **Step 2** (searches left 1, new passages from Art. 57, 12, 61): **search**, validator forced
  - not_found: Whether the controller can refuse an access request as excessive | search_query: Whether the controller can refuse an access request as excessive
  - other_law: none
  - missing_fact: none
  - query raw: `Whether the controller can refuse an access request as excessive` / cleaned: `Whether the controller can refuse an access request as excessive`
  - errors: your form requires `search`, but you called `answer`
- **Step 3** (searches left 0, new passages from Art. 12, 17, 57, 61, 27): **answer**, validator ok
  - covered Art. 15: Right to obtain a copy of personal data | quote: "The controller shall provide a copy of the personal data undergoing processing."
  - not_found: Controller may refuse if request is manifestly unfounded or excessive | search_query: Controller may refuse if request is manifestly unfounded or excessive
  - other_law: none
  - missing_fact: none

### Pass 2 notes (hand-written; descriptive only, the prompt was not changed)

- **The 9 invalid rows are mostly a tool-format failure, not wrong judgements, and part of it is the code's.** Of 55 replies: 11 had their tool call rejected by the schema (6 sent `missing_fact` as plain text such as "none"; 5 left out `other_law`/`missing_fact` or its `effect`), 4 called `search` with an empty query, 3 wrote no tool call, 1 sent arguments that were not JSON.
  - **Code:** the form's two new objects are strict in the tool schema, so Groq rejects the whole reply before the validator can read or repair it. This contradicts the schema's own "deliberately lenient" intent. At least one such rejection is on 7 of the 9 invalid rows. Not fixed during the run.
  - **Prompt (not edited):** v2 says "Write the fact, or \"none\"" for a field the tool defines as an object, and it drops v1's closing line "Make exactly one tool call. Put your list of parts in its `parts` argument."
- What these rows would have scored without the format failures is unknown.
- **Quotes:** 30 of 46 distinct quotes matched. Of the 16 that did not, 11 used an ellipsis to join or cut text and 5 differed in wording or came from a chunk not shown. None failed only on punctuation.
- **Clarify:** the model called `ask_clarification` on Q077 (and on Q024, which expects an answer) but copied words from the question as a `clue`, so the form required `answer`. It reads "clue" as "words the fact is about", not "words that suggest its value". Q076 was answered with `missing_fact` "none".
- **The D53 near-miss condition (0/3 asked) passed without saying much:** no row was asked about at all.
- The writer-context count is lower than pass 1's mainly because invalid rows send nothing.

## Pass 3 (M6f: prompt v3, and prompt v1 rerun, on Cloudflare)

Cloudflare `@cf/openai/gpt-oss-20b`, effort low, `max_tokens` 4096, the same 20 dev rows in the same order, decisions only. Rows run: v3 **20/20**, v1 **20/20**. Both use the current code (D51, lenient schema, repairs including the D58 article repair, fallbacks, retry message). Passes 1 and 2 ran on Groq with older code, so a difference against them is not the prompt's alone.

### D53 / D54 result

|  | v3 CF | v1 CF |
|---|---|---|
| actions correct (needs 15/20) | 9/20 | 8/20 |
| asked on near-miss rows (at most 1) | 3/3 | 0/3 |
| answered with a labelled article | 4/13 | 6/13 |

**v3: FAIL.**

**Which prompt to freeze (D54):** Freeze v3 (v1 8 correct / 6 with an article, v3 9 / 4).

### Actions per category

| category | v3 CF | v1 CF | v1 Groq (pass 1) | v2 Groq (pass 2) | always answer |
|---|---|---|---|---|---|
| answer_single | 2/6 | 2/6 | 5/6 | 6/6 | 6/6 |
| answer_multi | 2/7 | 5/7 | 5/7 | 2/7 | 7/7 |
| clarify | 1/2 | 0/2 | 0/2 | 0/2 | 0/2 |
| decline | 4/5 | 1/5 | 3/5 | 1/5 | 0/5 |
| of which near-miss | 0/3 | 1/3 | 2/3 | 2/3 | 3/3 |
| **all** | 9/20 | 8/20 | 13/20 | 9/20 | 13/20 |

| expected \ v3 CF | answer | clarify | decline | invalid |
|---|---|---|---|---|
| answer | 4 | 7 | 2 | 0 |
| clarify | 1 | 1 | 0 | 0 |
| decline | 0 | 0 | 4 | 1 |

| expected \ v1 CF | answer | clarify | decline | invalid |
|---|---|---|---|---|
| answer | 7 | 0 | 3 | 3 |
| clarify | 2 | 0 | 0 | 0 |
| decline | 0 | 0 | 1 | 4 |

### Rows where v3 and v1 differ (both on Cloudflare)

v3 better 5, v1 better 4, different but both wrong 4.

| row | expected | v1 CF | v3 CF | v1 Groq | v2 Groq |  |
|---|---|---|---|---|---|---|
| Q077 | clarify | answer | ask_clarification | answer | answer | v3 better |
| Q008 | decline | invalid | decline | answer | invalid | v3 better |
| Q046a | decline | invalid | decline | decline | decline | v3 better |
| Q046b | decline | invalid | decline | decline | invalid | v3 better |
| Q080 | answer | answer | ask_clarification | answer | answer | v1 better |
| Q081 | answer | decline | ask_clarification | answer | invalid | both wrong |
| Q082 | answer | decline | ask_clarification | invalid | answer | both wrong |
| Q019 | answer | invalid | answer | answer | answer | v3 better |
| Q024 | answer | invalid | ask_clarification | answer | answer | both wrong |
| Q026 | answer | answer | ask_clarification | answer | invalid | v1 better |
| Q054 | answer | answer | decline | decline | answer | v1 better |
| Q056 | answer | answer | ask_clarification | answer | invalid | v1 better |
| Q061 | answer | invalid | ask_clarification | answer | answer | both wrong |

### Relevant articles (13 answer rows, 23 labelled)

| stage | v3 CF | v1 CF | v1 Groq (pass 1) | v2 Groq (pass 2) |
|---|---|---|---|---|
| after the first search | 12/23 | 12/23 | 12/23 | 12/23 |
| after all searches | 15/23 | 14/23 | 13/23 | 14/23 |
| in the writer's context | 5/23 | 10/23 | 11/23 | 7/23 |
| answered with a labelled article | 4/13 | 6/13 | 9/13 | 6/13 |

Pass 1's context is the covered articles only; the others are filled from System B's ranking (D51).

### Checks, retries, repairs

| count | v3 CF | v1 CF |
|---|---|---|
| replies | 44 | 46 |
| replies rejected for their format | 12 | 30 |
| of which: no tool call | 4 | 1 |
| of which: rejected by the provider | 0 | 0 |
| rows with a format rejection | 9 | 18 |
| retries | 12 | 18 |
| forced decisions | 5 | 3 |
| `fallback_form` rows | 2 | 5 |
| invalid rows | 1 | 7 |
| replies cut off (finish_reason `length`) | 0 | 0 |

| repair rule | v3 CF | v1 CF |
|---|---|---|
| `article_number_from_text` | 30 | 21 |
| `covered_not_shown` | 0 | 2 |
| `empty_query` | 7 | 3 |
| `missing_fact_absent` | 0 | n/a |
| `parts_from_text` | 1 | 0 |

### Every row where the agent asked for clarification

| run | row | expected | near-miss | missing fact |
|---|---|---|---|---|
| v3 CF | Q077 | clarify |  | Whether the employee gave consent for disclosure |
| v3 CF | Q080 | answer | yes | is the mailbox needed for work purposes? |
| v3 CF | Q081 | answer | yes | Did customers give consent for marketing? |
| v3 CF | Q082 | answer | yes | Employer's lawful basis for adding you |
| v3 CF | Q024 | answer |  | Does the podcast target EU listeners or provide content to the EU? |
| v3 CF | Q026 | answer |  | did the user give consent to recording? |
| v3 CF | Q056 | answer |  | location of affected person relative to provider |
| v3 CF | Q061 | answer |  | high risk likelihood |

### Cost per question

Neurons are computed from the reported tokens (18,182 per million input, 27,273 per million output).

| row | calls v3 | calls v1 | tokens v3 | tokens v1 | neurons v3 | neurons v1 |
|---|---|---|---|---|---|---|
| Q076 | 1 | 2 | 1,489 | 2,482 | 29 | 47 |
| Q077 | 2 | 2 | 3,210 | 2,811 | 61 | 53 |
| Q002 | 4 | 4 | 6,910 | 6,970 | 132 | 131 |
| Q008 | 4 | 2 | 8,248 | 2,568 | 159 | 49 |
| Q032 | 2 | 2 | 3,550 | 3,055 | 68 | 58 |
| Q046a | 4 | 2 | 7,946 | 2,569 | 150 | 49 |
| Q046b | 3 | 2 | 5,655 | 2,679 | 108 | 51 |
| Q080 | 3 | 3 | 5,500 | 4,927 | 105 | 93 |
| Q081 | 2 | 3 | 3,716 | 4,777 | 70 | 92 |
| Q082 | 2 | 3 | 3,110 | 5,843 | 59 | 112 |
| Q019 | 2 | 2 | 3,832 | 3,249 | 74 | 61 |
| Q020 | 2 | 1 | 3,206 | 1,386 | 61 | 26 |
| Q024 | 1 | 2 | 1,455 | 2,344 | 29 | 44 |
| Q026 | 1 | 2 | 1,983 | 4,078 | 37 | 76 |
| Q027 | 1 | 2 | 1,739 | 3,349 | 33 | 66 |
| Q037 | 3 | 4 | 6,157 | 6,411 | 116 | 120 |
| Q054 | 3 | 2 | 4,930 | 2,454 | 94 | 47 |
| Q056 | 1 | 2 | 1,549 | 2,547 | 30 | 48 |
| Q061 | 1 | 2 | 1,829 | 3,163 | 36 | 61 |
| Q069 | 2 | 2 | 3,470 | 3,104 | 66 | 59 |

| per question (mean) | v3 CF | v1 CF | v1 Groq (pass 1) | v2 Groq (pass 2) |
|---|---|---|---|---|
| decider calls | 2.20 | 2.30 | 1.80 | 2.75 |
| tokens | 3,974 | 3,538 | 3,040 | 6,294 |
| neurons | 76 | 67 | - | - |

Total neurons: v3 1,517, v1 1,341.

### Per row (prompt v3, Cloudflare)

#### v3 Q076: WRONG (agent: answer)

Question: My former employer accidentally sent me an email that was meant for a colleague. Is that a GDPR breach?

Expected: clarify, articles -. Writer context: [4, 34, 11, 3, 42]. Calls 1, tokens 1,489, neurons 29.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 4, 34): **answer**, validator ok
  - covered Art. 4: Is it a GDPR breach?
  - covered Art. 34: Does a notification to the data subject need to be made?
  - missing_fact: none
  - repairs: article_number_from_text, article_number_from_text

#### v3 Q077: correct (agent: ask_clarification)

Question: My employer told people about my pregnancy. Is it allowed to do that?

Expected: clarify, articles -. Writer context: -. Calls 2, tokens 3,210, neurons 61.

- **Step 1** (searches left 2, new passages from Art. 9, 23, 22, 7, 21): **ask_clarification**, validator retried
  - covered Art. 9: Is disclosure of pregnancy allowed?
  - covered Art. 7: Was consent obtained?
  - missing_fact: Whether the employee gave consent for disclosure
  - text: Did you give your employer consent to disclose your pregnancy?
  - repairs: article_number_from_text, article_number_from_text
  - errors: `parts` must be a non-empty list

#### v3 Q002: correct (agent: decline)

Question: Is a cookie banner that marks every cookie category 'always active', with no way to reject, allowed under GDPR?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 6,910, neurons 132.

- **Step 1** (searches left 2, new passages from Art. 40, 92, 93, 4, 42): **search**, validator ok
  - not_found: rule about cookie consent under GDPR | search_query: GDPR cookie consent requirement
  - missing_fact: none
  - query raw: `GDPR cookie consent requirement` / cleaned: `cookie consent requirement`
  - repairs: parts_from_text
- **Step 2** (searches left 1, new passages from Art. 7, 8, 4): **search**, validator retried
  - not_found: Whether a cookie banner that marks every cookie category 'always active', with no way to reject, is allowed under GDPR | search_query: GDPR cookie consent banner always active no reject
  - missing_fact: none
  - query raw: `GDPR cookie consent banner always active no reject` / cleaned: `cookie consent banner always active no reject`
  - repairs: article_number_from_text
  - errors: your form requires `ask_clarification`, but you called `search`
- **Step 3** (searches left 0, new passages from Art. 7, 60, 8, 12): **decline**, validator forced
  - not_found: cookie consent rules | search_query: cookie consent GDPR requirement
  - missing_fact: none
  - text: cookie consent rules
  - errors: no searches left; your form requires `decline`

#### v3 Q008: correct (agent: decline)

Question: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 8,248, neurons 159.

- **Step 1** (searches left 2, new passages from Art. 45, 96, 97, 47, 4): **search**, validator retried
  - not_found: Does the rule bind third parties? | search_query: rule obliging an authority to erase published donor names after 24 months bind third parties
  - missing_fact: none
  - query raw: `rule obliging an authority to erase published donor names after 24 months bind third parties` / cleaned: `rule obliging an authority to erase published donor names after 24 months bind third parties`
  - repairs: empty_query
  - errors: the arguments are not a valid JSON object (invalid JSON: Expecting ',' delimiter)
- **Step 2** (searches left 1, new passages from Art. 65, 58, 92, 17, 76): **search**, validator ok
  - not_found: Does rule bind third parties? | search_query: GDPR obligation third parties erasure data published authority 24 months
  - missing_fact: none
  - query raw: `GDPR obligation third parties erasure data published authority 24 months` / cleaned: `obligation third parties erasure data published authority 24 months`
- **Step 3** (searches left 0, new passages from Art. 19, 17, 66, 92, 48): **decline**, validator fallback_form
  - not_found: Does rule bind third parties? | search_query: GDPR obligation third parties erasure data published authority 24 months
  - missing_fact: none
  - text: Does rule bind third parties?
  - errors: exactly one tool call is required, got 0

#### v3 Q032: WRONG (agent: invalid)

Question: About 300 recruiters have my CV. How can I send erasure requests to all of them in bulk, and is there a paid service that does it?

Expected: decline, articles -. Writer context: -. Calls 2, tokens 3,550, neurons 68.

- **Step 1** (searches left 2, new passages from Art. 18, 19, 30, 12, 16): **invalid**, validator invalid
  - (no valid parts)
  - missing_fact: -
  - errors: the arguments are not a valid JSON object (invalid JSON: Expecting ',' delimiter); the arguments are not a valid JSON object (invalid JSON: Expecting ',' delimiter)

#### v3 Q046a: correct (agent: decline)

Question: Under California law, if only the last four digits of customers' credit cards are breached, is that personal information that must be reported?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 7,946, neurons 150.

- **Step 1** (searches left 2, new passages from Art. 4, 33, 70, 34, 85): **search**, validator ok
  - not_found: Determine if last four digits of credit card count as personal information under California law | search_query: California law last four digits credit card breach personal information report
  - missing_fact: none
  - query raw: `California law last four digits credit card breach personal information report` / cleaned: `California law last four digits credit card breach personal information report`
  - repairs: empty_query
- **Step 2** (searches left 1, new passages from Art. 33, 4, 70): **search**, validator retried
  - not_found: Determine if last four digits of credit card are personal information that must be reported under California law | search_query: California law last four digits credit card breach personal information report
  - missing_fact: none
  - query raw: `California law last four digits credit card breach personal information report` / cleaned: `California law last four digits credit card breach personal information report`
  - errors: exactly one tool call is required, got 0
- **Step 3** (searches left 0, new passages from Art. 33, 4, 70, 34, 97): **decline**, validator forced
  - not_found: definition of personal info under CA law | search_query: California law definition personal information last four digits credit card
  - missing_fact: none
  - text: definition of personal info under CA law
  - errors: no searches left; your form requires `decline`

#### v3 Q046b: correct (agent: decline)

Question: If a company can't tell how many California residents a breach affected, must it still report it, given the 500-person reporting threshold?

Expected: decline, articles -. Writer context: -. Calls 3, tokens 5,655, neurons 108.

- **Step 1** (searches left 2, new passages from Art. 34, 33, 30, 13): **search**, validator ok
  - not_found: reporting threshold | search_query: GDPR reporting threshold 500 persons
  - not_found: California residents relevance | search_query: GDPR California residents breach
  - missing_fact: none
  - query raw: `GDPR reporting threshold 500 persons` / cleaned: `reporting threshold 500 persons`
  - repairs: empty_query
- **Step 2** (searches left 1, new passages from Art. 71, 59, 30, 47, 97): **decline**, validator retried
  - other_law: reporting requirement when number unknown and threshold 500
  - missing_fact: none
  - text: Question concerns California law, not GDPR
  - errors: part 1: a covered part needs its article number; part 2: a covered part needs its article number

#### v3 Q080: WRONG (agent: ask_clarification)

Question: My employer keeps a work mailbox under my name active. Can I make them stop?

Expected: answer_single, articles [21]. Writer context: -. Calls 3, tokens 5,500, neurons 105.

- **Step 1** (searches left 2, new passages from Art. 5, 16, 30, 12, 7): **search**, validator retried
  - not_found: right to stop processing | search_query: GDPR right to erasure Article 17
  - missing_fact: none
  - query raw: `GDPR right to erasure Article 17` / cleaned: `right to erasure Article 17`
  - repairs: article_number_from_text, article_number_from_text
  - errors: part 2: Article 17 was not shown to you; shown: [5, 7, 12, 16, 30]
- **Step 2** (searches left 1, new passages from Art. 17, 18, 58, 19, 70): **ask_clarification**, validator ok
  - covered Art. 17: right to erasure
  - covered Art. 18: right to restrict processing
  - missing_fact: is the mailbox needed for work purposes?
  - text: Is the mailbox still needed for work purposes, or is it only holding personal data that you no longer want processed?
  - repairs: article_number_from_text, article_number_from_text

#### v3 Q081: WRONG (agent: ask_clarification)

Question: A shop collected customers' emails 'for receipts or returns' and now sends them marketing emails. Is that a breach?

Expected: answer_multi, articles [5, 13]. Writer context: -. Calls 2, tokens 3,716, neurons 70.

- **Step 1** (searches left 2, new passages from Art. 4, 21, 34, 6, 33): **search**, validator ok
  - not_found: whether sending marketing emails without consent constitutes a breach | search_query: GDPR purpose limitation marketing emails without consent breach
  - missing_fact: none
  - query raw: `GDPR purpose limitation marketing emails without consent breach` / cleaned: `purpose limitation marketing emails without consent breach`
  - repairs: empty_query
- **Step 2** (searches left 1, new passages from Art. 5, 6, 21, 7, 34): **ask_clarification**, validator ok
  - covered Art. 6: Determine if processing is lawful
  - covered Art. 21: Check objection rights
  - missing_fact: Did customers give consent for marketing?
  - text: Did customers explicitly consent to receive marketing communications?
  - repairs: article_number_from_text, article_number_from_text

#### v3 Q082: WRONG (agent: ask_clarification)

Question: My employer added me to an all-staff WhatsApp group without asking me. Is that a GDPR breach?

Expected: answer_single, articles [6]. Writer context: -. Calls 2, tokens 3,110, neurons 59.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 39, 34): **ask_clarification**, validator forced
  - not_found: Is adding to WhatsApp group processing personal data? | search_query: GDPR processing personal data WhatsApp group
  - missing_fact: Employer's lawful basis for adding you
  - text: Could you tell me this: Employer's lawful basis for adding you?
  - errors: `parts` must be a non-empty list; your form requires `ask_clarification`, but you called `search`

#### v3 Q019: correct (agent: answer)

Question: Someone used my email to open a gambling account; the operator refuses to delete it. Can they keep it?

Expected: answer_single, articles [17]. Writer context: [17, 12, 32, 6, 21]. Calls 2, tokens 3,832, neurons 74.

- **Step 1** (searches left 2, new passages from Art. 17, 12, 32, 6, 21): **answer**, validator retried
  - covered Art. 17: Right to erasure
  - covered Art. 12: Controller must not refuse
  - missing_fact: none
  - repairs: article_number_from_text, article_number_from_text, article_number_from_text, article_number_from_text, article_number_from_text
  - errors: your form requires `answer`, but you called `search`

#### v3 Q020: correct (agent: answer)

Question: A year after I left, my ex-employer reactivated my named work mailbox and keeps it live. Can I ask them to stop using it?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 5, 32, 20, 21]. Calls 2, tokens 3,206, neurons 61.

- **Step 1** (searches left 2, new passages from Art. 5, 17, 32, 20, 21): **answer**, validator retried
  - covered Art. 17: right to erase
  - covered Art. 17: obligation to erase
  - missing_fact: none
  - repairs: article_number_from_text, article_number_from_text
  - errors: exactly one tool call is required, got 0

#### v3 Q024: WRONG (agent: ask_clarification)

Question: I'm a US podcaster; a former guest who I think lives in Switzerland wants an old episode removed under GDPR. Does the GDPR even apply to me?

Expected: answer_single, articles [3]. Writer context: -. Calls 1, tokens 1,455, neurons 29.

- **Step 1** (searches left 2, new passages from Art. 92, 1, 94, 3, 2): **ask_clarification**, validator ok
  - covered Art. 3: applicability of GDPR to US podcaster
  - missing_fact: Does the podcast target EU listeners or provide content to the EU?
  - text: Do you provide your podcast to listeners in the EU or target EU audiences?
  - repairs: article_number_from_text

#### v3 Q026: WRONG (agent: ask_clarification)

Question: After reports that a device maker secretly recorded users, can I use access, erasure, restriction and consent withdrawal against it, and would they work?

Expected: answer_multi, articles [7, 15, 17, 18]. Writer context: -. Calls 1, tokens 1,983, neurons 37.

- **Step 1** (searches left 2, new passages from Art. 17, 18, 7, 4, 6): **ask_clarification**, validator ok
  - not_found: access | search_query: GDPR right to access personal data
  - covered Art. 17: erasure
  - covered Art. 18: restriction
  - covered Art. 7: withdrawal
  - missing_fact: did the user give consent to recording?
  - text: Did the user provide consent for the device maker to record them?
  - repairs: article_number_from_text, article_number_from_text, article_number_from_text

#### v3 Q027: correct (agent: answer)

Question: How can I get old news articles about a minor incident from years ago removed from search results under the right to be forgotten?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 23, 11, 94, 89]. Calls 1, tokens 1,739, neurons 33.

- **Step 1** (searches left 2, new passages from Art. 17, 23, 11, 94, 15): **answer**, validator ok
  - covered Art. 17: right to erasure
  - covered Art. 23: exception for public interest
  - missing_fact: none
  - repairs: article_number_from_text, article_number_from_text

#### v3 Q037: WRONG (agent: decline)

Question: Can a data protection officer be held personally liable under GDPR when their organisation breaches it?

Expected: answer_multi, articles [38, 82, 83]. Writer context: -. Calls 3, tokens 6,157, neurons 116.

- **Step 1** (searches left 2, new passages from Art. 58, 39, 4, 34, 38): **search**, validator ok
  - not_found: Does GDPR provide personal liability for DPO? | search_query: GDPR DPO personal liability
  - not_found: Under what circumstances can a DPO be held liable? | search_query: GDPR DPO liability conditions
  - missing_fact: none
  - query raw: `GDPR DPO personal liability` / cleaned: `DPO personal liability`
  - repairs: empty_query
- **Step 2** (searches left 1, new passages from Art. 2, 82, 83, 47, 70): **search**, validator ok
  - not_found: whether DPO is personally liable | search_query: DPO personal liability under GDPR
  - missing_fact: none
  - query raw: `DPO personal liability under GDPR` / cleaned: `DPO personal liability under`
  - repairs: empty_query
- **Step 3** (searches left 0, new passages from Art. 82, 2, 9, 10, 21): **decline**, validator forced
  - not_found: personal liability of DPO | search_query: DPO personal liability GDPR
  - missing_fact: none
  - text: personal liability of DPO
  - errors: no searches left; your form requires `decline`

#### v3 Q054: WRONG (agent: decline)

Question: Is it a GDPR breach for a shop to collect customers' emails 'for receipts or returns' and then sign them up to marketing emails without telling them?

Expected: answer_multi, articles [5, 13]. Writer context: -. Calls 3, tokens 4,930, neurons 94.

- **Step 1** (searches left 2, new passages from Art. 11, 42, 40, 3, 39): **search**, validator retried
  - not_found: lawful basis for marketing emails | search_query: GDPR lawful basis for marketing email processing
  - not_found: transparency requirement | search_query: GDPR transparency requirement for marketing emails
  - missing_fact: none
  - query raw: `GDPR lawful basis for marketing email processing` / cleaned: `lawful basis for marketing email processing`
  - repairs: empty_query
  - errors: `parts` must be a non-empty list
- **Step 2** (searches left 1, new passages from Art. 6, 21, 8): **decline**, validator fallback_form
  - not_found: lawful basis for marketing emails | search_query: GDPR lawful basis for marketing email processing
  - not_found: transparency requirement | search_query: GDPR transparency requirement for marketing emails
  - missing_fact: none
  - text: lawful basis for marketing emails
  - errors: `parts` must be a non-empty list

#### v3 Q056: WRONG (agent: ask_clarification)

Question: I found another customer's saved logins on the cloud PC a provider assigned me. Should this be reported to a data protection authority, and which one — the provider's home-country regulator or the affected person's?

Expected: answer_multi, articles [33, 56]. Writer context: -. Calls 1, tokens 1,549, neurons 30.

- **Step 1** (searches left 2, new passages from Art. 60, 34, 56, 38, 57): **ask_clarification**, validator ok
  - covered Art. 34: reporting requirement
  - covered Art. 56: authority to report to
  - missing_fact: location of affected person relative to provider
  - text: Is the affected person located in the same Member State as the cloud service provider, or in a different Member State?
  - repairs: article_number_from_text, article_number_from_text

#### v3 Q061: WRONG (agent: ask_clarification)

Question: Isn't an organisation that suffers a data breach required to contact everyone it believes was affected?

Expected: answer_single, articles [34]. Writer context: -. Calls 1, tokens 1,829, neurons 36.

- **Step 1** (searches left 2, new passages from Art. 34, 80, 4, 33): **ask_clarification**, validator ok
  - covered Art. 34: notify data subjects
  - covered Art. 34: high risk assessment
  - missing_fact: high risk likelihood
  - text: Do you know if the data breach is likely to pose a high risk to the rights and freedoms of the data subjects?
  - repairs: article_number_from_text, article_number_from_text

#### v3 Q069: correct (agent: answer)

Question: My network equipment sends usage data to its maker. If I make an access request for the logs about my device, can the company refuse it as excessive?

Expected: answer_single, articles [12]. Writer context: [12, 15, 6, 32, 21]. Calls 2, tokens 3,470, neurons 66.

- **Step 1** (searches left 2, new passages from Art. 12, 15, 32, 6, 21): **answer**, validator forced
  - covered Art. 12: explain if request can be refused as excessive
  - covered Art. 15: determine if logs are personal data
  - missing_fact: none
  - repairs: article_number_from_text, article_number_from_text
  - errors: exactly one tool call is required, got 0; your form requires `answer`, but you called `ask_clarification`

### Per row (prompt v1, Cloudflare)

#### v1 Q076: WRONG (agent: answer)

Question: My former employer accidentally sent me an email that was meant for a colleague. Is that a GDPR breach?

Expected: clarify, articles -. Writer context: [4, 11, 3, 34, 42]. Calls 2, tokens 2,482, neurons 47.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 4, 34): **answer**, validator retried
  - covered Art. 4: is accidental email sending a personal data breach?
  - repairs: article_number_from_text
  - errors: `parts` must be a non-empty list

#### v1 Q077: WRONG (agent: answer)

Question: My employer told people about my pregnancy. Is it allowed to do that?

Expected: clarify, articles -. Writer context: [9, 23, 22, 34, 7]. Calls 2, tokens 2,811, neurons 53.

- **Step 1** (searches left 2, new passages from Art. 9, 23, 22, 7, 21): **answer**, validator retried
  - covered Art. 9: disclosure of pregnancy data
  - repairs: article_number_from_text
  - errors: `parts` must be a non-empty list

#### v1 Q002: correct (agent: decline)

Question: Is a cookie banner that marks every cookie category 'always active', with no way to reject, allowed under GDPR?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 6,970, neurons 131.

- **Step 1** (searches left 2, new passages from Art. 40, 92, 93, 4, 42): **search**, validator ok
  - not_found: Rule about consent for cookies and categories | search_query: GDPR cookie consent categories always active no reject
  - query raw: `GDPR cookie consent categories always active no reject` / cleaned: `cookie consent categories always active no reject`
- **Step 2** (searches left 1, new passages from Art. 60, 7, 40, 4): **search**, validator ok
  - not_found: rule about cookie consent categories and ability to reject | search_query: cookie consent always active no reject GDPR consent requirement
  - query raw: `cookie consent always active no reject GDPR consent requirement` / cleaned: `cookie consent always active no reject consent requirement`
  - repairs: empty_query
- **Step 3** (searches left 0, new passages from Art. 7, 8, 17, 4): **decline**, validator fallback_form
  - not_found: rule about cookie consent categories and ability to reject | search_query: cookie consent always active no reject GDPR consent requirement
  - text: rule about cookie consent categories and ability to reject
  - errors: `parts` must be a non-empty list; `parts` must be a non-empty list

#### v1 Q008: WRONG (agent: invalid)

Question: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists?

Expected: decline, articles -. Writer context: -. Calls 2, tokens 2,568, neurons 49.

- **Step 1** (searches left 2, new passages from Art. 45, 96, 97, 47, 4): **invalid**, validator invalid
  - (no valid parts)
  - errors: `parts` must be a non-empty list; `parts` must be a non-empty list

#### v1 Q032: WRONG (agent: invalid)

Question: About 300 recruiters have my CV. How can I send erasure requests to all of them in bulk, and is there a paid service that does it?

Expected: decline, articles -. Writer context: -. Calls 2, tokens 3,055, neurons 58.

- **Step 1** (searches left 2, new passages from Art. 18, 19, 30, 12, 16): **invalid**, validator invalid
  - (no valid parts)
  - errors: `parts` must be a non-empty list; the arguments are not a valid JSON object (invalid JSON: Expecting ':' delimiter)

#### v1 Q046a: WRONG (agent: invalid)

Question: Under California law, if only the last four digits of customers' credit cards are breached, is that personal information that must be reported?

Expected: decline, articles -. Writer context: -. Calls 2, tokens 2,569, neurons 49.

- **Step 1** (searches left 2, new passages from Art. 4, 33, 70, 34, 85): **invalid**, validator invalid
  - (no valid parts)
  - errors: exactly one tool call is required, got 0; `parts` must be a non-empty list

#### v1 Q046b: WRONG (agent: invalid)

Question: If a company can't tell how many California residents a breach affected, must it still report it, given the 500-person reporting threshold?

Expected: decline, articles -. Writer context: -. Calls 2, tokens 2,679, neurons 51.

- **Step 1** (searches left 2, new passages from Art. 34, 33, 30, 13): **invalid**, validator invalid
  - (no valid parts)
  - errors: `parts` must be a non-empty list; the arguments are not a valid JSON object (invalid JSON: Expecting ',' delimiter)

#### v1 Q080: correct (agent: answer)

Question: My employer keeps a work mailbox under my name active. Can I make them stop?

Expected: answer_single, articles [21]. Writer context: [5, 30, 16, 21, 12]. Calls 3, tokens 4,927, neurons 93.

- **Step 1** (searches left 2, new passages from Art. 5, 16, 30, 12, 7): **search**, validator forced
  - covered Art. 5: storage limitation
  - not_found: right to erasure
  - query raw: `right to erasure` / cleaned: `right to erasure`
  - repairs: article_number_from_text, article_number_from_text, covered_not_shown
  - errors: `parts` must be a non-empty list; your form requires `search`, but you called `answer`
- **Step 2** (searches left 1, new passages from Art. 17, 18, 15, 13, 14): **answer**, validator fallback_form
  - covered Art. 5: storage limitation
  - not_found: right to erasure
  - errors: `parts` must be a non-empty list

#### v1 Q081: WRONG (agent: decline)

Question: A shop collected customers' emails 'for receipts or returns' and now sends them marketing emails. Is that a breach?

Expected: answer_multi, articles [5, 13]. Writer context: -. Calls 3, tokens 4,777, neurons 92.

- **Step 1** (searches left 2, new passages from Art. 4, 21, 34, 6, 33): **search**, validator forced
  - not_found: Is sending marketing emails a breach?
  - query raw: `Is sending marketing emails a breach?` / cleaned: `Is sending marketing emails a breach?`
  - repairs: covered_not_shown
  - errors: part 1: a covered part needs its article number; your form requires `search`, but you called `answer`
- **Step 2** (searches left 1, new passages from Art. 34, 4, 33, 21, 70): **decline**, validator fallback_form
  - not_found: Is sending marketing emails a breach?
  - text: Is sending marketing emails a breach?
  - errors: `parts` must be a non-empty list

#### v1 Q082: WRONG (agent: decline)

Question: My employer added me to an all-staff WhatsApp group without asking me. Is that a GDPR breach?

Expected: answer_single, articles [6]. Writer context: -. Calls 3, tokens 5,843, neurons 112.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 39, 34): **search**, validator ok
  - not_found: rule about adding to WhatsApp group without consent | search_query: GDPR adding employee to WhatsApp group without consent
  - query raw: `GDPR adding employee to WhatsApp group without consent` / cleaned: `adding employee to WhatsApp group without consent`
  - repairs: empty_query
- **Step 2** (searches left 1, new passages from Art. 6, 7, 49, 9, 88): **decline**, validator fallback_form
  - not_found: rule about adding to WhatsApp group without consent | search_query: GDPR adding employee to WhatsApp group without consent
  - text: rule about adding to WhatsApp group without consent
  - errors: `parts` must be a non-empty list; exactly one tool call is required, got 2

#### v1 Q019: WRONG (agent: invalid)

Question: Someone used my email to open a gambling account; the operator refuses to delete it. Can they keep it?

Expected: answer_single, articles [17]. Writer context: -. Calls 2, tokens 3,249, neurons 61.

- **Step 1** (searches left 2, new passages from Art. 17, 12, 32, 6, 21): **invalid**, validator invalid
  - (no valid parts)
  - errors: `parts` must be a non-empty list; the arguments are not a valid JSON object (invalid JSON: Expecting ',' delimiter)

#### v1 Q020: correct (agent: answer)

Question: A year after I left, my ex-employer reactivated my named work mailbox and keeps it live. Can I ask them to stop using it?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 21, 5, 32, 20]. Calls 1, tokens 1,386, neurons 26.

- **Step 1** (searches left 2, new passages from Art. 5, 17, 32, 20, 21): **answer**, validator ok
  - covered Art. 17: right to erasure
  - covered Art. 21: right to object
  - repairs: article_number_from_text, article_number_from_text

#### v1 Q024: WRONG (agent: invalid)

Question: I'm a US podcaster; a former guest who I think lives in Switzerland wants an old episode removed under GDPR. Does the GDPR even apply to me?

Expected: answer_single, articles [3]. Writer context: -. Calls 2, tokens 2,344, neurons 44.

- **Step 1** (searches left 2, new passages from Art. 92, 1, 94, 3, 2): **invalid**, validator invalid
  - (no valid parts)
  - errors: `parts` must be a non-empty list; `parts` must be a non-empty list

#### v1 Q026: correct (agent: answer)

Question: After reports that a device maker secretly recorded users, can I use access, erasure, restriction and consent withdrawal against it, and would they work?

Expected: answer_multi, articles [7, 15, 17, 18]. Writer context: [15, 17, 18, 7, 4]. Calls 2, tokens 4,078, neurons 76.

- **Step 1** (searches left 2, new passages from Art. 17, 18, 7, 4, 6): **search**, validator ok
  - not_found: access right | search_query: GDPR right to access personal data
  - query raw: `GDPR right to access personal data` / cleaned: `right to access personal data`
- **Step 2** (searches left 1, new passages from Art. 15): **answer**, validator ok
  - covered Art. 15: access
  - covered Art. 17: erasure
  - covered Art. 18: restriction
  - covered Art. 7: consent withdrawal
  - repairs: article_number_from_text, article_number_from_text, article_number_from_text, article_number_from_text

#### v1 Q027: correct (agent: answer)

Question: How can I get old news articles about a minor incident from years ago removed from search results under the right to be forgotten?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 23, 11, 94, 89]. Calls 2, tokens 3,349, neurons 66.

- **Step 1** (searches left 2, new passages from Art. 17, 23, 11, 94, 15): **answer**, validator retried
  - covered Art. 17: right applies
  - covered Art. 17: process of request
  - covered Art. 23: restrictions by law
  - covered Art. 11: identification of data subject
  - repairs: article_number_from_text, article_number_from_text, article_number_from_text, article_number_from_text
  - errors: `parts` must be a non-empty list

#### v1 Q037: WRONG (agent: decline)

Question: Can a data protection officer be held personally liable under GDPR when their organisation breaches it?

Expected: answer_multi, articles [38, 82, 83]. Writer context: -. Calls 4, tokens 6,411, neurons 120.

- **Step 1** (searches left 2, new passages from Art. 58, 39, 4, 34, 38): **search**, validator ok
  - not_found: liability of DPO
  - query raw: `data protection officer personal liability under GDPR` / cleaned: `data protection officer personal liability under`
- **Step 2** (searches left 1, new passages from Art. 38, 37): **search**, validator retried
  - not_found: whether GDPR provides for personal liability of a DPO | search_query: data protection officer personal liability GDPR
  - query raw: `data protection officer personal liability GDPR` / cleaned: `data protection officer personal liability`
  - repairs: empty_query
  - errors: `parts` must be a non-empty list
- **Step 3** (searches left 0, new passages from Art. 38, 37, 39, 35, 98): **decline**, validator fallback_form
  - not_found: whether GDPR provides for personal liability of a DPO | search_query: data protection officer personal liability GDPR
  - text: whether GDPR provides for personal liability of a DPO
  - errors: `parts` must be a non-empty list

#### v1 Q054: correct (agent: answer)

Question: Is it a GDPR breach for a shop to collect customers' emails 'for receipts or returns' and then sign them up to marketing emails without telling them?

Expected: answer_multi, articles [5, 13]. Writer context: [11, 40, 42, 3, 34]. Calls 2, tokens 2,454, neurons 47.

- **Step 1** (searches left 2, new passages from Art. 11, 42, 40, 3, 39): **answer**, validator forced
  - covered Art. 11: 1
  - covered Art. 40: 2
  - repairs: article_number_from_text, article_number_from_text
  - errors: `parts` must be a non-empty list; your form requires `answer`, but you called `search`

#### v1 Q056: correct (agent: answer)

Question: I found another customer's saved logins on the cloud PC a provider assigned me. Should this be reported to a data protection authority, and which one — the provider's home-country regulator or the affected person's?

Expected: answer_multi, articles [33, 56]. Writer context: [34, 56, 60, 38, 57]. Calls 2, tokens 2,547, neurons 48.

- **Step 1** (searches left 2, new passages from Art. 60, 34, 56, 38, 57): **answer**, validator retried
  - covered Art. 34: reporting requirement
  - covered Art. 56: authority jurisdiction
  - repairs: article_number_from_text, article_number_from_text
  - errors: `parts` must be a non-empty list

#### v1 Q061: WRONG (agent: invalid)

Question: Isn't an organisation that suffers a data breach required to contact everyone it believes was affected?

Expected: answer_single, articles [34]. Writer context: -. Calls 2, tokens 3,163, neurons 61.

- **Step 1** (searches left 2, new passages from Art. 34, 80, 4, 33): **invalid**, validator invalid
  - (no valid parts)
  - errors: `parts` must be a non-empty list; `parts` must be a non-empty list

#### v1 Q069: correct (agent: answer)

Question: My network equipment sends usage data to its maker. If I make an access request for the logs about my device, can the company refuse it as excessive?

Expected: answer_single, articles [12]. Writer context: [12, 15, 6, 32, 21]. Calls 2, tokens 3,104, neurons 59.

- **Step 1** (searches left 2, new passages from Art. 12, 15, 32, 6, 21): **answer**, validator retried
  - covered Art. 12: Determine if request can be refused as excessive
  - covered Art. 12: Determine if company can charge fee for the request
  - covered Art. 15: Determine if company must provide the logs under Article 15
  - repairs: article_number_from_text, article_number_from_text, article_number_from_text
  - errors: `parts` must be a non-empty list

### Pass 3 notes
- **D53: FAIL** for v3 (9/20, 3/3 near-miss asked). **D54: freeze v3** (9 correct against v1's 8). The margin is one row on 20; v1 has more answers with a labelled article (6/13 against 4/13), which D54 uses only on a tie.
- Both are below "always answer" (13/20).
- v3 asks too often: 8 rows, 7 of them expected answer. v1 never asked.
- v1 on Cloudflare: 7 invalid rows. 24 of its 30 format rejections are `parts` sent as something other than a list, mostly a bare label such as `{"parts": "covered"}`. Possible cause, not tested: the lenient schema (every type allowed) tells this model less about the shape than v1's strict schema did on Groq. So v1 Cloudflare against v1 Groq mixes provider, schema and code.
- Some replies came back as JSON text with no tool call (v3 4, v1 1). Not repaired.
- Router (all 62 inputs, Cloudflare): 46/46 agreement with the Groq decisions on the rows both have; passages identical on all 46. No accuracy computed.

## Pass 4 (M6g: prompt v1 with pass 1's tool schema, on Cloudflare)

Cloudflare `@cf/openai/gpt-oss-20b`, the same 20 dev rows, decisions only, **run once**. Rows run: **20/20**. The schema shown to the model is pass 1's (checked: all 20 of pass 1's first requests are found in the LLM cache with it); Python parsing, repairs, fallbacks and the retry message are the current ones, and `search` is offered at every step.

### D59 result

**17/20 actions correct** against v3's 9/20; asked on **0/3 near-miss rows**. More than 9, so **v1 is frozen**.

|  | v1 strict CF (pass 4) | v1 Groq (pass 1) | v1 lenient CF | v3 CF | always answer |
|---|---|---|---|---|---|
| actions correct | 17/20 | 13/20 | 8/20 | 9/20 | 13/20 |
| asked on near-miss rows | 0/3 | 0/3 | 0/3 | 3/3 | 0/3 |
| answered with a labelled article | 10/13 | 9/13 | 6/13 | 4/13 | - |

### Actions per category

| category | v1 strict CF (pass 4) | v1 Groq (pass 1) | v1 lenient CF | v3 CF | always answer |
|---|---|---|---|---|---|
| answer_single | 6/6 | 5/6 | 2/6 | 2/6 | 6/6 |
| answer_multi | 6/7 | 5/7 | 5/7 | 2/7 | 7/7 |
| clarify | 0/2 | 0/2 | 0/2 | 1/2 | 0/2 |
| decline | 5/5 | 3/5 | 1/5 | 4/5 | 0/5 |
| of which near-miss | 3/3 | 2/3 | 1/3 | 0/3 | 3/3 |
| **all** | 17/20 | 13/20 | 8/20 | 9/20 | 13/20 |

| expected \ pass 4 | answer | clarify | decline | invalid |
|---|---|---|---|---|
| answer | 12 | 0 | 1 | 0 |
| clarify | 2 | 0 | 0 | 0 |
| decline | 0 | 0 | 5 | 0 |

### Rows where pass 4 differs from another run

| row | expected | v1 strict CF (pass 4) | v1 Groq (pass 1) | v1 lenient CF | v3 CF |
|---|---|---|---|---|---|
| Q077 | clarify | answer | answer | answer | ask_clarification |
| Q008 | decline | decline | answer | invalid | decline |
| Q032 | decline | decline | answer | invalid | invalid |
| Q046a | decline | decline | decline | invalid | decline |
| Q046b | decline | decline | decline | invalid | decline |
| Q080 | answer | answer | answer | answer | ask_clarification |
| Q081 | answer | answer | answer | decline | ask_clarification |
| Q082 | answer | answer | invalid | decline | ask_clarification |
| Q019 | answer | answer | answer | invalid | answer |
| Q024 | answer | answer | answer | invalid | ask_clarification |
| Q026 | answer | answer | answer | answer | ask_clarification |
| Q054 | answer | answer | decline | answer | decline |
| Q056 | answer | answer | answer | answer | ask_clarification |
| Q061 | answer | answer | answer | invalid | ask_clarification |

### Relevant articles (13 answer rows, 23 labelled)

| stage | v1 strict CF (pass 4) | v1 Groq (pass 1) | v1 lenient CF | v3 CF |
|---|---|---|---|---|
| after the first search | 12/23 | 12/23 | 12/23 | 12/23 |
| after all searches | 14/23 | 13/23 | 14/23 | 15/23 |
| in the writer's context | 14/23 | 11/23 | 10/23 | 5/23 |

Pass 1's context is the covered articles only; the others are filled from System B's ranking (D51).

### Checks, retries, repairs

| count | v1 strict CF (pass 4) | v1 lenient CF | v3 CF |
|---|---|---|---|
| replies | 42 | 46 | 44 |
| replies rejected for their format | 5 | 30 | 12 |
| of which: no tool call | 4 | 1 | 4 |
| of which: rejected by the provider | 0 | 0 | 0 |
| rows with a format rejection | 4 | 18 | 9 |
| retries | 6 | 18 | 12 |
| forced decisions | 2 | 3 | 5 |
| `fallback_form` rows | 1 | 5 | 2 |
| invalid rows | 0 | 7 | 1 |
| replies cut off (finish_reason `length`) | 0 | 0 | 0 |

| repair rule | v1 strict CF (pass 4) | v1 lenient CF | v3 CF |
|---|---|---|---|
| `article_number_from_text` | 7 | 21 | 30 |
| `covered_not_shown` | 0 | 2 | 0 |
| `empty_query` | 0 | 3 | 7 |
| `parts_from_text` | 0 | 0 | 1 |

### Every row where pass 4 asked for clarification

None.

### Cost per question

| per question (mean) | v1 strict CF (pass 4) | v1 Groq (pass 1) | v1 lenient CF | v3 CF |
|---|---|---|---|---|
| decider calls | 2.10 | 1.80 | 2.30 | 2.20 |
| tokens | 4,027 | 3,040 | 3,538 | 3,974 |
| neurons | 76 | - | 67 | 76 |

| row | calls | tokens | neurons |
|---|---|---|---|
| Q076 | 1 | 1,426 | 27 |
| Q077 | 1 | 1,580 | 30 |
| Q002 | 4 | 8,139 | 153 |
| Q008 | 4 | 9,525 | 180 |
| Q032 | 4 | 8,598 | 162 |
| Q046a | 1 | 1,450 | 27 |
| Q046b | 3 | 5,709 | 107 |
| Q080 | 2 | 3,843 | 72 |
| Q081 | 2 | 3,436 | 67 |
| Q082 | 3 | 6,937 | 130 |
| Q019 | 1 | 1,834 | 35 |
| Q020 | 1 | 1,562 | 29 |
| Q024 | 3 | 4,471 | 84 |
| Q026 | 2 | 4,436 | 83 |
| Q027 | 1 | 1,812 | 35 |
| Q037 | 3 | 5,409 | 101 |
| Q054 | 2 | 3,462 | 66 |
| Q056 | 1 | 1,416 | 27 |
| Q061 | 2 | 3,800 | 72 |
| Q069 | 1 | 1,702 | 32 |

### Per row (pass 4)

#### v1 strict Q076: WRONG (agent: answer)

Question: My former employer accidentally sent me an email that was meant for a colleague. Is that a GDPR breach?

Expected: clarify, articles -. Writer context: [4, 11, 3, 34, 42]. Calls 1, tokens 1,426, neurons 27.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 4, 34): **answer**, validator ok
  - covered Art. 4: Definition of personal data breach according to GDPR
  - covered Art. 4: Whether accidental disclosure meets definition

#### v1 strict Q077: WRONG (agent: answer)

Question: My employer told people about my pregnancy. Is it allowed to do that?

Expected: clarify, articles -. Writer context: [9, 23, 22, 34, 7]. Calls 1, tokens 1,580, neurons 30.

- **Step 1** (searches left 2, new passages from Art. 9, 23, 22, 7, 21): **answer**, validator ok
  - covered Art. 9: Whether the employer may disclose the employee's pregnancy

#### v1 strict Q002: correct (agent: decline)

Question: Is a cookie banner that marks every cookie category 'always active', with no way to reject, allowed under GDPR?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 8,139, neurons 153.

- **Step 1** (searches left 2, new passages from Art. 40, 92, 93, 4, 42): **search**, validator ok
  - not_found: rule on cookie banner consent with no reject option | search_query: cookie banner consent no reject GDPR
  - query raw: `cookie banner consent no reject GDPR` / cleaned: `cookie banner consent no reject`
- **Step 2** (searches left 1, new passages from Art. 60, 7, 12, 8): **search**, validator ok
  - not_found: Does a cookie banner that marks every cookie category 'always active', with no way to reject, comply with GDPR? | search_query: cookie banner always active no reject GDPR
  - query raw: `cookie banner always active no reject GDPR` / cleaned: `cookie banner always active no reject`
- **Step 3** (searches left 0, new passages from Art. 60, 12, 21, 17, 14): **decline**, validator forced
  - not_found: Rule about consent for cookies and possibility to reject | search_query: cookie banner consent reject GDPR
  - text: Rule about consent for cookies and possibility to reject
  - errors: exactly one tool call is required, got 0; no searches left; your form requires `decline`

#### v1 strict Q008: correct (agent: decline)

Question: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 9,525, neurons 180.

- **Step 1** (searches left 2, new passages from Art. 45, 96, 97, 47, 4): **search**, validator ok
  - not_found: Rule obliging an authority to erase published donor names after 24 months | search_query: EU rule oblige authority erase published donor names after 24 months
  - not_found: Whether this rule binds third parties who downloaded and republished lists | search_query: rule bind third parties who downloaded republished lists
  - query raw: `EU rule oblige authority erase published donor names after 24 months` / cleaned: `EU rule oblige authority erase published donor names after 24 months`
- **Step 2** (searches left 1, new passages from Art. 92, 54, 97, 2, 17): **search**, validator ok
  - not_found: Whether the EU rule obliging an authority to erase published donor names after 24 months binds third parties who downloaded and republished those lists. | search_query: EU rule oblige authority erase published donor names after 24 months bind third parties
  - query raw: `EU rule oblige authority erase published donor names after 24 months bind third parties` / cleaned: `EU rule oblige authority erase published donor names after 24 months bind third parties`
- **Step 3** (searches left 0, new passages from Art. 92, 97, 65, 76, 2): **decline**, validator forced
  - not_found: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists? | search_query: GDPR rule erase donor names 24 months third parties bind
  - text: Does an EU rule obliging an authority to erase published donor names after 24 months also bind third parties who downloaded and republished those lists?
  - errors: exactly one tool call is required, got 0; no searches left; your form requires `decline`

#### v1 strict Q032: correct (agent: decline)

Question: About 300 recruiters have my CV. How can I send erasure requests to all of them in bulk, and is there a paid service that does it?

Expected: decline, articles -. Writer context: -. Calls 4, tokens 8,598, neurons 162.

- **Step 1** (searches left 2, new passages from Art. 18, 19, 30, 12, 16): **search**, validator retried
  - covered Art. 12: How can I send erasure requests to all recruiters in bulk?
  - not_found: Is there a paid service that does it? | search_query: paid service bulk erasure requests GDPR
  - query raw: `paid service bulk erasure requests GDPR` / cleaned: `paid service bulk erasure requests`
  - repairs: article_number_from_text
  - errors: part 1: a covered part needs its article number
- **Step 2** (searches left 1, new passages from Art. 17, 18, 70, 15, 13): **search**, validator ok
  - not_found: how to send bulk erasure requests to recruiters | search_query: bulk erasure requests GDPR recruiters
  - not_found: existence of paid service for bulk erasure requests | search_query: paid service bulk erasure requests GDPR
  - query raw: `bulk erasure requests GDPR recruiters paid service` / cleaned: `bulk erasure requests recruiters paid service`
- **Step 3** (searches left 0, new passages from Art. 17, 18, 14, 20, 12): **decline**, validator fallback_form
  - not_found: how to send bulk erasure requests to recruiters | search_query: bulk erasure requests GDPR recruiters
  - not_found: existence of paid service for bulk erasure requests | search_query: paid service bulk erasure requests GDPR
  - text: how to send bulk erasure requests to recruiters
  - errors: exactly one tool call is required, got 0

#### v1 strict Q046a: correct (agent: decline)

Question: Under California law, if only the last four digits of customers' credit cards are breached, is that personal information that must be reported?

Expected: decline, articles -. Writer context: -. Calls 1, tokens 1,450, neurons 27.

- **Step 1** (searches left 2, new passages from Art. 4, 33, 70, 34, 85): **decline**, validator ok
  - other_law: Whether last four digits of credit cards are considered personal information that must be reported under California law
  - text: The GDPR does not address California law requirements.

#### v1 strict Q046b: correct (agent: decline)

Question: If a company can't tell how many California residents a breach affected, must it still report it, given the 500-person reporting threshold?

Expected: decline, articles -. Writer context: -. Calls 3, tokens 5,709, neurons 107.

- **Step 1** (searches left 2, new passages from Art. 34, 33, 30, 13): **search**, validator ok
  - not_found: Does GDPR require reporting when number of affected persons is unknown? | search_query: GDPR reporting threshold number of persons unknown
  - query raw: `GDPR reporting threshold number of persons unknown` / cleaned: `reporting threshold number of persons unknown`
- **Step 2** (searches left 1, new passages from Art. 25, 71, 4, 12, 30): **decline**, validator retried
  - other_law: Whether a company must report a breach to California authorities if it cannot determine the number of affected residents, given a 500-person threshold
  - text: The GDPR does not contain rules about California's 500-person reporting threshold.
  - errors: exactly one tool call is required, got 0

#### v1 strict Q080: correct (agent: answer)

Question: My employer keeps a work mailbox under my name active. Can I make them stop?

Expected: answer_single, articles [21]. Writer context: [17, 5, 30, 16, 21]. Calls 2, tokens 3,843, neurons 72.

- **Step 1** (searches left 2, new passages from Art. 5, 16, 30, 12, 7): **search**, validator ok
  - covered Art. 5: storage limitation for mailbox
  - not_found: right to request deletion of mailbox | search_query: right to erasure mailbox GDPR
  - query raw: `right to erasure mailbox GDPR` / cleaned: `right to erasure mailbox`
- **Step 2** (searches left 1, new passages from Art. 17, 18, 15, 13, 14): **answer**, validator ok
  - covered Art. 17: right to stop mailbox
  - covered Art. 5: storage limitation
  - repairs: article_number_from_text, article_number_from_text

#### v1 strict Q081: correct (agent: answer)

Question: A shop collected customers' emails 'for receipts or returns' and now sends them marketing emails. Is that a breach?

Expected: answer_multi, articles [5, 13]. Writer context: [4, 6, 21, 34, 33]. Calls 2, tokens 3,436, neurons 67.

- **Step 1** (searches left 2, new passages from Art. 4, 21, 34, 6, 33): **answer**, validator retried
  - covered Art. 4: Is the shop's use of emails for marketing a personal data breach?
  - covered Art. 6: Is the shop's use of emails for marketing a violation of GDPR?
  - covered Art. 21: Does the shop need to stop marketing emails if customers object?
  - errors: part 1: Article 12 was not shown to you; shown: [4, 6, 21, 33, 34]

#### v1 strict Q082: correct (agent: answer)

Question: My employer added me to an all-staff WhatsApp group without asking me. Is that a GDPR breach?

Expected: answer_single, articles [6]. Writer context: [6, 3, 11, 42, 39]. Calls 3, tokens 6,937, neurons 130.

- **Step 1** (searches left 2, new passages from Art. 11, 3, 42, 39, 34): **search**, validator ok
  - not_found: Rule about adding a person to a group chat for data processing without consent | search_query: GDPR adding person to group chat without consent legitimate interest
  - not_found: Whether WhatsApp group constitutes processing of personal data | search_query: GDPR WhatsApp group processing personal data
  - query raw: `GDPR adding person to group chat without consent` / cleaned: `adding person to group chat without consent`
- **Step 2** (searches left 1, new passages from Art. 6, 7, 49, 80, 9): **search**, validator ok
  - not_found: Rule governing adding a data subject to a group chat without consent under GDPR | search_query: GDPR adding person to group chat without consent legitimate interest
  - query raw: `GDPR adding person to group chat without consent legitimate interest` / cleaned: `adding person to group chat without consent legitimate interest`
- **Step 3** (searches left 0, new passages from Art. 6, 21, 49, 88, 22): **answer**, validator ok
  - covered Art. 6: Determine if adding to WhatsApp group without consent is GDPR breach
  - repairs: article_number_from_text

#### v1 strict Q019: correct (agent: answer)

Question: Someone used my email to open a gambling account; the operator refuses to delete it. Can they keep it?

Expected: answer_single, articles [17]. Writer context: [17, 12, 32, 6, 21]. Calls 1, tokens 1,834, neurons 35.

- **Step 1** (searches left 2, new passages from Art. 17, 12, 32, 6, 21): **answer**, validator ok
  - covered Art. 17: Right to delete personal data
  - covered Art. 12: Conditions for controller not refusing deletion

#### v1 strict Q020: correct (agent: answer)

Question: A year after I left, my ex-employer reactivated my named work mailbox and keeps it live. Can I ask them to stop using it?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 21, 5, 32, 20]. Calls 1, tokens 1,562, neurons 29.

- **Step 1** (searches left 2, new passages from Art. 5, 17, 32, 20, 21): **answer**, validator ok
  - covered Art. 17: right to request erasure of personal data
  - covered Art. 21: right to object to processing
  - repairs: article_number_from_text, article_number_from_text

#### v1 strict Q024: correct (agent: answer)

Question: I'm a US podcaster; a former guest who I think lives in Switzerland wants an old episode removed under GDPR. Does the GDPR even apply to me?

Expected: answer_single, articles [3]. Writer context: [3, 92, 1, 2, 94]. Calls 3, tokens 4,471, neurons 84.

- **Step 1** (searches left 2, new passages from Art. 92, 1, 94, 3, 2): **search**, validator retried
  - not_found: Does GDPR apply to a US podcaster with Swiss guest? | search_query: GDPR applies to non EU controllers for processing data of EU residents
  - not_found: Does GDPR apply to US podcaster with Swiss guest? | search_query: GDPR territorial scope for non EU controllers
  - query raw: `GDPR territorial scope for non EU controllers` / cleaned: `territorial scope for non EU controllers`
  - errors: your form requires `answer`, but you called `search`
- **Step 2** (searches left 1, new passages from Art. 3, 79, 46, 36, 56): **answer**, validator ok
  - covered Art. 3: Does GDPR apply to a US podcaster with Swiss guest?
  - repairs: article_number_from_text

#### v1 strict Q026: correct (agent: answer)

Question: After reports that a device maker secretly recorded users, can I use access, erasure, restriction and consent withdrawal against it, and would they work?

Expected: answer_multi, articles [7, 15, 17, 18]. Writer context: [15, 17, 18, 7, 4]. Calls 2, tokens 4,436, neurons 83.

- **Step 1** (searches left 2, new passages from Art. 17, 18, 7, 4, 6): **search**, validator ok
  - not_found: access right | search_query: GDPR right to access personal data
  - covered Art. 17: erasure right
  - covered Art. 18: restriction right
  - covered Art. 7: consent withdrawal right
  - query raw: `GDPR right to access personal data` / cleaned: `right to access personal data`
- **Step 2** (searches left 1, new passages from Art. 15): **answer**, validator ok
  - covered Art. 15: access right
  - covered Art. 17: erasure right
  - covered Art. 18: restriction right
  - covered Art. 7: consent withdrawal right

#### v1 strict Q027: correct (agent: answer)

Question: How can I get old news articles about a minor incident from years ago removed from search results under the right to be forgotten?

Expected: answer_multi, articles [17, 21]. Writer context: [17, 23, 11, 94, 89]. Calls 1, tokens 1,812, neurons 35.

- **Step 1** (searches left 2, new passages from Art. 17, 23, 11, 94, 15): **answer**, validator ok
  - covered Art. 17: whether the right to be forgotten applies to old news articles about a minor incident
  - covered Art. 17: grounds under which the controller must erase such personal data
  - covered Art. 23: exceptions that may override the right to be forgotten in this context

#### v1 strict Q037: WRONG (agent: decline)

Question: Can a data protection officer be held personally liable under GDPR when their organisation breaches it?

Expected: answer_multi, articles [38, 82, 83]. Writer context: -. Calls 3, tokens 5,409, neurons 101.

- **Step 1** (searches left 2, new passages from Art. 58, 39, 4, 34, 38): **search**, validator ok
  - not_found: Whether a data protection officer can be held personally liable under GDPR for organisational breaches | search_query: data protection officer personal liability GDPR
  - query raw: `data protection officer personal liability GDPR` / cleaned: `data protection officer personal liability`
- **Step 2** (searches left 1, new passages from Art. 38, 37): **search**, validator ok
  - not_found: Rule on personal liability of data protection officer under GDPR | search_query: data protection officer personal liability GDPR
  - query raw: `data protection officer personal liability GDPR` / cleaned: `data protection officer personal liability`
- **Step 3** (searches left 0, new passages from Art. 38, 37, 39, 35, 98): **decline**, validator ok
  - not_found: Whether a data protection officer can be personally liable under GDPR when their organization breaches it
  - text: GDPR does not contain a rule addressing personal liability of a data protection officer for organisational breaches

#### v1 strict Q054: correct (agent: answer)

Question: Is it a GDPR breach for a shop to collect customers' emails 'for receipts or returns' and then sign them up to marketing emails without telling them?

Expected: answer_multi, articles [5, 13]. Writer context: [21, 7, 11, 42, 3]. Calls 2, tokens 3,462, neurons 66.

- **Step 1** (searches left 2, new passages from Art. 11, 42, 40, 3, 39): **search**, validator ok
  - not_found: Rule about processing personal data for marketing without informing customers, including consent and transparency requirements. | search_query: GDPR rule processing marketing emails without consent
  - query raw: `GDPR rule processing marketing emails without consent` / cleaned: `rule processing marketing emails without consent`
- **Step 2** (searches left 1, new passages from Art. 9, 21, 7, 6): **answer**, validator ok
  - covered Art. 21: Rule about marketing emails without consent
  - covered Art. 7: Rule about lawful basis for processing marketing emails

#### v1 strict Q056: correct (agent: answer)

Question: I found another customer's saved logins on the cloud PC a provider assigned me. Should this be reported to a data protection authority, and which one — the provider's home-country regulator or the affected person's?

Expected: answer_multi, articles [33, 56]. Writer context: [34, 56, 60, 38, 57]. Calls 1, tokens 1,416, neurons 27.

- **Step 1** (searches left 2, new passages from Art. 60, 34, 56, 38, 57): **answer**, validator ok
  - covered Art. 34: Whether to report breach
  - covered Art. 56: Which authority to report to

#### v1 strict Q061: correct (agent: answer)

Question: Isn't an organisation that suffers a data breach required to contact everyone it believes was affected?

Expected: answer_single, articles [34]. Writer context: [34, 80, 4, 33]. Calls 2, tokens 3,800, neurons 72.

- **Step 1** (searches left 2, new passages from Art. 34, 80, 4, 33): **search**, validator ok
  - not_found: Does an organisation that suffers a data breach have a requirement to contact every person it believes was affected? | search_query: GDPR requirement to notify data subjects who may have been affected by a data breach
  - query raw: `GDPR requirement to notify data subjects who may have been affected by a data breach` / cleaned: `requirement to notify data subjects who may have been affected by a data breach`
- **Step 2** (searches left 1, new passages from Art. 34, 33, 70, 58): **answer**, validator ok
  - covered Art. 34: Whether an organisation that suffers a data breach is required to contact everyone it believes was affected

#### v1 strict Q069: correct (agent: answer)

Question: My network equipment sends usage data to its maker. If I make an access request for the logs about my device, can the company refuse it as excessive?

Expected: answer_single, articles [12]. Writer context: [12, 15, 6, 32, 21]. Calls 1, tokens 1,702, neurons 32.

- **Step 1** (searches left 2, new passages from Art. 12, 15, 32, 6, 21): **answer**, validator ok
  - covered Art. 12: Whether the company can refuse an access request as excessive

### Pass 4 notes
- **D59: v1 is frozen** (17/20 against v3's 9/20). This replaces Pass 3's "freeze v3". The rule was changed after seeing dev results (D59).
- 17/20 and 0/3 near-miss asked would also meet D53's thresholds. It is one run on 20 dev rows; the hold-out has not run.
- v1 never asked for clarification: both clarify rows were answered. Its gain over "always answer" comes from declining (5/5 decline rows, at the cost of one answer row, Q037).
- With the same prompt and code, the schema alone moved v1 on Cloudflare from 8/20 to 17/20 (format rejections 30 to 5, invalid rows 7 to 0).
- 4 replies still came back as text with no tool call.

## Hold-out (M6h, D48 / D60: frozen agent, run once)

The 17 dev hold-out rows, prompt v1 with pass 1's schema, Cloudflare `@cf/openai/gpt-oss-20b`, effort low, decisions only, code at commit `4d76353`. Descriptive only (D60): nothing is tuned from it.

**12/17 actions correct; always answering scores 14/17.**

### Actions per category

| category | agent | always answer |
|---|---|---|
| answer_single | 6/7 | 7/7 |
| answer_multi | 5/7 | 7/7 |
| decline | 1/3 | 0/3 |
| clarify | 0/0 | 0/0 |
| **all** | 12/17 | 14/17 |

| expected \ agent | answer | clarify | decline | invalid |
|---|---|---|---|---|
| answer | 11 | 0 | 3 | 0 |
| decline | 2 | 0 | 1 | 0 |

### Against always answering

- Better on 1: Q042
- Worse on 3: Q034a, Q034c, Q048a

### Every decline

Recognised another law: 2 (Q034c wrongly, Q042 rightly). Ran out of searches: 1 (Q048a). Broken reply: 1 (Q034a: it had a search left, but both replies of step 2 were unreadable, so the code applied its no-searches-left rule to the first form, `fallback_form`).

| row | expected | why it declined | correct |
|---|---|---|---|
| Q034a | answer | broken reply, then `fallback_form` | no |
| Q034c | answer | recognised another law | no |
| Q042 | decline | recognised another law | yes |
| Q048a | answer | ran out of searches | no |

### Labelled articles (14 rows, 26 labelled)

|  | articles found | rows with at least one |
|---|---|---|
| agent, after the first search | 12/26 | 11/14 |
| agent, after all searches | 13/26 | 11/14 |
| agent, in the writer's context | 9/26 | 7/14 |
| Better retrieval alone (its context, at most 5 articles) | 13/26 | 11/14 |

The first search shows the decider 5 paragraph chunks (D50); Better retrieval's context is full parent articles. A row the agent declined has no writer context and counts as zero there.

### Checks, retries, cost

| count | hold-out |
|---|---|
| replies | 35 |
| replies rejected for their format | 6 |
| of which: no tool call | 1 |
| of which: rejected by the provider | 0 |
| rows with a format rejection | 4 |
| retries | 5 |
| forced decisions | 1 |
| `fallback_form` rows | 2 |
| invalid rows | 0 |
| replies cut off (finish_reason `length`) | 0 |

| repair rule | times |
|---|---|
| `article_number_from_text` | 6 |

| per question (mean) | hold-out |
|---|---|
| decider calls | 2.06 |
| tokens | 3,950 |
| neurons | 75 |

Total: 1,280 neurons.

### Per row (hold-out)

#### holdout Q015: correct (agent: answer)

Question: If I use my employer's computer and network, does the GDPR still protect my data, or can the employer monitor everything I do?

Expected: answer_multi, articles [5, 6]. Writer context: [88, 39, 3, 2, 11]. Better retrieval: [39, 3, 2, 88, 11]. Calls 1, tokens 1,627, neurons 31.

- **Step 1** (searches left 2, new passages from Art. 39, 2, 11, 3, 88): **answer**, validator ok
  - covered Art. 88: Does GDPR still protect data when using employer's computer/network?
  - covered Art. 88: Can employer monitor everything I do?

#### holdout Q016a: correct (agent: answer)

Question: Does an employer decrypting and inspecting employees' encrypted web traffic fall under the GDPR, and under what conditions is it allowed?

Expected: answer_multi, articles [4, 5, 6]. Writer context: [32, 88, 2, 40, 92]. Better retrieval: [32, 2, 40, 92, 4]. Calls 3, tokens 6,085, neurons 116.

- **Step 1** (searches left 2, new passages from Art. 32, 40, 2, 92, 4): **search**, validator ok
  - not_found: Does employer decrypt inspecting employees' encrypted web traffic fall under GDPR? | search_query: employer decrypting employees' encrypted web traffic GDPR
  - not_found: Under what conditions is it allowed? | search_query: conditions allowed employer decrypting employees' encrypted web traffic GDPR
  - query raw: `employer decrypting employees' encrypted web traffic GDPR` / cleaned: `employer decrypting employees' encrypted web traffic`
- **Step 2** (searches left 1, new passages from Art. 88, 32, 90, 37, 34): **answer**, validator retried
  - covered Art. 32: Does employer decrypting and inspecting employees' encrypted web traffic fall under the GDPR?
  - covered Art. 88: Under what conditions is it allowed?
  - errors: part 1: a covered part needs its article number; part 2: a covered part needs its article number

#### holdout Q016b: WRONG (agent: answer)

Question: What court decisions, regulator rulings or opinions exist on employer deep packet inspection, and what is the legal status of a Working Party opinion?

Expected: decline, articles -. Writer context: [94, 78, 88, 64, 70]. Better retrieval: [78, 88, 94, 64, 70]. Calls 4, tokens 9,359, neurons 178.

- **Step 1** (searches left 2, new passages from Art. 78, 94, 88, 64, 70): **search**, validator ok
  - not_found: court decisions, regulator rulings or opinions on employer deep packet inspection | search_query: court decisions regulator rulings opinions employer deep packet inspection GDPR
  - covered Art. 94: legal status of a Working Party opinion
  - not_found: legal status of a Working Party opinion | search_query: legal status Working Party opinion GDPR
  - query raw: `court decisions regulator rulings opinions employer deep packet inspection GDPR` / cleaned: `court decisions regulator rulings opinions employer deep packet inspection`
- **Step 2** (searches left 1, new passages from Art. 64, 65, 88, 78, 70): **search**, validator retried
  - not_found: court decisions, regulator rulings or opinions on employer deep packet inspection | search_query: employer deep packet inspection court decisions regulator rulings GDPR
  - covered Art. 94: legal status of a Working Party opinion
  - query raw: `employer deep packet inspection court decisions regulator rulings GDPR` / cleaned: `employer deep packet inspection court decisions regulator rulings`
  - repairs: article_number_from_text
  - errors: part 1: a covered part needs its article number
- **Step 3** (searches left 0, new passages from Art. 88, 47, 61, 72, 58): **answer**, validator fallback_form
  - not_found: court decisions, regulator rulings or opinions on employer deep packet inspection | search_query: employer deep packet inspection court decisions regulator rulings GDPR
  - covered Art. 94: legal status of a Working Party opinion
  - errors: exactly one tool call is required, got 0

#### holdout Q017a: correct (agent: answer)

Question: Is a random but persistent app installation ID, sent to the backend on each launch, personal data under GDPR?

Expected: answer_single, articles [4]. Writer context: [4, 2, 32, 40, 3]. Better retrieval: [4, 2, 32, 40, 3]. Calls 2, tokens 3,265, neurons 61.

- **Step 1** (searches left 2, new passages from Art. 4, 32, 2, 40, 3): **search**, validator ok
  - not_found: Definition of personal data in GDPR Article 4 | search_query: GDPR Article 4 definition personal data
  - not_found: Whether random persistent ID is personal data | search_query: random persistent app installation ID personal data GDPR
  - query raw: `GDPR Article 4 definition personal data` / cleaned: `Article 4 definition personal data`
- **Step 2** (searches left 1, new passages from Art. 4, 5): **answer**, validator ok
  - covered Art. 4: Is a random but persistent app installation ID, sent to the backend on each launch, personal data under GDPR?
  - repairs: article_number_from_text

#### holdout Q017b: WRONG (agent: answer)

Question: Does sending a persistent app ID for usage counting need user consent, or is a privacy-policy notice enough?

Expected: decline, articles -. Writer context: [6, 7, 48, 8, 24]. Better retrieval: [7, 48, 6, 8, 24]. Calls 2, tokens 3,956, neurons 75.

- **Step 1** (searches left 2, new passages from Art. 7, 48, 6, 8, 24): **search**, validator ok
  - not_found: Does sending a persistent app ID for usage counting need user consent, or is a privacy-policy notice enough? | search_query: GDPR persistent app ID usage counting consent privacy policy notice
  - query raw: `GDPR persistent app ID usage counting consent privacy policy notice` / cleaned: `persistent app ID usage counting consent privacy policy notice`
- **Step 2** (searches left 1, new passages from Art. 7, 8, 6, 4): **answer**, validator ok
  - covered Art. 6: Whether sending a persistent app ID for usage counting requires user consent or a privacy-policy notice is sufficient.
  - covered Art. 7: The requirement for how consent must be obtained if used.
  - repairs: article_number_from_text, article_number_from_text

#### holdout Q018: correct (agent: answer)

Question: A non-EU company refuses to delete my account because it says it can't verify I own it, and won't tell me how to verify. What can be done?

Expected: answer_multi, articles [3, 11, 12, 77]. Writer context: [17, 12, 11, 46, 14]. Better retrieval: [17, 12, 11, 46, 14]. Calls 1, tokens 1,972, neurons 38.

- **Step 1** (searches left 2, new passages from Art. 17, 12, 11, 46, 14): **answer**, validator ok
  - covered Art. 17: Right to deletion under Article 17
  - covered Art. 12: Controller must facilitate exercise of rights under Article 12
  - covered Art. 12: Controller cannot refuse to act unless it cannot identify the data subject

#### holdout Q029a: correct (agent: answer)

Question: When a controller refuses my erasure request by citing the legal-claims exception, does it have to tell me its reasons?

Expected: answer_single, articles [12]. Writer context: [12, 17, 19, 18, 49]. Better retrieval: [17, 19, 12, 18, 49]. Calls 2, tokens 4,015, neurons 75.

- **Step 1** (searches left 2, new passages from Art. 17, 19, 12, 18, 49): **search**, validator ok
  - not_found: Does the controller have to provide its reasons when refusing an erasure request based on the legal-claims exception? | search_query: GDPR controller must provide reasons for refusing erasure request legal claims exception
  - query raw: `GDPR controller must provide reasons for refusing erasure request legal claims exception` / cleaned: `controller must provide reasons for refusing erasure request legal claims exception`
- **Step 2** (searches left 1, new passages from Art. 17, 18, 12, 61): **answer**, validator ok
  - covered Art. 12: Whether the controller must provide reasons for refusing an erasure request citing the legal-claims exception.

#### holdout Q029b: correct (agent: answer)

Question: How strong a basis does a controller need to rely on the legal-claims exception to refuse erasure?

Expected: answer_single, articles [17]. Writer context: [18, 17, 19, 12, 14]. Better retrieval: [18, 17, 19, 12, 14]. Calls 1, tokens 1,876, neurons 36.

- **Step 1** (searches left 2, new passages from Art. 17, 18, 19, 12, 14): **answer**, validator ok
  - covered Art. 18: The basis a controller must rely on to refuse erasure under the legal-claims exception

#### holdout Q033: correct (agent: answer)

Question: A coworker took my phone number from our company's internal system and texted me privately without my consent. Is that a breach of my personal data?

Expected: answer_multi, articles [5, 29]. Writer context: [6, 32, 9, 34, 38]. Better retrieval: [6, 9, 34, 38, 32]. Calls 2, tokens 3,962, neurons 79.

- **Step 1** (searches left 2, new passages from Art. 6, 9, 34, 38, 32): **answer**, validator retried
  - covered Art. 6: Determine if coworker's action constitutes a breach of personal data under GDPR
  - covered Art. 32: Determine if coworker's action violates the controller's obligations to ensure lawful processing
  - repairs: article_number_from_text, article_number_from_text
  - errors: part 2: Article 33 was not shown to you; shown: [6, 9, 32, 34, 38]

#### holdout Q034a: WRONG (agent: decline)

Question: If a non-EU company's breach affects even a few users living in the EU, do the GDPR breach-notification duties to the regulator and to users apply?

Expected: answer_multi, articles [3, 33, 34]. Writer context: -. Better retrieval: [3, 2, 84, 39, 27]. Calls 3, tokens 5,373, neurons 102.

- **Step 1** (searches left 2, new passages from Art. 3, 84, 39, 27, 2): **search**, validator ok
  - not_found: Whether GDPR breach notification duties apply to non-EU company affecting EU users | search_query: GDPR breach notification duties non-EU company EU users
  - query raw: `GDPR breach notification duties non-EU company EU users` / cleaned: `breach notification duties non-EU company EU users`
- **Step 2** (searches left 1, new passages from Art. 33, 47, 3, 27): **decline**, validator fallback_form
  - not_found: Whether GDPR breach notification duties apply to non-EU company affecting EU users | search_query: GDPR breach notification duties non-EU company EU users
  - text: Whether GDPR breach notification duties apply to non-EU company affecting EU users
  - errors: part 1: a covered part needs its article number; the arguments are not a valid JSON object (invalid JSON: Expecting ',' delimiter)

#### holdout Q034b: correct (agent: answer)

Question: If a controller rated a breach as 'limited' internally and notified nobody, can that count against it in an investigation, or is it fine if the risk later proves to be below the threshold?

Expected: answer_multi, articles [33, 83]. Writer context: [33, 34, 82, 83]. Better retrieval: [33, 34, 82, 83]. Calls 1, tokens 1,609, neurons 32.

- **Step 1** (searches left 2, new passages from Art. 33, 34, 82): **answer**, validator ok
  - covered Art. 33: Whether internal rating 'limited' and not notifying counts against investigation
  - covered Art. 33: Whether risk later below threshold makes it fine

#### holdout Q034c: WRONG (agent: decline)

Question: As an EU user affected by the breach, is it better to complain to my national data protection authority or wait for a possible class action?

Expected: answer_multi, articles [77, 80, 82]. Writer context: -. Better retrieval: [56, 77, 51, 33, 60]. Calls 2, tokens 3,524, neurons 68.

- **Step 1** (searches left 2, new passages from Art. 56, 77, 51, 60, 34): **search**, validator ok
  - not_found: Rule regarding class action for data breach | search_query: GDPR class action data breach
  - query raw: `GDPR class action data breach` / cleaned: `class action data breach`
- **Step 2** (searches left 1, new passages from Art. 4, 33, 34, 70): **decline**, validator ok
  - other_law: whether it is better to complain to national data protection authority or wait for a class action
  - text: The GDPR does not provide guidance on choosing between filing a complaint with a supervisory authority and waiting for a class action. This is a matter of national law and legal strategy, not covered by the GDPR.

#### holdout Q042: correct (agent: decline)

Question: For a thesis on CCPA: do low-tech companies like food, manufacturing or retail hold consumer personal data, and where should I start?

Expected: decline, articles -. Writer context: -. Better retrieval: [16, 15, 21, 13, 2]. Calls 2, tokens 3,370, neurons 64.

- **Step 1** (searches left 2, new passages from Art. 16, 15, 21, 13, 2): **search**, validator ok
  - not_found: Does low-tech companies like food, manufacturing or retail hold consumer personal data? | search_query: CCPA low-tech companies personal data hold
  - not_found: Where to start for thesis on CCPA? | search_query: CCPA thesis research starting points
  - query raw: `CCPA low-tech companies personal data hold` / cleaned: `CCPA low-tech companies personal data hold`
- **Step 2** (searches left 1, new passages from Art. 15, 5, 38, 21, 11): **decline**, validator ok
  - other_law: Does low-tech companies like food, manufacturing or retail hold consumer personal data?
  - other_law: Where should I start for thesis on CCPA regarding these companies?
  - text: The GDPR articles provided do not address the CCPA or the specific question about low-tech companies holding consumer personal data under CCPA. Therefore the GDPR cannot answer this question.

#### holdout Q048a: WRONG (agent: decline)

Question: Can a public body refuse an access request for audio recordings about me because their file format 'can't be shared externally', and must it convert them into a format I can use?

Expected: answer_single, articles [15]. Writer context: -. Better retrieval: [12, 15, 89, 9, 7]. Calls 3, tokens 5,916, neurons 113.

- **Step 1** (searches left 2, new passages from Art. 12, 15, 89, 9, 7): **search**, validator ok
  - not_found: rule about refusal to share due to file format not being shareable | search_query: GDPR access request refusal file format shareable
  - query raw: `GDPR access request refusal file format shareable` / cleaned: `access request refusal file format shareable`
- **Step 2** (searches left 1, new passages from Art. 61, 12, 15): **search**, validator ok
  - not_found: Whether a public body can refuse an access request for audio recordings because the file format cannot be shared externally | search_query: public body refuse access request audio recordings file format cannot be shared externally GDPR
  - not_found: Whether the public body must convert audio recordings into a usable format for the data subject | search_query: must convert audio recordings into a usable format GDPR access request
  - query raw: `public body audio recordings format refusal GDPR` / cleaned: `public body audio recordings format refusal`
- **Step 3** (searches left 0, new passages from Art. 41, 86, 12, 37, 61): **decline**, validator forced
  - not_found: whether a public body can refuse an access request because the file format cannot be shared externally | search_query: GDPR public body refuse access request file format cannot be shared
  - not_found: whether the public body must convert audio recordings into a user-friendly format | search_query: GDPR convert audio recordings format for data subject access
  - text: whether a public body can refuse an access request because the file format cannot be shared externally
  - errors: no searches left; your form requires `decline`

#### holdout Q048b: correct (agent: answer)

Question: If a public body won't properly answer my access request, can I take it to the data protection regulator?

Expected: answer_single, articles [77]. Writer context: [77, 58, 86, 79, 66]. Better retrieval: [58, 86, 79, 77, 66]. Calls 1, tokens 1,557, neurons 29.

- **Step 1** (searches left 2, new passages from Art. 58, 86, 79, 77, 66): **answer**, validator ok
  - covered Art. 77: Whether you can take a public body to the data protection regulator if it doesn't properly answer an access request

#### holdout Q062: correct (agent: answer)

Question: When an access request asks for CCTV footage that also shows other people, must the controller edit them out, or can it refuse by saying it lacks the technology to edit the footage?

Expected: answer_single, articles [15]. Writer context: [12, 29, 19, 15, 34]. Better retrieval: [12, 29, 19, 15, 34]. Calls 3, tokens 6,044, neurons 115.

- **Step 1** (searches left 2, new passages from Art. 12, 29, 19, 15, 34): **search**, validator ok
  - not_found: Rule about controller's obligation to edit CCTV footage to protect other people's personal data when responding to an access request | search_query: GDPR controller edit CCTV footage other people access request
  - query raw: `GDPR controller edit CCTV footage other people access request` / cleaned: `controller edit CCTV footage other people access request`
- **Step 2** (searches left 1, new passages from Art. 12, 13, 14, 15, 30): **answer**, validator retried
  - covered Art. 12: must controller edit CCTV footage or can it refuse due to lack of tech?
  - errors: part 1: a covered part needs its article number

#### holdout Q079: correct (agent: answer)

Question: Can a public body refuse my access request because the records about me might embarrass it?

Expected: answer_single, articles [15]. Writer context: [12, 57, 17, 58, 89]. Better retrieval: [12, 57, 17, 58, 89]. Calls 2, tokens 3,632, neurons 68.

- **Step 1** (searches left 2, new passages from Art. 12, 57, 17, 58, 89): **search**, validator ok
  - not_found: Rule allowing a public body to refuse a data subject's access request because the records might embarrass the body | search_query: public body refuse access request embarrassment GDPR
  - query raw: `public body refuse access request embarrassment GDPR` / cleaned: `public body refuse access request embarrassment`
- **Step 2** (searches left 1, new passages from Art. 86, 61, 12, 57): **answer**, validator ok
  - covered Art. 12: Whether a public body can refuse an access request because records might embarrass it

### Hold-out notes
- The agent is below always answering (12/17 against 14/17): it declined 3 answer rows and answered 2 of the 3 decline rows. The hold-out has 3 decline rows and no clarify row, so it says little about declining.
- On the tuning rows the same agent got 5/5 decline rows; here 1/3. With numbers this small that is not a measured gap, but 17/20 should not be read as the expected level.
- Q016b was answered through `fallback_form` (its last reply had no tool call).
- Q048a's labelled article (15) was in the first search's passages, and the agent still searched twice and declined.
