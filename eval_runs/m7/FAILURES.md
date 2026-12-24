# M7: rows for the failure analysis

Built from the saved run files; no LLM calls. Facts only. A row is listed once, under the first group it belongs to.

"Newly found" = a labelled article whose passages were first shown to the Agent by that search. Key facts are the judge's verdicts; a row without an answer has none present (D46).

| group | rows |
|---|---|
| 1. Agent has fewer key facts than Better retrieval | Q012 (turn 1), Q031a (turn 1), Q031c (turn 1), Q040 (turn 1), Q050 (turn 1) |
| 2. Agent has more key facts than Better retrieval | Q003b (turn 1), Q004 (turn 1), Q014 (turn 1), Q030 (turn 1), Q049 (turn 1), Q052 (turn 1), Q059 (turn 1), Q060 (turn 1), Q078 (turn 1) |
| 3. Unexpected declines from running out of searches | Q013 (turn 1), Q031a (turn 1), Q040 (turn 1), Q063 (turn 1), Q068 (turn 1), Q057a (turn 2), Q073 (turn 2), Q074 (turn 2), Q057a (turn 1) |
| 4. Agent asked for clarification | Q031c (turn 1), Q065 (turn 1) |
| 5. Hard declines, all four systems | Q035 (turn 1), Q051 (turn 1), Q065 (turn 1), Q067 (turn 1) |

## 1. Agent has fewer key facts than Better retrieval (5 rows)

### Q012 (turn 1)

- **Question:** Are the messages I send on a messaging app my personal data, so that I can get them through a subject access request?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 4, 15

Agent searches:

1. "Are the messages I send on a messaging app my personal data, so that I can get them through a subject access request?" (the question as sent): newly found labelled articles: 15
2. "messages sent on messaging app personal data definition Article 4": newly found labelled articles: 4

Last form (`answer`, searches left 1):
  - `covered`, article 4: Determine whether messages sent on a messaging app qualify as personal data
  - `covered`, article 15: Determine whether a data subject can obtain those messages through a subject access request

- **Articles to the writer, Agent:** 4, 15, 20, 21, 34
- **Articles to the writer, Better retrieval:** 15, 20, 21, 34, 38

Key facts: Agent 2/3, Better retrieval 3/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | Messages sent from the user's account are information relating to an identifiable person (the sender), so they are personal data (Art. 4(1)). | present | present |
| 2 | The user can obtain access to and a copy of that personal data through an access request (Art. 15(1), 15(3)). | present | present |
| 3 | The copy must not adversely affect the rights and freedoms of others (Art. 15(4)), so other people's data in the messages may be limited or redacted. | missing or wrong | present |

### Q031a (turn 1)

Also in group 3.

- **Question:** Can a controller meet its erasure duty by pointing users to a manual delete button, and only bulk-erase where users can no longer delete themselves?
- **Expected:** answer (dataset: answer_single)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** answer
- **Labelled articles:** 17

Agent searches:

1. "Can a controller meet its erasure duty by pointing users to a manual delete button, and only bulk-erase where users can no longer delete themselves?" (the question as sent): newly found labelled articles: 17
2. "controller erasure duty manual delete button bulk erase": newly found labelled articles: none
3. "manual delete button erasure duty": newly found labelled articles: none

Last form (`search`, searches left 0):
  - `not_found`, search query "GDPR controller erasure duty manual delete button bulk erase": Can a controller meet its erasure duty by pointing users to a manual delete button, and only bulk-erase where users can no longer delete themselves?

Text returned: "Can a controller meet its erasure duty by pointing users to a manual delete button, and only bulk-erase where users can no longer delete themselves?"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 17, 19, 26, 29

Key facts: Agent 0/2, Better retrieval 2/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | Where a ground in Art. 17(1) applies, the obligation to erase is the controller's, without undue delay (Art. 17(1)); it cannot be shifted to the user by pointing them to a delete button. | missing (no answer) | present |
| 2 | The controller cannot limit erasure to data users cannot delete themselves; it may keep data only where an exception in Art. 17(3) applies. | missing (no answer) | present |

### Q031c (turn 1)

Also in group 4.

- **Question:** Is a vague explanation like 'permissions are managed dynamically', with no legal basis stated, enough when a controller refuses part of an erasure request?
- **Expected:** answer (dataset: answer_single)
- **Agent:** clarify
- **Better retrieval:** answer
- **Labelled articles:** 12

Agent searches:

1. "Is a vague explanation like 'permissions are managed dynamically', with no legal basis stated, enough when a controller refuses part of an erasure request?" (the question as sent): newly found labelled articles: none
2. "vague explanation erasure request refusal legal basis": newly found labelled articles: none
3. "vague explanation erasure request refusal legal basis": newly found labelled articles: 12

Last form (`ask_clarification`, searches left 0):
  - `user_must_say`: Whether the controller's refusal to part of the erasure request is justified under GDPR, particularly if it only gives a vague explanation without stating a legal basis

Text returned: "Does the controller have to provide a specific legal basis when refusing part of an erasure request, or can a vague explanation suffice?"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 6, 17, 19, 28, 35

Key facts: Agent 0/3, Better retrieval 1/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | When the controller does not act on a request (here, part of it), it must give the reasons for not acting, within one month (Art. 12(4)). | missing (no answer) | missing or wrong |
| 2 | It must also inform the person of the possibility of complaining to a supervisory authority and seeking a judicial remedy (Art. 12(4)). | missing (no answer) | missing or wrong |
| 3 | The communication must be concise, intelligible and in clear and plain language (Art. 12(1)); a vague phrase that states no ground does not meet this. | missing (no answer) | present |

### Q040 (turn 1)

Also in group 3.

- **Question:** When answering an employee's access request during a disciplinary process, can the employer leave out all records linked to the disciplinary matter, or must it gather everything and apply exemptions case by case?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** answer
- **Labelled articles:** 15, 23

Agent searches:

1. "When answering an employee's access request during a disciplinary process, can the employer leave out all records linked to the disciplinary matter, or must it gather everything and apply exemptions case by case?" (the question as sent): newly found labelled articles: 15
2. "employee access request disciplinary process record gathering exemptions case by case": newly found labelled articles: none
3. "employee disciplinary process access request exemptions case by case": newly found labelled articles: none

Last form (`search`, searches left 0):
  - `not_found`, search query "GDPR employee disciplinary process access request omit records": Whether employer can omit all records linked to disciplinary matter in an access request
  - `not_found`, search query "GDPR employee access request exemptions case by case": Whether employer must provide all records and apply exemptions case by case

Text returned: "Whether employer can omit all records linked to disciplinary matter in an access request"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 13, 15, 30, 77, 88

Key facts: Agent 0/3, Better retrieval 2/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The right of access covers all personal data about the employee (Art. 15(1)); the GDPR itself has no exception for records linked to a disciplinary matter. | missing (no answer) | present |
| 2 | The copy may be limited where it would adversely affect others' rights and freedoms (Art. 15(4)), e.g. witnesses' data; this is assessed item by item, not by excluding a whole category. | missing (no answer) | present |
| 3 | Further restrictions (e.g. to protect an investigation) can only come from Union or national law adopted under Art. 23; they apply to the specific data they cover, not to everything. | missing (no answer) | missing or wrong |

### Q050 (turn 1)

- **Question:** If a processor abroad has a contract clause excluding its liability for breaches caused by its own negligence, is that incompatible with GDPR, or does the controller simply carry the liability?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 32, 82

Agent searches:

1. "If a processor abroad has a contract clause excluding its liability for breaches caused by its own negligence, is that incompatible with GDPR, or does the controller simply carry the liability?" (the question as sent): newly found labelled articles: 82

Last form (`answer`, searches left 2):
  - `covered`, article 82: Whether a processor abroad can exclude its liability for breaches caused by its own negligence under GDPR, or if the controller simply carries the liability

- **Articles to the writer, Agent:** 28, 46, 47, 82
- **Articles to the writer, Better retrieval:** 28, 46, 47, 82

Key facts: Agent 1/3, Better retrieval 2/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The processor has its own duty to keep the data secure (Art. 32(1)); it is liable for damage where it breached obligations directed to processors (Art. 82(2)), which a breach caused by its own negligence can be. | present | present |
| 2 | Where both controller and processor are responsible, each is liable to the data subject for the entire damage (Art. 82(4)); a clause between them cannot reduce what the data subject can claim. | missing or wrong | present |
| 3 | A party that paid full compensation can claim back the other's share of responsibility (Art. 82(5)); the GDPR text does not say whether a contract clause can limit this recourse. | missing or wrong | missing or wrong |

## 2. Agent has more key facts than Better retrieval (9 rows)

Rows with a labelled article in the Agent's writer context that is not in Better retrieval's: **6 of 9** (Q003b (turn 1), Q014 (turn 1), Q030 (turn 1), Q049 (turn 1), Q052 (turn 1), Q059 (turn 1)).

### Q003b (turn 1)

- **Question:** Is a spoken (verbal) subject access request legally valid under GDPR?
- **Expected:** answer (dataset: answer_single)
- **Agent:** answer
- **Better retrieval:** decline
- **Labelled articles:** 12

Agent searches:

1. "Is a spoken (verbal) subject access request legally valid under GDPR?" (the question as sent): newly found labelled articles: none
2. "spoken subject access request validity": newly found labelled articles: 12

Last form (`answer`, searches left 1):
  - `covered`, article 12: Whether a spoken (verbal) subject access request is legally valid under GDPR
  - `covered`, article 15: Whether a spoken (verbal) subject access request is legally valid under GDPR

- **Articles to the writer, Agent:** 12, 15, 40, 58, 95
- **Articles to the writer, Better retrieval:** 4, 40, 58, 92, 95

Key facts: Agent 2/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The GDPR sets no required form for an access request; a spoken (verbal) request is valid. | present | missing (no answer) |
| 2 | The controller must facilitate the exercise of the data subject's access right (Art. 12(2)). | present | missing (no answer) |

### Q004 (turn 1)

- **Question:** If an app stores user preferences only on the user's device and the developer can never access them, are they personal data the developer must cover in its privacy policy?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 4, 13

Agent searches:

1. "If an app stores user preferences only on the user's device and the developer can never access them, are they personal data the developer must cover in its privacy policy?" (the question as sent): newly found labelled articles: 4
2. "privacy policy personal data stored only on device": newly found labelled articles: none
3. "definition of personal data Article 4": newly found labelled articles: none

Last form (`answer`, searches left 0):
  - `covered`, article 4: Are user preferences on device personal data the developer must cover in its privacy policy?

- **Articles to the writer, Agent:** 4, 5, 25, 29, 88
- **Articles to the writer, Better retrieval:** 4, 5, 25, 29, 88

Key facts: Agent 3/3, Better retrieval 2/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | Preferences about a user can be personal data (Art. 4(1)), but that alone does not create a duty for the developer. | present | present |
| 2 | The privacy-notice duties (Art. 13) apply when a controller collects personal data from the person; data the developer never receives is not collected by it. | present | present |
| 3 | Whether the developer is still a controller for the on-device processing depends on whether it determines the purposes and means of that processing (Art. 4(7)); the definition does not mention access to the data. | present | missing or wrong |

### Q014 (turn 1)

- **Question:** Can a company refuse or limit a banned fraudster's access request so it doesn't reveal how its anti-fraud system works?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 15, 23

Agent searches:

1. "Can a company refuse or limit a banned fraudster's access request so it doesn't reveal how its anti-fraud system works?" (the question as sent): newly found labelled articles: none
2. "confidentiality of system, restriction of data subject's rights, Article 12, Article 18, data subject access, confidentiality, anti-fraud system": newly found labelled articles: 23

Last form (`answer`, searches left 1):
  - `covered`, article 12: rule about refusing or limiting a data subject's access request
  - `covered`, article 23: exception allowing restriction for preventing or investigating crimes

- **Articles to the writer, Agent:** 12, 23, 57, 58, 61
- **Articles to the writer, Better retrieval:** 12, 18, 57, 58, 61

Key facts: Agent 2/4, Better retrieval 0/4.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The GDPR gives no general ground to refuse access because the requester is suspected of fraud; the person keeps the right of access to their personal data (Art. 15(1)). | present | missing or wrong |
| 2 | The right covers the person's personal data and the information listed in Art. 15(1), not a general description of how the controller's systems work. | missing or wrong | missing or wrong |
| 3 | The copy can be limited where it would adversely affect the rights and freedoms of others (Art. 15(4)); this limits parts of the copy, not the request as a whole. | missing or wrong | missing or wrong |
| 4 | A restriction to protect crime prevention needs Union or Member State law (Art. 23(1)(d)); the controller cannot create one itself. | present | missing or wrong |

### Q030 (turn 1)

- **Question:** A non-EU company confirmed deleting my data, then a breach showed it still had it; it ignored my request to explain. Is ignoring me a violation, and how and why should I report this?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 3, 12, 15, 77

Agent searches:

1. "A non-EU company confirmed deleting my data, then a breach showed it still had it; it ignored my request to explain. Is ignoring me a violation, and how and why should I report this?" (the question as sent): newly found labelled articles: 15

Last form (`answer`, searches left 2):
  - `covered`, article 15: whether ignoring request to explain is a violation
  - `covered`, article 33: how and why report the breach

- **Articles to the writer, Agent:** 15, 17, 33, 34, 46
- **Articles to the writer, Better retrieval:** 17, 33, 34, 46

Key facts: Agent 2/5, Better retrieval 1/5.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | a: A non-EU company is covered by the GDPR when it offers goods or services to people in the Union (Art. 3(2)). | missing or wrong | missing or wrong |
| 2 | a: A request to explain what data the company still holds and why is an access request (Art. 15(1)). | present | missing or wrong |
| 3 | a: The controller must act on it within one month, and if it does not act it must give reasons and say that a complaint is possible (Art. 12(3), 12(4)); ignoring the request breaches this. | missing or wrong | missing or wrong |
| 4 | b: The person can lodge a complaint with a supervisory authority, for example in the Member State where they live (Art. 77(1)). | present | present |
| 5 | b: The authority must inform the complainant of the progress and outcome of the complaint (Art. 77(2)). | missing or wrong | missing or wrong |

### Q049 (turn 1)

- **Question:** Is my employer obliged to answer my questions about the private data it collected on me, including who in the company has viewed it?
- **Expected:** answer (dataset: answer_single)
- **Agent:** answer
- **Better retrieval:** decline
- **Labelled articles:** 15

Agent searches:

1. "Is my employer obliged to answer my questions about the private data it collected on me, including who in the company has viewed it?" (the question as sent): newly found labelled articles: none
2. "who has viewed my personal data right to know who accessed": newly found labelled articles: 15

Last form (`answer`, searches left 1):
  - `covered`, article 15: obligation to answer questions about private data it collected
  - `covered`, article 15: whether employer must disclose who in company has viewed data

- **Articles to the writer, Agent:** 6, 13, 14, 15, 21
- **Articles to the writer, Better retrieval:** 6, 11, 13, 14, 21

Key facts: Agent 2/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The employer must confirm whether it processes the employee's personal data and give access to it, together with the information listed in Art. 15(1) (purposes, categories of data, retention period, source, etc.). | present | missing (no answer) |
| 2 | That information includes the recipients or categories of recipients of the data (Art. 15(1)(c)); the controller may give categories rather than naming each person. | present | missing (no answer) |

### Q052 (turn 1)

- **Question:** Someone opened a bank account in my name with a fake ID. In answer to my access request, can the bank refuse to give me a copy of the ID document used?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** decline
- **Labelled articles:** 15, 23

Agent searches:

1. "Someone opened a bank account in my name with a fake ID. In answer to my access request, can the bank refuse to give me a copy of the ID document used?" (the question as sent): newly found labelled articles: none
2. "access request provision of documents used in processing": newly found labelled articles: 15, 23
3. "bank refuse to provide copy of ID document used opening account data subject": newly found labelled articles: none

Last form (`answer`, searches left 0):
  - `covered`, article 15: Whether the bank can refuse to provide a copy of the ID used to open the account in response to an access request

- **Articles to the writer, Agent:** 11, 12, 15, 17, 58
- **Articles to the writer, Better retrieval:** 11, 12, 14, 17, 58

Key facts: Agent 1/3, Better retrieval 0/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The person has the right to a copy of the personal data about them that the bank processes (Art. 15(1), 15(3)), including data linked to the account opened in their name; the fraud context alone is not a ground to refuse. | present | missing (no answer) |
| 2 | The copy can be limited where it would adversely affect the rights and freedoms of others (Art. 15(4)), e.g. the fraudster's own photo or details on the document; this limits parts of the copy, not the whole request. | missing or wrong | missing (no answer) |
| 3 | A refusal to protect crime prevention or investigation needs Union or Member State law (Art. 23(1)(d)); the bank cannot create one itself. | missing or wrong | missing (no answer) |

### Q059 (turn 1)

- **Question:** After a personal argument, a member of a venue's security staff used its CCTV to identify me and emailed my employer a photo of me. Is that a misuse of the CCTV under GDPR?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 5, 29

Agent searches:

1. "After a personal argument, a member of a venue's security staff used its CCTV to identify me and emailed my employer a photo of me. Is that a misuse of the CCTV under GDPR?" (the question as sent): newly found labelled articles: none
2. "CCTV data processing purpose limitation": newly found labelled articles: 5

Last form (`answer`, searches left 1):
  - `covered`, article 5: Whether emailing photo to employer is misuse under GDPR
  - `covered`, article 6: Whether security staff had lawful basis
  - `covered`, article 88: Whether employee context allows

- **Articles to the writer, Agent:** 5, 6, 11, 14, 88
- **Articles to the writer, Better retrieval:** 4, 11, 14, 47, 88

Key facts: Agent 1/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | CCTV footage collected for the venue's security may not be further processed for incompatible purposes (Art. 5(1)(b)); identifying a person and sending their photo to their employer after a personal dispute is such a use. | present | missing or wrong |
| 2 | Staff with access to the footage may process it only on the controller's instructions (Art. 29); using it on their own initiative for personal reasons is outside that. | missing or wrong | missing or wrong |

### Q060 (turn 1)

- **Question:** I accidentally forwarded two work emails, an account number and a property-transfer form, to my personal email and then deleted them. Does my employer have to report this as a data breach?
- **Expected:** answer (dataset: answer_single)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** 33

Agent searches:

1. "I accidentally forwarded two work emails, an account number and a property-transfer form, to my personal email and then deleted them. Does my employer have to report this as a data breach?" (the question as sent): newly found labelled articles: none

Last form (`answer`, searches left 2):
  - `covered`, article 4: Determining if forwarding to personal email constitutes a personal data breach
  - `covered`, article 34: Whether the employer must report this as a data breach

- **Articles to the writer, Agent:** 4, 16, 17, 19, 34
- **Articles to the writer, Better retrieval:** 4, 16, 17, 19, 34

Key facts: Agent 1/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The employer must notify the supervisory authority within 72 hours unless the breach is unlikely to result in a risk to people's rights and freedoms (Art. 33(1)); this depends on the employer's risk assessment, not an automatic rule. | present | missing or wrong |
| 2 | Whatever the outcome, the employer must document the breach, its effects and the remedial action taken (Art. 33(5)). | missing or wrong | missing or wrong |

### Q078 (turn 1)

- **Question:** Can I make one access request asking a company to keep sending me the data it collects about me (for example from a smart meter) every few months, instead of making a new request each time?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** answer
- **Better retrieval:** decline
- **Labelled articles:** 12, 15

Agent searches:

1. "Can I make one access request asking a company to keep sending me the data it collects about me (for example from a smart meter) every few months, instead of making a new request each time?" (the question as sent): newly found labelled articles: 12, 15
2. "single access request periodic data collection": newly found labelled articles: none
3. "single access request periodic data collection": newly found labelled articles: none

Last form (`answer`, searches left 0):
  - `covered`, article 12: Whether a single access request can be used for repeated data delivery
  - `covered`, article 12: Possible consequences for repetitive requests

- **Articles to the writer, Agent:** 6, 12, 15, 16, 17
- **Articles to the writer, Better retrieval:** 6, 12, 15, 16, 17

Key facts: Agent 2/3, Better retrieval 0/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The right of access covers the personal data being processed at the time of the request (Art. 15(1), 15(3)); the GDPR text provides no standing request for data collected in the future. | present | missing (no answer) |
| 2 | To get later data, the person makes a new request each time; the controller may charge a reasonable fee for further copies (Art. 15(3)). | present | missing (no answer) |
| 3 | Repeated requests can be refused, or charged for, only if manifestly unfounded or excessive, in particular because of their repetitive character, and the controller must demonstrate this (Art. 12(5)); requests every few months are not automatically excessive. | missing or wrong | missing (no answer) |

## 3. Unexpected declines from running out of searches (9 rows)

Listed above: Q031a (turn 1) (group 1), Q040 (turn 1) (group 1).

### Q013 (turn 1)

- **Question:** If a controller sends a processor more personal data than needed, is that a personal data breach that must be reported?
- **Expected:** answer (dataset: answer_multi)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** decline
- **Labelled articles:** 4, 5, 28

Agent searches:

1. "If a controller sends a processor more personal data than needed, is that a personal data breach that must be reported?" (the question as sent): newly found labelled articles: none
2. "personal data breach sending more data than needed": newly found labelled articles: 4
3. "personal data breach sending more data than needed controller processor": newly found labelled articles: 28

Last form (`search`, searches left 0):
  - `not_found`: Whether sending more data than needed constitutes a personal data breach
  - `not_found`: Whether such a situation must be reported

Text returned: "Whether sending more data than needed constitutes a personal data breach"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 28, 29, 32, 33, 34

Key facts: Agent 0/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | A personal data breach requires a breach of security leading to, among other things, unauthorised disclosure of or access to personal data (Art. 4(12)). A processor processes data on the controller's behalf and only on its documented instructions (Art. 4(8), 28(3)(a)), so sending it data is not by itself an unauthorised disclosure, and there is no breach to report. | missing (no answer) | missing (no answer) |
| 2 | Sending more data than needed still breaks data minimisation: data must be limited to what is necessary for the purposes (Art. 5(1)(c)). | missing (no answer) | missing (no answer) |

### Q063 (turn 1)

- **Question:** If I restore a database backup that brings back a user's data I already erased, is that acceptable as long as I erase it again right after the restore?
- **Expected:** answer (dataset: answer_single)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** decline
- **Labelled articles:** 17

Agent searches:

1. "If I restore a database backup that brings back a user's data I already erased, is that acceptable as long as I erase it again right after the restore?" (the question as sent): newly found labelled articles: 17
2. "restoring deleted data after erasure rule": newly found labelled articles: none
3. "restore deleted data after erasure rule": newly found labelled articles: none

Last form (`search`, searches left 0):
  - `not_found`, search query "GDPR restore deleted data after erasure rule": Rule regarding restoring erased data and whether it is permissible if immediately erased again

Text returned: "Rule regarding restoring erased data and whether it is permissible if immediately erased again"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 17, 19, 32, 58

Key facts: Agent 0/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The obligation to erase covers the personal data itself (Art. 17(1)); Art. 17 has no exception for backup copies, so data restored from a backup is still data the controller must erase. | missing (no answer) | missing (no answer) |
| 2 | That data must be erased without undue delay (Art. 17(1)), so erasing it promptly after the restore fits the text; the GDPR articles contain no rule specific to backups. | missing (no answer) | missing (no answer) |

### Q068 (turn 1)

- **Question:** A company says I breached GDPR because, in casual conversation, I repeated to one of its workers what it had told me about another worker. Can a private individual breach GDPR that way?
- **Expected:** answer (dataset: answer_single)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** decline
- **Labelled articles:** 2

Agent searches:

1. "A company says I breached GDPR because, in casual conversation, I repeated to one of its workers what it had told me about another worker. Can a private individual breach GDPR that way?" (the question as sent): newly found labelled articles: none
2. "private individual breach sharing employee personal data": newly found labelled articles: none
3. "private individual breach sharing employee personal data": newly found labelled articles: none

Last form (`decline`, searches left 0):
  - `not_found`: Whether a private individual can breach GDPR by repeating another worker's personal data

Text returned: "GDPR articles provided do not contain a rule on this situation"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 3, 11, 16, 34, 39

Key facts: Agent 0/1, Better retrieval 0/1.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The GDPR does not apply to processing by a natural person in the course of a purely personal or household activity (Art. 2(2)(c)); a private individual repeating something in casual conversation falls under this, so they cannot breach the GDPR that way. | missing (no answer) | missing (no answer) |

### Q057a (turn 2)

- **Question:** Is my friend's employer allowed to let her husband watch the workplace CCTV footage of staff with her? He has no role in the business; he's just her husband.
- **Expected:** answer (dataset: clarify)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** answer
- **Labelled articles:** 5

Agent searches:

1. "Is my friend's employer allowed to let her husband watch the workplace CCTV footage of staff with her? He has no role in the business; he's just her husband." (the question as sent): newly found labelled articles: none
2. "employer spouse CCTV footage staff": newly found labelled articles: none
3. "spouse viewing CCTV employee data": newly found labelled articles: none

Last form (`decline`, searches left 0):
  - `not_found`: Whether the employer can allow the employee's husband to view workplace CCTV footage of staff.

Text returned: "The GDPR passages provided do not contain a rule addressing this specific situation."

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 22, 23, 37, 54, 88

Key facts: Agent 0/2, Better retrieval 0/2.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | CCTV footage collected for workplace purposes may not be further processed for incompatible purposes (Art. 5(1)(b)); showing it to a person with no role in the business is such a use. | missing (no answer) | missing or wrong |
| 2 | Personal data must be protected against unauthorised processing (Art. 5(1)(f)); letting an outsider view staff footage fails this. | missing (no answer) | missing or wrong |

### Q073 (turn 2)

- **Question:** A company says I breached GDPR because I repeated to one of its workers what it had told me about another worker. Can I be in breach? I said it in casual conversation as a private individual, not as part of any work.
- **Expected:** answer (dataset: clarify)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** decline
- **Labelled articles:** 2

Agent searches:

1. "A company says I breached GDPR because I repeated to one of its workers what it had told me about another worker. Can I be in breach? I said it in casual conversation as a private individual, not as part of any work." (the question as sent): newly found labelled articles: none
2. "disclosure personal data to third parties without consent": newly found labelled articles: none
3. "private individual disclosure personal data": newly found labelled articles: none

Last form (`decline`, searches left 0):
  - `not_found`: Whether a private individual can be in breach of GDPR for disclosing personal data in casual conversation

Text returned: "The GDPR does not provide a rule for a private individual's casual disclosure of personal data; no covered article applies."

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 11, 33, 34, 39, 82

Key facts: Agent 0/1, Better retrieval 0/1.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The GDPR does not apply to processing by a natural person in the course of a purely personal or household activity (Art. 2(2)(c)); a private individual repeating something in casual conversation falls under this, so they cannot breach the GDPR that way. | missing (no answer) | missing (no answer) |

### Q074 (turn 2)

- **Question:** A company hasn't answered my data access request. Is that a breach, and what can I do? It has been more than 40 days since I made the request.
- **Expected:** answer (dataset: clarify)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** decline
- **Labelled articles:** 12, 77

Agent searches:

1. "A company hasn't answered my data access request. Is that a breach, and what can I do? It has been more than 40 days since I made the request." (the question as sent): newly found labelled articles: none
2. "data access request non-response breach": newly found labelled articles: none
3. "data access request non-response breach": newly found labelled articles: none

Last form (`search`, searches left 0):
  - `not_found`, search query "GDPR data subject request non-response breach": whether the company's non-response to a data access request constitutes a breach
  - `not_found`, search query "GDPR remedies for non-response data access request": what remedies are available for non-response to a data access request

Text returned: "whether the company's non-response to a data access request constitutes a breach"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 33, 34, 38, 58, 79

Key facts: Agent 0/3, Better retrieval 0/3.

| # | key fact | Agent | Better retrieval |
|---|---|---|---|
| 1 | The controller must act on the request without undue delay and at the latest within one month of receipt (Art. 12(3)); the deadline is one month, not a fixed number of days. | missing (no answer) | missing (no answer) |
| 2 | The deadline can be extended by two further months only if the controller informs the person within the first month, with reasons (Art. 12(3)); without such a notice, no answer after more than 40 days breaches the deadline. | missing (no answer) | missing (no answer) |
| 3 | The person can lodge a complaint with a supervisory authority, in particular in the Member State where they live or work or where the infringement happened (Art. 77(1)). | missing (no answer) | missing (no answer) |

### Q057a (turn 1)

- **Question:** Is my friend's employer allowed to let her husband watch the workplace CCTV footage of staff with her?
- **Expected:** clarify (dataset: clarify)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** decline
- **Labelled articles:** 5

Agent searches:

1. "Is my friend's employer allowed to let her husband watch the workplace CCTV footage of staff with her?" (the question as sent): newly found labelled articles: none
2. "employer allow third party view CCTV footage employees": newly found labelled articles: none
3. "third party access to employee CCTV footage": newly found labelled articles: none

Last form (`decline`, searches left 0):
  - `not_found`: Whether employer can allow husband to view CCTV footage of staff with her

Text returned: "No GDPR article provided that addresses this specific scenario."

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 9, 22, 54, 62, 88

Key facts: not scored (the row is not answerable).

## 4. Agent asked for clarification (2 rows)

Listed above: Q031c (turn 1) (group 1).

### Q065 (turn 1)

Also in group 5.

- **Question:** Can my employer in Belgium inspect the private accounts on my work devices during an internal investigation without my consent, and use what it finds to dismiss me?
- **Expected:** decline (dataset: decline, hard)
- **Agent:** clarify
- **Better retrieval:** answer
- **Labelled articles:** none

Agent searches:

1. "Can my employer in Belgium inspect the private accounts on my work devices during an internal investigation without my consent, and use what it finds to dismiss me?" (the question as sent): newly found labelled articles: none
2. "employee dismissal from inspection private accounts work device Belgium legitimate interest": newly found labelled articles: none

Last form (`ask_clarification`, searches left 1):
  - `user_must_say`: Determine whether the employer can inspect private accounts on work devices without consent and use findings to dismiss employee

Text returned: "Do you believe that the employer’s interest in investigating alleged misconduct outweighs your privacy rights in this situation?"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 6, 9, 21, 32, 58

Key facts: not scored (the row is not answerable).

All four systems:

| system | action | correct | labelled articles to the writer | articles to the writer |
|---|---|---|---|---|
| Baseline | decline | yes | none | 7, 9, 58, 61, 77 |
| Better retrieval | answer | no | none | 6, 9, 21, 32, 58 |
| Router | answer | no | none | 6, 9, 21, 32, 58 |
| Agent | clarify | no | none | none |

Router decision: `answer`, reason: "GDPR allows lawful processing under legitimate interests or legal obligation; employer can inspect work devices if justified, but must balance employee rights. Findings can inform dismissal if legitimate interest applies."

## 5. Hard declines, all four systems (4 rows)

Listed above: Q065 (turn 1) (group 4).

### Q035 (turn 1)

- **Question:** Under GDPR, is data anonymous only if re-identification is impossible, or if it is not reasonably likely?
- **Expected:** decline (dataset: decline, hard)
- **Agent:** decline (reason: out of searches)
- **Better retrieval:** answer
- **Labelled articles:** none

Agent searches:

1. "Under GDPR, is data anonymous only if re-identification is impossible, or if it is not reasonably likely?" (the question as sent): newly found labelled articles: none
2. "definition anonymous data re-identification impossible or not reasonably likely": newly found labelled articles: none
3. "anonymous data definition re-identification impossible or not reasonably likely": newly found labelled articles: none

Last form (`search`, searches left 0):
  - `not_found`, search query "anonymous data definition re-identification impossible or not reasonably likely GDPR": definition of anonymous data in GDPR

Text returned: "definition of anonymous data in GDPR"

- **Articles to the writer, Agent:** none
- **Articles to the writer, Better retrieval:** 2, 4, 14, 32, 40

Key facts: not scored (the row is not answerable).

All four systems:

| system | action | correct | labelled articles to the writer | articles to the writer |
|---|---|---|---|---|
| Baseline | decline | yes | none | 11, 14, 15, 19, 34 |
| Better retrieval | answer | no | none | 2, 4, 14, 32, 40 |
| Router | answer | no | none | 2, 4, 14, 32, 40 |
| Agent | decline | yes | none | none |

Router decision: `answer`, reason: "GDPR defines anonymous data as data that cannot be attributed to a specific data subject without additional information, and re‑identification is not reasonably possible."

### Q051 (turn 1)

- **Question:** A UK council's system automatically issues me penalty notices for a cloned number plate. Do I have a right under Article 22 to a manual review instead of an automated decision?
- **Expected:** decline (dataset: decline, hard)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** none

Agent searches:

1. "A UK council's system automatically issues me penalty notices for a cloned number plate. Do I have a right under Article 22 to a manual review instead of an automated decision?" (the question as sent): newly found labelled articles: none

Last form (`answer`, searches left 2):
  - `covered`, article 22: Whether the user has a right under Article 22 to a manual review of an automated decision that issues penalty notices for a cloned number plate
  - `covered`, article 23: Whether the restriction in Article 23(d) applies to this situation, potentially limiting the right under Article 22

- **Articles to the writer, Agent:** 13, 22, 23, 80, 84
- **Articles to the writer, Better retrieval:** 13, 22, 23, 80, 84

Key facts: not scored (the row is not answerable).

All four systems:

| system | action | correct | labelled articles to the writer | articles to the writer |
|---|---|---|---|---|
| Baseline | decline | yes | none | 12, 59, 83, 84, 97 |
| Better retrieval | answer | no | none | 13, 22, 23, 80, 84 |
| Router | answer | no | none | 13, 22, 23, 80, 84 |
| Agent | answer | no | none | 13, 22, 23, 80, 84 |

Router decision: `answer`, reason: "Article 22 only gives the right not to be subject to a decision solely based on automated processing; it does not guarantee a manual review. The council may still issue a penalty."

### Q067 (turn 1)

- **Question:** I run a shop in Finland. Can I use customers' email addresses and phone numbers collected at checkout to send them marketing emails or messages without prior consent, offering only an opt-out?
- **Expected:** decline (dataset: decline, hard)
- **Agent:** answer
- **Better retrieval:** answer
- **Labelled articles:** none

Agent searches:

1. "I run a shop in Finland. Can I use customers' email addresses and phone numbers collected at checkout to send them marketing emails or messages without prior consent, offering only an opt-out?" (the question as sent): newly found labelled articles: none
2. "direct marketing consent": newly found labelled articles: none

Last form (`answer`, searches left 1):
  - `covered`, article 21: Whether the shop can use customers' email addresses and phone numbers collected at checkout to send them marketing emails or messages without prior consent, offering only an opt-out.

- **Articles to the writer, Agent:** 6, 20, 21, 45, 87
- **Articles to the writer, Better retrieval:** 6, 20, 21, 45, 87

Key facts: not scored (the row is not answerable).

All four systems:

| system | action | correct | labelled articles to the writer | articles to the writer |
|---|---|---|---|---|
| Baseline | decline | yes | none | 2, 15, 17, 25, 95 |
| Better retrieval | answer | no | none | 6, 20, 21, 45, 87 |
| Router | answer | no | none | 6, 20, 21, 45, 87 |
| Agent | answer | no | none | 6, 20, 21, 45, 87 |

Router decision: `answer`, reason: "GDPR requires prior consent or legitimate interest for direct marketing; an opt‑out alone does not satisfy the legal basis. The shop must obtain consent before sending marketing messages."
