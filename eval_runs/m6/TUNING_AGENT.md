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

