# QBO transfer posting: existing entries, duplicate prevention and bank-feed matching

Status: design and implementation sequence, 20 November 2026. Live write-back is not implemented or enabled by this change. The current application connects to QBO and reads accounting data; approvals are saved locally. The browser extension collects observations and never changes QBO.

Implementation update, 21 November 2026: **stage 1 is implemented**. Approved pair reviews can prepare and persist a read-only posting plan from the transfer panel. Plans query current QBO books and retain their evidence, approval version, proposed payload and operation identity. No accounting create/update endpoint is enabled. Sandbox write transport, verified receipts, correction execution and intercompany execution remain outstanding; the details below still govern those stages.

## 1. The important distinction

A transaction visible in QBO Banking is not necessarily an accounting entry in QBO's books. A downloaded **For review** item and a recorded Transfer, Expense, Deposit or Journal Entry are different objects. Capturing a pending bank row does not establish whether a corresponding accounting entry already exists.

Intuit states that the Accounting API does not support fetching, accepting, categorizing or matching Banking For review items. Reading a network response through the extension does not provide a supported write endpoint. We must not replay private Banking requests or automate those actions through the extension. [Intuit's Banking API clarification](https://help.developer.intuit.com/s/question/0D5TR00001a1LyM0AU/can-you-confirm-the-supported-api-to-fetch-and-post-banking-for-review-pending-bank-feed-transactions-our-automation-pulls-gl-posted-txns-then-needs-to-acceptmatchcategorize-pending-feed-items-and-create-posted-expensetransferdeposit-records)

The supported distinction is: create or update an accounting entry where necessary, then match the downloaded bank item to that entry inside QBO. QBO describes matching as linking a downloaded transaction to an existing accounting record. A successful accounting API response must never be presented as proof that its bank-feed item was matched. [QBO matching guidance](https://quickbooks.intuit.com/learn-support/en-us/help-article/bank-feeds/match-online-bank-transactions-quickbooks-online/L6qyw0PvP_US_en_US?uid=lv34rsvg)

## 2. What we do for each approved transfer

| Fresh QBO check | Action | What we must avoid |
| --- | --- | --- |
| Correct accounting entry already exists | Save its verified QBO identity and link it to the approved transfer. No new entry. | Reposting it, or editing its description merely to label it as ours. |
| Identified existing entry is coded incorrectly | Show an explicit correction preview. Update only the approved fields using that entity's supported API and current version. | Delete/recreate, change entity type implicitly, or replace unrelated lines. |
| Only pending bank observations exist and a complete current ledger check finds no corresponding entry | Create the approved accounting entry once. Keep bank-feed matching as a separate QBO action. | Creating a second bank-feed item or claiming we accepted the pending item. |
| One intercompany side exists and the other is absent | Link the existing side; create only the verified missing side under the approved accounting treatment. | Creating both sides again. |
| Multiple existing candidates, incomplete reads, stale data or uncertain identity | Stop posting and display the uncertainty for review. | Treating failed or partial searches as proof of absence. |

Example: NGASW bank 5354 receives $900 from bank 5504. A unique opposite bank row can make the local match 99% confident. Before posting, separately check QBO for a Transfer already moving $900 from 5504 to 5354. If it exists correctly, link it. If it does not, a new same-company Transfer may be appropriate; the two pending bank rows still need to be matched to that one accounting transfer in QBO. A matching score is not a duplicate check.

## 3. Same-company and intercompany accounting

**Interbank:** normally propose one same-company Transfer affecting both bank accounts, not one new transaction for each imported row. Verify current entity fields in the sandbox before implementing the payload. The two editable descriptions shown in our preview cannot be assumed to map to two independent Transfer line descriptions; show exactly which memo/description fields the selected entity supports.

**Intercompany:** QBO companies have separate books and Realm IDs. A Transfer cannot span two realms. Each company needs its own approved accounting treatment and independently verified operation. Our paired journal preference can use the configured Due to / Due from accounts; expense/check and deposit treatments are also possible depending on the accountant's policy. Do not automatically create accounts or impose one treatment on every company. [Intuit's intercompany guidance](https://quickbooks.intuit.com/learn-support/en-us/help-article/bank-deposits/transfer-funds-companies/L5xjE28PT_US_en_US?uid=lyd0v8ej)

Journal entries require balanced debit and credit lines. Their line descriptions can carry the approved AV_ descriptions. [JournalEntry API](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/journalentry)

**Different bank dates:** retain both statement dates. One Transfer has one accounting date, so the reviewer must see the chosen effective date and any configured transfer-in-transit policy. Do not silently choose whichever bank row is currently open.

**Grouped transfers:** retain the actual membership of the matched group. Do not invent one-to-one links between identical rows or collapse six $200 items into a $1,200 posting unless the approved accounting and bank-feed matching plan supports that representation. Group posting remains blocked until that representation is tested.

## 4. End-to-end application flow

1. Import a statement against its selected registered bank, or synchronize a complete authorized browser capture. Persist observations without modifying their original values.
2. Run the existing matching engine unchanged. Preserve source IDs, candidate evidence and both bank dates.
3. Reviewer selects a counterpart/group, checks the accounting preview, edits supported AV_ descriptions and approves. Approval alone performs no QBO write.
4. Build a posting plan using the verified company connection, environment, Realm ID, live QBO bank IDs and configured intercompany accounts.
5. Read current QBO books for all relevant entity types and accounts, including both sides of an intercompany transfer. Read through all required pages. Partial, capped or failed reads block the plan. Inspect stored identities and previously completed operations before considering new creates.
6. Classify each operation as link-existing, correct-existing, create-missing or blocked. Show the exact field changes, accounting date and unresolved bank-feed work to the reviewer.
7. Recheck permissions, approval version, posting period, bank exceptions, account ownership, currency, balanced entries and duplicate reservations immediately before execution.
8. Execute each durable approved operation once, recording attempts and QBO responses. Re-read the result and verify its accounting effects before marking it confirmed.
9. Record individual outcomes in the transaction timelines. If another company fails after the first succeeds, show partial completion and retry only the unconfirmed operation. Do not automatically delete the successful entry.
10. Keep accounting completion and bank-feed matching status separate. Only a confirmed create/update operation belongs in Approved and Posted; linked pre-existing entries retain their own status.

## 5. Duplicate prevention and recovery

- Keep accounting identity `(environment, Realm ID, entity type, QBO ID, line ID where applicable)` separate from pending observation identity `(environment, Realm ID, bank ID, pending ID)`. A pending ID is not a Transfer or JournalEntry ID.
- Add durable posting intents, per-company operations, source links and attempt records through a database migration. Keep the current matching and database architecture; do not replace it. The approved payload, hash, local approval version and preflight evidence must be retained.
- Use a canonical transfer/group operation identity independent of matching run ID. Re-running matching must not authorize another posting. File row numbers and file hashes alone cannot identify the same transaction across revised exports, and identical real transactions must not be deduplicated solely by amount/date.
- Reserve source membership and operation identity with database constraints and locking. Recheck live ledger state before an operation becomes executable. Searches can identify possible duplicates but ambiguous matches require review.
- Persist one QBO `requestid` per immutable write operation. Retry the same payload with the same ID after timeouts; never generate a fresh create request just because the response was lost. Respect the documented length and per-realm uniqueness rules. [Intuit request identity reference](https://static.developer.intuit.com/output_html/qbo/docs/learn/learn-basic-field-definitions.html)
- An AV_ description is an audit marker, not a unique identifier. DocNumber, a matching percentage, or a two-cent amount tolerance must not be used as sufficient duplicate proof.
- For updates, read the current entity and SyncToken. Review the complete supported field diff, preserving unrelated lines, tax, classes, linked documents and account/amount/date values unless explicitly approved. Stale-version errors require a refreshed preview, not a forced overwrite. [Intuit error reference](https://static.developer.intuit.com/output_html/qbo/docs/develop/troubleshooting/error-codes.html)
- Apply throttling per realm/environment, bounded retries and Retry-After handling. Store sanitized errors and correlation IDs, never OAuth tokens. A cross-company operation is not an atomic QBO transaction.

## 6. How the supplied migration guide applies

Read in full: `Documents/QBO_API_CONNECTION_AND_POSTING.md`.

Reuse its encrypted-token handling, explicit realm/account mapping, write guard, persistent cross-references, validation and recoverable operation logs. Keep this application's existing browser OAuth connection and token-refresh flow instead of introducing manual token-paste scripts.

Do not copy its create-every-source-row migration strategy, automatic DocNumber suffixes after conflicts, loose amount duplicate checks, or automatic account renaming/reactivation. Those migration choices could create duplicates or unexpected bookkeeping changes here. Use the current application's environment variable names rather than copying the other project's configuration names.

## 7. Existing code and missing implementation

| Area | Current state | Required work |
| --- | --- | --- |
| OAuth and verified company binding | Present in `qbo_routes.py` and `qbo_client.py` | Reuse; do not create another connection system. |
| QBO bank mapping and accounting reads | Present; normalized records retain entity ID, line ID, SyncToken and raw entity | Fresh posting preflight and entity-specific duplicate resolution. |
| Pending browser capture | Observation ingestion and matching integration | Keep read-only; no bank-feed write claims. |
| Matching and local approval | Present | Preserve behavior and connect approved versions to posting plans. |
| Posting persistence | No durable QBO write-operation ledger | Add intent/operation/link/attempt tables and constraints. |
| QBO write transport | Not implemented | Fixed-host guarded POST/update transport, idempotent requests and verified receipts. |
| Accounting correction preview | Proposed local entry only | Exact live entity diff and supported description mapping. |
| Approved and Posted | No verified application posting receipts | Populate only after implemented and confirmed write operations. |
| Bank-feed acceptance/matching | Not supported by Accounting API | Separate QBO UI task and separate status. |

A company posting window in our app does not prove that QBO's books are open or that an entry is unreconciled. Check the restrictions exposed by the chosen entity/API, block unknown unsafe edits, and surface QBO validation errors without bypassing them.

## 8. Implementation and sandbox acceptance order

1. Implement database operation records and read-only posting plans, including existing-entry resolution. No writes.
2. Implement guarded same-company sandbox Transfer creation and exact response verification. Prove double-click, concurrent requests, repeat imports and lost-response retries create only one entry.
3. Implement reviewed updates for explicitly supported entity types. Test stale SyncTokens, protected/linked records and preservation of unrelated fields.
4. Implement two-company operations with partial-success recovery and existing-one-side cases.
5. Verify duplicate candidates, missing currency/account mapping, date gaps, closed periods, grouped entries and bank-feed UI matching behavior.
6. Enable the UI action only for supported, validated plans and an explicitly enabled authorized environment. Production remains disabled until sandbox results and accounting treatment are reviewed.

Required test cases include correct existing Transfer, wrong existing categorization, no ledger entry, ambiguous existing entries, one side already posted, partial intercompany failure, missing API page, timeout after successful create, changed payload on retry, concurrent approval, revised CSV export and legitimate identical transactions.

## 9. Transfer tile order

1. Needs review: 75% to below 95%.
2. Needs review: below 75%.
3. Held for review.
4. Ready to Post: qualifying engine results at 95% or above.
5. Approved Only: local accountant approval.
6. Approved and Posted: verified QBO write completion, once implemented.

Previously recorded QBO evidence is now shown separately as **Already recorded — verify**, accessible in the status filter. It is not counted as an application posting. This change does not rewrite historical observations or perform QBO writes.

## 10. Implemented stage 1: read-only posting plans

Apply the additive migration with `python -m backend.manage migrate` before using the posting panel. Migration `0014_qbo_posting_plans` adds `qbo_posting_intents`, `qbo_posting_operations`, `qbo_posting_source_links` and `qbo_posting_attempts`. It preserves existing financial records. The attempts table is reserved for future execution; preparing a preview creates no write attempt or posted receipt.

The transfer review panel now includes **QuickBooks posting check**. Approve the selected pair, then choose **Check QBO posting plan**. The check uses the saved approval descriptions, not unsaved edits in the review form. A same-company Transfer has one memo: the preview shows the combined saved descriptions and blocks proposals exceeding this application's conservative 1,000-character memo preview limit. Different bank dates remain visible and block a create proposal until explicit date/treatment selection is implemented.

API:

```text
POST /api/qbo/posting-plans
{ "run_id": "...", "transaction_id": "...", "candidate_id": "...", "expected_version": 1 }

GET /api/qbo/posting-plans/{plan_id}
```

Reviewer, Manager and Developer roles can prepare plans; Viewer cannot. Existing customer/run/pending-company access rules apply to both endpoints. The POST requires a current local approval and rechecks bank ownership, currencies, active state, company periods, bank exceptions, confirmed QBO connections and explicit bank mappings. It queries all supported book entities using the existing paginated QBO client. Capped, failed or invalid reads produce a persisted blocked plan, never proof of absence. Registry, mapping, policy and approval changes detected after network reads invalidate the check.

The returned operations distinguish:

- `link-existing`: one same-company Transfer has the expected bank effects. It remains an **unconfirmed identity candidate**, not a verified link or app posting. An accountant must still distinguish legitimate identical transactions.
- `create-missing`: no potentially corresponding bank effect was found in the completed date-window reads and a supported same-date Transfer payload can be previewed. This remains a proposal, with `executable: false`.
- `blocked`: ambiguous entries, different coding, unknown currency, incomplete reads, differing bank dates, or unsupported treatment require attention. Intercompany plans check each connected company independently but require verified Due to / Due from QBO account IDs and balanced accounting before journals can be built. Grouped posting remains blocked.

The ledger scan covers both statement dates plus two calendar days on either side. It does not prove that an accounting entry could never have been recorded outside that window. This limitation, identity confirmation and execution-time fresh reads must be resolved before enabling writes.

Canonical local plan identity excludes matching run IDs and uses actual source membership plus realm/environment bindings. Unchanged observations share an intent across reruns. Preview revisions retain immutable operation snapshots and request IDs. They must never replace a submitted, uncertain or confirmed operation with a new request ID. Source reservations prevent competing started operations; replacing an untouched draft supersedes and audits the old draft.

**Identity limit:** current CSV source IDs contain export provenance and cannot reliably identify the same transaction in a revised export. The current implementation does not claim cross-export posting deduplication and does not authorize creates. Durable identity resolution, including genuinely identical transactions, remains a prerequisite for sandbox execution. Request IDs follow Intuit's documented per-company uniqueness and 50-character maximum: https://static.developer.intuit.com/output_html/qbo/docs/learn/learn-basic-field-definitions.html.

Preparing a plan adds a transaction timeline/audit event. Saved plan reads report changed approval versions as stale; previews remain historical checks, not continuously refreshed ledger state. Operational test-data resets are refused once posting plans exist, preserving duplicate-prevention history. No application database migration or QBO operation is run automatically by the posting panel.
