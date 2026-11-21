# Understanding transaction matching and the manual-review counts

> Historical investigation before the fixes. For the implemented policy and verification results, read [Matching implementation update](MATCHING_IMPLEMENTATION_UPDATE.md).

Reviewed: 20 November 2026. This document describes the code currently in this repository, including its limitations. It is an investigation, not a claim that the matching rules have been changed.

## 1. What I found

The application does compare simple spreadsheet rows. The difficult part is establishing that two rows represent the same movement of money, rather than two unrelated transactions with the same amount.

There are **two separate issues** behind a large manual count:

1. **The dashboard combines different types of work.** Its “Manual work required” KPI includes uncertain suggestions, missing counterparts, ordinary bank payments, coding conflicts and held transactions. It includes transactions that the Transfers page calls **Needs review**. Therefore, this KPI does not mean every entry scored below 50%.
2. **The matching engine has restrictions that can prevent otherwise useful identification.** Description parsing is narrow; matching needs a supplied counterpart row; identical observations are treated as uncertain; ownership is indexed partly by last four digits; and saved-file replacement can reduce date coverage.

**I cannot identify the exact cause of your current totals from stored production examples in this checkout:** a read-only query of the database configured by this repository returned zero saved matching runs. Your running application may use another environment or database, or its data may have been cleared. The findings below distinguish verified code behaviour from causes that still need checking against your particular upload.

## 2. The three numbers that must not be confused

| Number | What it counts | What it does not mean |
|---|---|---|
| Uploaded transaction rows | Valid raw bank entries from the supplied files | All rows are transfers |
| Transfer records shown | Focus-company entries, with exact reciprocal matched pairs potentially displayed once | The same number as all uploaded rows across all companies |
| Dashboard manual work | Unapproved work that is not counted as a clean engine match | Only scores below 50%, or only entries with no suggestions |

**Example:** a file contains 400 valid rows: 300 merchant payments, 50 transfers with counterparts and 50 transfers whose other bank file is absent. All 400 are retained. Keeping the merchant payments visible is different from expecting the engine to pair those payments with deposits in another bank.

The manual count grew when the application was changed to retain **every raw focus-bank row** in Transfers. That change prevents invisible rows, but it also makes the tile a broad work queue rather than a measurement of transfer-matching failure.

## 3. What happens after selecting a file and bank

1. The user selects the customer, company and registered bank account. The selected bank supplies the source account identity; the description normally identifies the **other** bank.
2. The upload is checked for accepted file type, size, virus-scan result and usable rows. The normal interface accepts raw transactions, one file per bank per check.
3. Dates, descriptions and amounts are normalized. Amounts become integer cents so comparisons do not depend on floating-point rounding.
4. The file and validated import metadata are stored. Running matching creates a fixed snapshot of the input selection.
5. For statement imports, the snapshot contains the current upload plus eligible saved files for other active banks belonging to the same customer.
6. The worker loads those rows, identifies ownership, generates possible pairs, resolves identities and calculates scores.
7. Results are persisted. The Transfers page reads the latest completed result per focus company; it does not run a new match each time the page is opened.
8. Saved reviews and bank exceptions influence the displayed state separately from the original evidence score.

**Example:** upload NGASW account 5354. Its description says `Transfer from SMALL BUSINESS CHECKING xxx5504`. Account 5354 is the source row's account; 5504 is a proposed counterpart bank. The app must still find the actual withdrawal from 5504.

## 4. What happens when only one file is uploaded

The engine does not search every historical spreadsheet or every bank transaction ever stored in the database. It compares the files frozen into that run.

For normal registered statement imports:

- The current upload takes priority for its bank.
- Other banks can contribute their most recent eligible validated, clean-scanned saved file.
- The bank and company must still be active and their recorded versions must agree with the saved file metadata.
- Files belong to the same customer. Other customers' files are excluded.
- Selection is **replacement per bank, not an accumulation of all months**.

**Example:** a saved May–July file exists for 5504. A new August-only file for 5504 becomes the selected snapshot. A later May upload for 5354 may now have no May counterpart from 5504, even though an older file once contained it.

**Another example:** editing company or bank details changes its version. A previously saved file can stop qualifying for automatic reuse. That can reduce counterpart coverage without any change to the amount/date matching formula.

If there is genuinely only one source bank and no reusable counterpart file, knowing the account number from its description cannot create the missing bank entry. The result can identify the intended account but must leave the counterpart date, description and amount absent.

Browser pending observations use a separate source path. Their snapshots are not combined with uploaded statements, and passive/mock/import capture families have their own ingestion boundaries. This guide's reusable-file explanation concerns statement uploads.

## 5. Row normalization

| Field | Current behaviour | Example or limitation |
|---|---|---|
| Date | ISO dates, US month/day/year, or Excel date objects | `2026-06-10` and `06/10/2026` mean June 10; `10/06/2026` means October 6 |
| Amount | Signed Amount, otherwise Received minus Spent | `-900.00` / `(900.00)` is money out; `900.00` is money in |
| Description | Required, retained for evidence | Empty descriptions reject validation |
| Source bank | Selected account metadata takes precedence | A declared Account/BankCode that disagrees is rejected |
| Currency | Registered upload metadata or row currency | Conflicting known currencies cannot pair |
| Row identity | Company, account, date, cents and description, with file/sheet/row provenance | Different source rows keep distinct IDs |
| Repeated identity | Counts equal company/account/date/amount/description combinations | Distinct genuine bank entries can still receive duplicate warnings |

Zero amounts, unreadable dates and invalid required fields fail validation rather than silently becoming confident matches. Leading zero account suffixes such as `0143` matter.

## 6. First gate: is another row even an eligible candidate?

For source A and possible counterpart B, the engine requires:

1. Both entries are bank-account entries.
2. Amounts are exactly opposite: A cents = minus B cents.
3. Dates are within **two calendar days**, inclusive.
4. For Interbank, accounts differ and companies agree. Candidate generation starts from the withdrawal side to avoid creating the same same-company pair twice.
5. For Intercompany, companies differ.
6. If both currencies are known, they must agree.
7. Recognized description references must agree with the opposite account.
8. A recognized `transfer to` / `transfer from` direction must agree with the sign.
9. Historical coding conflicts can block an account-free pair. Explicit recognized bank references can retain a pair despite conflicting historical coding.

**Valid:** NGASW/5354 receives +900 on June 10; NGASW/5504 pays -900 on June 11; the incoming description names 5504.

**Invalid:** source description names 5504 but the only -900 is on 5471. The engine must not substitute 5471 just because its date and amount match.

**Invalid:** +900 versus -899.99, or a three-day gap. These are not eligible under the current rules.

An entry rejected at this gate does not receive a medium-confidence candidate score. If no other candidate remains, it becomes missing/manual. This is a major reason that changing score thresholds alone cannot fix low match counts.

## 7. Description account extraction: a confirmed limitation

The current engine recognizes patterns such as:

- `Transfer to ... xxx5504`
- `Transfer from ... xxx5504`
- `CHECKING xxx5504`
- `SAVINGS xxx5504`

The transfer-to/from expression searches up to 120 characters before the three-x account mask. It is not a general parser for every bank description.

These formats are **not reliably recognized by the engine today**:

- `Transfer to CHECKING ****5504`
- `Account ending in 5504`
- `Account #5504`
- `CHECKING xx5504` or four x characters instead of exactly three
- A long description where the account falls outside the transfer-reference pattern and does not have the recognized checking/savings form

There is also a display inconsistency: dashboard reference detection accepts broader masked forms than the matching engine. A chart can count an entry as “Account in description” even though the matching engine did not extract that reference.

**Measured example:** `Transfer to CHECKING xxx5504` with one verified opposite bank row scored 95%; changing only the mask to `****5504` scored 50% in the same test because the explicit account evidence was no longer recognized.

The fix should be a shared, tested account-reference parser used by the engine and UI, with ambiguous numbers kept separate from verified account references. Extracting every four-digit number would wrongly treat dates or reference numbers as accounts.

## 8. Choosing the best eligible candidate

Candidate ranking and confidence scoring are different operations.

The ranking priority is:

| Evidence | Priority used for ranking |
|---|---:|
| Corroborated existing QBO match | 100 |
| Corroborated reciprocal intercompany accounting evidence | 90 |
| Reciprocal description bank references | Base 50, with limited historical support increments |
| One-sided description bank reference | 30 |
| Historical target evidence without a description bank reference | 20 |
| No reference/history target | 10 |

Within an evidence priority, the closest date wins. An exact tie remains unresolved; sorting by ID is used for display only.

To accept an identity, A must have one best B, and B must also have A as its unique best available counterpart. Accepted identities reserve their entries so incompatible pairs cannot reuse the same bank row. The application can show a primary option plus up to three eligible alternatives.

**Example:** 5504 has -900 on June 10 and -900 on June 11. For a June 10 incoming row referencing 5504, the same-day candidate wins if its reverse comparison also uniquely chooses that incoming row.

**Example:** two -900 entries occur on 5504 on June 10 with equally strong evidence. The account is clear, but the transaction identity is not. The engine must show suggestions instead of choosing the first spreadsheet row.

## 9. Identity checks beyond the amount and date

A recognized account does not bypass these checks:

- No repeated normalized source identities on either side.
- Verified bank ownership on both sides.
- Only one owner in the engine's owner set for each last-four account code.
- Supported raw direction, or special evidence for a categorized-only counterpart.
- Compatible amount, date, references and known currency.
- Description references, corroborated existing coding, or the supported exact-date transfer rule.

**Important design limitation:** ownership is partly indexed by the four-digit suffix across companies. If two legitimate banks in different companies share suffix 5504, the owner set can contain more than one company and identity acceptance fails. The durable identity should be the registered bank ID plus company/customer; a suffix should be evidence used to resolve that identity, not its unique key.

## 10. The score calculation

These are evidence scores, not measured accuracy percentages.

### Base additions

| Evidence | Points |
|---|---:|
| Exact opposite amount | 25 |
| Same date / one-day gap / two-day gap | 15 / 12 / 10 |
| Fully verified unique ownership / otherwise | 10 / 5 |
| Reciprocal references / one-sided reference / historical target / none | 30 / 20 / 15 / 0 |
| Categorized evidence for source | 5 |
| Categorized evidence for counterpart | 5 |
| Transfer evidence on both descriptions/actions | 5 |
| Accepted unique identity | 5 |

### Promotions and caps

- Exact same-day, mutually unique raw transfers on two verified banks can reach **at least 95%**, even without account numbers, when both entries contain supported transfer evidence and have no conflicting references/history.
- An accepted unique explicit-reference raw pair receives a floor of **95% / 93% / 91%** for gaps of zero / one / two days.
- Unresolved identity is capped at **60%**.
- Repeated normalized observations are capped at **49%**.
- Categorized-only counterpart is capped at **75%**.
- Inferred direction is capped at **60%**.
- Ordinary account-free rows with neither transfer evidence nor target history are capped at **49%**.
- Incomplete ownership has a **75%** cap, but a later nonunique cap can reduce it further.
- Missing currency is capped at **95%**; it does **not** automatically force manual review.
- Other evidence combinations can be capped at **85%** unless stronger supported identity rules apply.

These operations run in a particular order. Adding the base points alone is not enough to predict the final score.

## 11. Exact queue rules

| Situation | Transfers state |
|---|---|
| Actual identified counterpart, score >90%, no blocking/manager exception | Ready to Post |
| Candidate score 50%–90%, inclusive | Needs review |
| Candidate score >90% but identity/exception checks still require review | Needs review |
| Candidate score <50% | Manual review required |
| No eligible counterpart / unresolved classification | No match found, included in manual filtering |
| Saved accountant acceptance | Approved |
| Corroborated existing QBO mapping | Posted display state |

**Exactly 50% is Needs review. Exactly 90% is Needs review.** A high score alone cannot accept a conflicting identity. “Ready to Post” does not send any accounting entry to QBO.

The settings page displays the >90% policy. The older stored `review_threshold` preference is not passed into this engine's score formula or used as a freely adjustable queue boundary.

## 12. Why the dashboard can say manual even for a useful suggestion

The dashboard currently puts an entry into one of these buckets, in order:

1. Existing corroborated mapping.
2. Accountant-approved entry, split by unchanged / human input / unavailable approval details.
3. Clean engine match awaiting checking.
4. Everything else becomes **manual work required**.

That fourth bucket includes the **Needs review** entries from Transfers. It also includes an identified engine pair with a historical coding conflict. Dashboard chart helpers additionally map the under-50 manual category to the chart's missing category.

**Example:** 10 suggestions score 60%, and 20 entries have no counterpart. Transfers should show 10 Needs review and 20 missing/manual. The dashboard manual KPI can show 30. That is aggregation behaviour, not proof that all 30 scores became zero.

Recommendation: show separate operational counts for **Ready to Post**, **Suggestions needing verification**, **No counterpart found**, **Ordinary/unclassified bank entries** and **Blocked by an exception**. Keep approved work separate. This makes the engine's actual contribution visible without pretending a suggestion has no value.

## 13. Verified examples from this investigation

These examples were run against the current engine with isolated normalized test rows. They did not import data into your application database.

| Source / counterpart | Actual score | Actual result |
|---|---:|---|
| `Transfer to CHECKING xxx5504` / unique +900 deposit on 5504, same day | 95% | Identified bank transfer |
| Same recognized reference, counterpart one day later | 93% | Identified bank transfer; covered by passing test |
| Same recognized reference, counterpart two days later | 91% | Identified bank transfer; covered by passing test |
| `Funds Transfer` / `Deposit`, same day, no account reference | 50% | Suggested; Needs review |
| `Payment` / `Deposit`, same day, no account reference | 49% | Suggested; Manual review required |
| `Transfer to CHECKING ****5504` / `Deposit` | 50% | Suggested; account-mask parser limitation |
| `Funds Transfer` / `Funds Transfer received`, unique verified banks, same day | 95% | Identified bank transfer |
| NGASW `Transfer to CHECKING xxx0143` / JSB account 0143 deposit | 95% | Identified intercompany transfer |
| Referenced 5504, but only a different account has the opposite amount | No accepted pair | Referenced account retained; counterpart transaction absent |
| Two equally strong counterpart entries | At most 60%, or 49% if repeated identities | Suggestions; no arbitrary winner |

The engine is therefore capable of producing both high-confidence matches and Needs review results. The claim that the code always sends everything to manual is not reproduced by these examples. Your upload-specific issue still needs its source snapshot and row reasons inspected.

## 14. Implemented versus remaining work

| Capability | Current position |
|---|---|
| Exact opposite amounts and inclusive ±2-day dates | Implemented |
| Same-company and cross-company matching | Implemented and covered by tests |
| Recognized description bank priority | Implemented |
| Exact-date unique transfers without account numbers | Implemented with transfer-evidence restrictions |
| Primary candidate and three alternatives | Implemented, eligible candidates only |
| Keep all raw focus-bank entries visible | Implemented, contributes to broad manual counts |
| Explain row score and missing counterpart | Implemented; explanations do not yet provide a full rejection funnel |
| Broad bank-specific account masks and consistent UI parser | Needs improvement |
| Stable identity for equal last-four suffixes in different companies | Needs improvement |
| Distinguish real duplicate bank transactions from repeated observations | Needs stronger identifiers/provenance logic |
| Preserve all useful months when replacing a bank file | Current replacement policy can lose matching coverage |
| Reuse saved statements after harmless metadata edits | Current version checks can omit them |
| Separate useful suggestions from genuinely manual work in dashboard KPI | Needs improvement |
| Per-run reason counts explaining every failed candidate gate | Not currently exposed as a complete diagnostic funnel |
| One-to-many, many-to-one or split transfers | Not implemented by this pair engine |
| Net-of-fee transfers and foreign-exchange conversions | Not implemented; exact-opposite rule excludes them |
| Joint assignment across competing transactions | Current approach is iterative mutual-best reservation, not a global optimization solver |
| Automatic re-evaluation of all companies after any new statement | Latest results are retained per focus company; a new upload does not itself rewrite every company's saved result |

## 15. What should be checked first for your files

1. **Source coverage:** list exactly which bank files and months entered the failing run. Do not start by lowering thresholds.
2. **Account extraction:** compare the exact description text to the supported patterns. Check `xxx`, stars, “ending in”, leading zeroes and long descriptions.
3. **Amount/direction:** verify both sides are present with opposite signs and equal cents.
4. **Date interpretation:** confirm dates are being read in the intended US/ISO format and the gap is at most two days.
5. **Ownership:** inspect verification and repeated suffixes across companies.
6. **Repeated identities:** determine whether identical date/amount/description rows are genuine separate movements or repeated exports.
7. **Identity resolution:** distinguish one candidate from one uniquely mutual candidate. Check whether another transaction already competes for it.
8. **Presentation:** compare the actual row state to the dashboard's broad manual bucket.
9. **Snapshot freshness:** ensure the page is reading a completed run made after the required counterpart files were supplied.

A useful future diagnostic table would contain: source row ID, source bank/date/amount, extracted references, number of opposite-amount rows, rows within date window, rows surviving references/currency/history, candidate IDs, ownership/duplicate restrictions, final score and final queue. That will make “why did this not match?” directly inspectable.

## 16. Code locations

| Stage | Source |
|---|---|
| Freeze current plus reusable statement files | `backend/app/services/statement_sources.py` |
| Worker execution, registry snapshot, result storage | `backend/app/services/reconciliation.py` |
| File parsing, signed cents, date parsing, repeated identities | `backend/app/engine/loaders.py` |
| Ownership, account references and identity support | `backend/app/engine/references.py` |
| Candidate gates, ranking, mutual-best selection and options | `backend/app/engine/matching.py` |
| Confidence points, promotions and caps | `backend/app/engine/scoring.py` |
| Orchestration and result conversion | `backend/app/engine/runner.py` |
| Unmatched-row retention and backend queue classification | `backend/app/services/results.py` |
| Latest per-company view and saved decisions | `backend/app/transfer_desk.py` |
| Exception-driven restrictions | `backend/app/bank_exceptions.py` |
| Transfers queue classification | `frontend/src/review.js`, `frontend/src/transferPresentation.js` |
| Dashboard manual aggregation and charts | `frontend/src/processingMetrics.js`, `frontend/src/dashboard.js` |

## 17. Validation performed

- Read the import, snapshot, normalization, ownership, candidate, ranking, scoring, result and display paths above.
- Ran `python -m pytest backend/tests/test_matching_policy.py backend/tests/test_engine.py backend/tests/test_import_matching_cycle.py backend/tests/test_raw_bank_imports.py -q`: **31 tests passed**.
- Ran the six explicit scenario comparisons reported above using isolated normalized rows.
- Read-only inspection of the configured database found **zero saved matching runs**. No transactions, reviews or application settings were created, changed or deleted for this audit.
- No scoring policy, matching logic, production data or QBO state was changed. The next implementation should address the verified limitations and use your actual failing snapshot to establish which ones explain your totals.
