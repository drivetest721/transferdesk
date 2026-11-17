# Project Understanding — Transfer Desk

**Review date:** 17 November 2026  
**Scope:** concise technical and functional review of the current repository against the supplied brief. Application code, dependencies, databases and QBO records were not changed for this review. No credentials were inspected or reproduced. Only this document was created.

**Evidence labels:** **IMPLEMENTED** = present in the inspected code; **TEST COVERAGE** = relevant automated tests exist, not a claim that they were executed for this review; **UNTESTED LIVE** = real-company operation has not been established; **NOT IMPLEMENTED** = no implementation identified in the reviewed application; **BLOCKED** = unavailable through the standard QBO Accounting API. Earlier session test results are historical evidence, not a new production certification.

## 1. Executive Summary

Transfer Desk is a **raw-file transfer matching and accountant-review application**, with a newer, separate **read-only QBO recorded-transaction integration**.

- Raw CSV/Excel files can be validated, matched across registered banks/companies, reviewed and exported to Excel.
- The QBO integration implements company authorization, identity confirmation, bank mapping, token refresh and reads of selected accounting entities. **Successful access to the user's real QBO companies remains UNTESTED LIVE.**
- Pending **Bank Transactions → For review** rows, QBO bank-rule recommendations and native Add/Match actions are **not available through this Accounting API integration**.
- Accounting-entry previews and saved reviews **do not post anything to QBO**.
- End-to-end automated intercompany balance reconciliation is **not implemented**. Matching two bank legs is only one part of reconciliation.

The sensible next milestone is a small, verified live read against one company and bank, while retaining raw exports as the current source of unresolved bank movements.

## 2. Business Objective

For approximately four or five companies, reduce accountants' repeated company switching and manual searches for corresponding transfers. The repository includes NGASW, Augusta, Anderson and JSB aliases and historical pilot materials.

For an A-to-B payment of 15,000, the tool should identify A's withdrawal and B's receipt, verify the banks, dates, amount and currency, suggest the appropriate accounting treatment, and record an accountant's decision. It must distinguish **same-company interbank transfers** from **transactions between separate legal entities**.

An amount match is not sufficient evidence of a loan, reimbursement, contribution or due-to/from balance.

## 3. Existing Technical Architecture

### Main application and important files

| Component | Technology / entry point | Responsibility |
|---|---|---|
| Frontend | React 19, JavaScript/JSX, CSS, Vite; `frontend/src/main.jsx` | Application shell, company context, navigation and review UI |
| Frontend API access | `frontend/src/api.js` | Cookie-authenticated requests and Excel downloads |
| Backend | Python, FastAPI, Uvicorn; `backend/app/main.py::create_app()` | Authentication-protected routes, uploads and service lifecycle |
| Matching engine | `backend/app/engine/runner.py::ReconciliationEngine` | Shared load → match → result workflow |
| Database | MySQL, SQLAlchemy; `backend/app/database.py`, `storage.py` | Registry, files, runs, reviews, preferences, QBO staging and logs |
| Schema management | Alembic; `backend/migrations/versions/`, `backend/manage.py` | Versioned migrations; QBO tables introduced in `0009_qbo_connections.py` |
| Matching worker | `backend/app/worker.py::work()` | Persistent run queue, restart recovery and notification delivery |
| QBO REST client | `backend/app/qbo_client.py` | OAuth exchange/refresh and fixed-host accounting reads via HTTPX |
| Notebook | `notebooks/` | Explanatory/reproducible workflow using the shared engine |
| Older prototypes | `excel_pilot/`, `qbo_sprint1/`, reference HTML files | Historical pilots/reference material, not the current React application |

### Communication

```text
React → authenticated FastAPI → MySQL
                    ├→ validated file inputs → queued worker → matching engine → results/reviews/Excel
                    ├→ Intuit OAuth + Accounting API → separate QBO fetch snapshots
                    └→ audit events → notification outbox → SMTP worker
```

MySQL is the application database; SQLite is also used by isolated tests and the older prototype. The worker uses file/database locks to avoid competing consumers. QBO fetches are currently **user-triggered synchronous reads**, not worker jobs or streaming subscriptions. No QBO webhook/CDC scheduler was identified in the current integration.

Documented startup uses local Uvicorn and Vite processes. Production hosting, reverse-proxy configuration, managed backups and deployed TLS/database controls are **UNKNOWN**, not established by local startup instructions.

## 4. Current QBO Integration

**Implementation:** `qbo_routes.py`, `qbo_client.py`, `qbo_normalize.py`. Direct REST requests are used; no Intuit SDK is required by this implementation.

1. `authorize()` creates a one-time OAuth state bound to the local company, Manager/session and environment.
2. The user authorizes through Intuit in a browser popup.
3. `callback()` exchanges the code, retrieves CompanyInfo and stores encrypted tokens in an **awaiting-confirmation** connection.
4. `confirm()` requires explicit confirmation of the returned company/realm.
5. `discover()` reads QBO Bank accounts; `map_bank()` saves an explicit association to a local bank.
6. `fetch()` queries supported entities and stages bank-side accounting legs.
7. `access_token()` refreshes tokens on demand, serializes refresh through a database lock and stores the replacement token response. `get()` retries a 401 once after refresh.
8. `disconnect()` calls Intuit's token-revocation endpoint and removes local token material/mappings. This is an authorization operation, **not a QBO accounting write**.

### Local application endpoints

Under `/api/qbo/companies/{company_id}`:

| Endpoint | Purpose |
|---|---|
| `GET /` | Setup readiness, connection, mappings and recent fetch history |
| `POST /authorize` | Start user authorization |
| `POST /confirm` | Confirm returned company identity |
| `POST /banks` | Read QBO Bank-account records |
| `POST /bank-mapping` | Save a local mapping |
| `POST /fetch` | Read supported booked transactions and save a local snapshot |
| `GET /fetches/{fetch_id}` | View a saved snapshot belonging to that company |
| `POST /disconnect` | Revoke authorization and remove local connection data |

The callback is `GET /api/qbo/callback`. The local POST endpoints do not imply that the application creates QBO ledger entries.

The live setup procedure is documented separately in [QBO_LIVE_CONNECTION_GUIDE.md](QBO_LIVE_CONNECTION_GUIDE.md). Readiness of today's credentials, production app approval and actual authorization are **UNKNOWN in this documentation-only review**.

## 5. Multi-Company Support

**IMPLEMENTED:** local customer/company/bank registry, header context, per-company connections and realm IDs, explicit bank mappings and separate snapshots.

Each company must authorize its own realm. One QBO login's company-switching menu does not authorize every company automatically. The application switches its own selected company and uses that company's saved connection; it does not operate QBO's company-switching UI.

`qbo_connections` permits one connection per local company and uniquely associates `(environment, realm_id)`. `registry.prepare_manifest()` rejects imports spanning different customers. QBO mapping validates the local company's bank ownership.

**Important limit:** user roles apply across the workspace. Company assignments are not enforced as company-specific access restrictions. This is not yet a customer-isolated SaaS permission model.

## 6. Banking Transaction Access

### Available sources

| Source | Status | Evidence / storage |
|---|---|---|
| Recorded QBO book entries | IMPLEMENTED; TEST COVERAGE; UNTESTED LIVE | `qbo_routes.fetch()`, `qbo_client.query_all()`, `qbo_normalize.bank_legs()`; `qbo_fetches` |
| Native pending For review queue | BLOCKED through standard Accounting API | No pending-feed client/entity/ingestion path |
| Uploaded raw CSV/XLSX/XLS | IMPLEMENTED; TEST COVERAGE | `main.upload()`, `services/imports.validate_batch()`, `LoadersMixin.load_transactions()`; `imports`, `uploaded_files`, observations |
| PDF statements / arbitrary statement extraction | NOT IMPLEMENTED in current upload flow | Parser expects structured raw transaction rows, not PDF/OCR |
| Direct bank/aggregator integration | NOT IMPLEMENTED | No active bank connector identified |
| Authorized QBO Banking browser extraction | NOT IMPLEMENTED | Existing browser scripts test this app, not QBO |

The public upload API accepts **raw files only**, one file per registered bank per check. CSV and Excel templates are available through `import_templates.py`. Internal notebook/engine inputs still support categorized and COA evidence; that is distinct from the current raw-only web upload contract.

### Fields and provenance

- **Raw inputs:** date, description, signed Amount or Spent/Received, registered company/bank, optional currency; file hash, sheet, row and direction/ownership provenance. Source Account values are checked against the selected bank when present.
- **QBO accounts:** ID, name/qualified name, Bank type/subtype, active flag, chart number, currency, book balance and metadata. Only Bank accounts are queried; this is **not a full COA retrieval feature**. `AcctNum` is not a verified real bank number.
- **QBO transactions:** Transfer, Purchase, Deposit, JournalEntry, Payment, BillPayment, SalesReceipt and RefundReceipt. Extracted fields include realm/environment, entity/transaction/leg/account IDs, date, signed amount, entity currency, memo/line description, document number, SyncToken and metadata. Original entity JSON is retained in staging, not exposed in the main result response.
- Each QBO leg is labelled `source=qbo_accounting_api`, `book_status=already_recorded`, `feed_origin=unknown`, `bank_rule_origin=not_exposed`. QBO memos are **not guaranteed original bank text**.

### Specific banking capabilities

| Requested detail | Current position |
|---|---|
| Dates, withdrawals/deposits, source bank | Available from valid files; implemented for supported QBO book legs, live verification required |
| Original bank description | Available if supplied by the file; not guaranteed by QBO book fields |
| Transaction references | QBO IDs/document numbers retained; description bank-reference parsing is format-specific, not a universal reference matcher |
| Pending queue status, suggested categories/matches, bank-rule recommendations | BLOCKED / not exposed by this Accounting API path |
| Existing category/coding | Some historical coding is parsed from reference inputs; fetched entities retain original accounting fields, but complete normalized category comparison is PARTIALLY IMPLEMENTED |
| Whether a bank rule or human created an entry | UNKNOWN; cannot be inferred from a saved category |

Intuit confirms that fetching pending feed items and native accept/match/categorize actions are outside the Accounting API: [Developer Support clarification](https://help.developer.intuit.com/s/question/0D5TR00001a1LyM0AU/can-you-confirm-the-supported-api-to-fetch-and-post-banking-for-review-pending-bank-feed-transactions-our-automation-pulls-gl-posted-txns-then-needs-to-acceptmatchcategorize-pending-feed-items-and-create-posted-expensetransferdeposit-records).

**Fetch limits:** up to 93 inclusive calendar days, 20 selected banks, 500 records per query page, 5,000 entity records across supported types and 10,000 extracted bank legs. Failed reads do not publish partial successful rows. These are coverage-limited snapshots, not a complete bank register or continuously synchronized transaction warehouse.

### Browser automation finding

`frontend/admin-browser-check.cjs`, `admin-details-browser-check.cjs` and `controls-browser-check.cjs` use Chrome DevTools Protocol for application QA. Additional local QA helpers exist under ignored test-data directories. No production Playwright/Selenium/extension workflow for QBO Banking authentication, company switching, scraping, category selection or submission was identified. Reference HTML mockups do not implement those actions.

## 7. Existing Intercompany Logic

`ReconciliationEngine.load().match().result()` combines `loaders.py`, `references.py`, `matching.py`, `scoring.py` and `validation.py`.

- Candidate amounts must be exact opposites in integer cents; dates must be within **±2 calendar days**.
- Interbank candidates concern different banks in the focus company; intercompany candidates concern another company.
- Conflicting declared currencies or description bank references reject a candidate. Missing currency remains an explicit uncertainty.
- `bank_transfer_references()` recognizes supported transfer/checking/savings masked-account patterns. It does not interpret every possible bank narration or arbitrary transaction reference.
- `pair_priority()` and historical evidence help rank candidates. Unique mutual best candidates and bank-identity checks matter; an account hint alone does not fabricate a missing counterpart.
- Confidence is an evidence score, **not a probability or 100% accuracy guarantee**. `pair_confidence()` caps ambiguous, duplicate, weak-ownership and reference-poor results. Colour bands are above 85 green, below 50 red, otherwise yellow.
- Duplicate observations are flagged; bank legs are reserved against incompatible pairs during review. Unclassified and missing-counterpart records are retained rather than forced into a match.
- `save_review()` supports Reviewed, Held for review and Candidate rejected, with version checks, audit history, period controls and bank-pair exceptions.

**Ordering nuance:** `match()` constructs interbank candidates before intercompany candidates, but invokes both stages with empty human decisions. This is not evidence that every interbank transaction has been finally approved/eliminated before intercompany analysis. Review/reservation behaviour must remain covered by cross-stage conflict tests.

**Not implemented:** general partial-payment matching, one-to-many/many-to-one allocation, fee-adjusted amount tolerances and FX conversion matching. Exact-opposite rules will leave these cases unresolved. Stable identity and review protection are strongest within a run; global cross-import duplicate suppression is not an implemented posting guarantee.

## 8. Accounting Mapping

Two different mappings exist:

1. **Bank mapping:** QBO Account ID → registered local bank, stored in `qbo_bank_links` and validated against company/activity/currency.
2. **Intercompany account labels:** generated company pairs with `account_a` / `account_b`, stored under `workspace_preferences` key `intercompany_accounts`; see `preferences.get_mappings()` / `set_mappings()`.

`frontend/src/accountingEntry.js::accountingEntry()` builds a **preview**: two bank lines for an interbank transfer, or bank plus intercompany clearing lines in each company. Amounts balance within each company; missing mappings and conflicting currencies produce warnings or prevent a preview.

Due To/From, receivable/payable or loan names can be entered as labels, but they are **not validated QBO ledger Account IDs/types**. There is no transaction-purpose engine selecting loans, reimbursements, capital contributions or equity treatment. A single pair of labels is not a full directional/purpose-specific accounting policy.

**Risk:** a technically balanced preview can still use the wrong accounting treatment. Before posting is introduced, each side needs accountant-approved purpose, account type, currency and QBO ID validation. UI preview arithmetic is not a server-side posting validator.

## 9. QBO Write-Back Capabilities

**NOT IMPLEMENTED:** create/update Expense/Purchase, Deposit, Transfer, JournalEntry or other QBO ledger records. No live posting approval, ledger-write payload builder, posting queue or write retry/idempotency mechanism was identified.

The HTTPX POST in `qbo_client.oauth_request()` handles OAuth token exchange/refresh/revocation only. The accounting transport is `api_get()`. Local review POSTs save application records, not QBO entries. The engine explicitly returns `postingApproved=False` and zero posting approvals.

Consequently, there is no safe basis to enable an “Approve and post” action yet. Future writes must distinguish:

- **Creating an accounting record** through an entity endpoint.
- **Accepting/matching a pending feed item** in the native Banking workflow, which is a separate unsupported API action.

Writing an entry already present in QBO can duplicate it; an accountant subsequently accepting the feed can introduce another duplicate. Future safeguards must include read-before-write checks, persistent operation identity, per-company results and recovery when only one company's entry succeeds.

## 10. Database Architecture

`backend/app/database.py` is the principal relational schema. `Storage` wraps transactions; production changes use Alembic.

| Table group | Purpose / relationships |
|---|---|
| `customers`, `companies`, `bank_accounts` | Customer → companies → registered banks |
| `users`, `sessions` | Workspace role/user data and hashed session tokens |
| `qbo_connections`, `qbo_oauth_states` | Company authorization, encrypted token bundle, realm/environment, short-lived session-bound state |
| `qbo_bank_links` | Company/QBO account → local bank association |
| `qbo_fetches` | Company/realm/environment fetch history and JSON snapshot; booked legs are not automatically raw observations |
| `imports`, `uploaded_files` | Import manifests, uploaded bytes, file identity and metadata |
| `runs`, `transaction_observations`, `match_candidates` | Queued matching jobs, normalized inputs and candidate results |
| `reviews`, `review_history` | Current per-run decision and decision history |
| `workspace_preferences`, `user_preferences` | Intercompany labels, matching policy, exceptions, period permissions and personal settings |
| `audit_events`, `request_logs` | Business changes/actors and request outcome/timing |
| `notification_rules`, `notification_outbox`, `notification_reads` | Event rules, delivery attempts and user read/archive state |
| `application_state` | Shared state/version and administration locking |

**Missing for the target:** normalized incremental QBO entity store/tombstones, reliable pending-source records, typed account-purpose mappings, cross-run economic-event identity, approval-to-post operations, per-company posting attempts/receipts, durable retry/recovery state and intercompany balance snapshots/settlement allocations. Some may extend existing tables rather than require a replacement architecture.

## 11. Frontend Workflow

| Screen | Current behaviour |
|---|---|
| Dashboard — `Dashboard.jsx` | Processing/review KPIs, bank/month charts and explicitly estimated time savings; demo and real results distinguished |
| Import — `ImportPanel.jsx` | Select registered bank, add one raw file per bank, view size/type/validated rows, run matching; sample/templates in a popup |
| Fetch from QBO — `QboFetchPage.jsx` | Real setup status, authorization, company confirmation, bank mapping, dates, fetched book entries and history |
| Transfers — `main.jsx`, `TransferBankEntries.jsx` | Interbank/intercompany results, Money out/in, candidate comparison, collapsible evidence, accounting preview and review decisions |
| Transaction log — `ActivityLog.jsx` | Actor/time/action and transfer/change history, with detail popups |
| Settings — `SettingsPages.jsx` and related panels | Profile, companies/banks, roles/team, account labels, preferences, notifications, audit and Developer request logs |
| Notifications | Bell preview, inbox, read/unread/archive, HTML reader and previous/next navigation |

The existing file workflow is **registry → raw upload/validation → queued matching → accountant review → Excel export**. The live-read workflow is **authorize each company → confirm realm → map banks → fetch booked snapshots**. There is no automatic bridge that reclassifies fetched book records as unresolved raw bank movements.

There is no independent general-purpose categorization engine, completed bank-reconciliation module or QBO posting queue. Table searching/filtering/sorting, serial numbers, keyboard help and weekday/AM-PM formatting are shared UI capabilities.

## 12. Security Assessment

**Implemented controls:** PBKDF2 password hashes, HttpOnly session cookies, conditional Secure cookies on HTTPS, SameSite=Lax for OAuth callback compatibility, server-side role checks, OAuth state expiry/session binding, encrypted OAuth tokens and bank numbers, realm uniqueness, active/company mapping checks, transaction locks, filtered audit payloads and callback query removal from application access logging. Uploads have type/size/structure checks and fail-closed Microsoft Defender scanning.

**Limits and risks to resolve before wider deployment:**

- Role-based workspace access is not per-customer/per-company authorization. Assignments are responsibility metadata, not isolation boundaries.
- Intuit Accounting scope is broader than the read-only behaviour implemented here; future code must not silently introduce writes.
- Raw financial data, original QBO payloads and uploaded contents are retained locally/in MySQL. Token encryption does not establish whole-database/backup encryption, retention controls or restricted DB privileges.
- Local audit history is useful evidence, not proof of an externally immutable audit system. Reverse proxies must also redact OAuth callback query strings.
- Deployed HTTPS, backup restoration, key rotation, monitoring, account recovery and production credential readiness are UNKNOWN.
- Automated tests often replace the scanner or Intuit responses. They do not establish current antivirus health, real feed availability or production QBO correctness.

Evidence: `auth.py`, `auth_routes.py`, `permissions.py`, `http_logging.py`, `audit.py`, `bank_security.py`, `upload_security.py`, `qbo_client.py` and `qbo_routes.py`.

## 13. Current Functionality Matrix

| Feature | Current status | Key evidence | Limit / recommended next step |
|---|---|---|---|
| QBO authentication | IMPLEMENTED; test coverage; UNTESTED LIVE | `qbo_routes.authorize/callback/confirm`, `test_qbo_live.py` | Complete a real-company authorization |
| Multiple connections | IMPLEMENTED; UNTESTED LIVE across real companies | `qbo_connections`, realm uniqueness | Authorize/verify each realm separately |
| Company switching | IMPLEMENTED locally | `workspace.jsx`, `navigation.js` | Not native QBO UI switching |
| Bank accounts | IMPLEMENTED; test coverage; UNTESTED LIVE | `discover`, `map_bank` | Manually verify first bank mapping |
| Full chart of accounts | PARTIALLY IMPLEMENTED | Account query restricted to Bank; engine COA reference support | Fetch/validate required ledger accounts by ID |
| Pending bank feed | BLOCKED through standard API | No supported connector; Intuit clarification above | Choose authorized raw-export/direct-bank source |
| Accounting reads | IMPLEMENTED for eight entities; UNTESTED LIVE | `fetch`, `bank_legs` | Reconcile coverage against QBO reports |
| Intercompany matching | IMPLEMENTED; test coverage | Engine matching/references/scoring | Add edge-case datasets and live-source provenance |
| Categorization suggestions | PARTIALLY IMPLEMENTED | Pair labels and accounting preview | Add typed purpose/account validation |
| QBO bank rules | BLOCKED through this API path | No rule reader or native review API | Keep rule provenance unknown |
| Account mapping | IMPLEMENTED for banks/labels; incomplete for posting | `qbo_bank_links`, `preferences.py` | Persist verified ledger IDs/types |
| Review/approval | IMPLEMENTED locally; test coverage | `save_review`, periods/exceptions | Not a posting authorization workflow |
| Posting | NOT IMPLEMENTED | No accounting-write client/queue | Design only after source and duplicate controls |
| Duplicate prevention | PARTIALLY IMPLEMENTED | Raw identities, reservations, QBO leg hashes | Add cross-run/economic-event/write idempotency |
| Intercompany reconciliation | NOT IMPLEMENTED end to end | Bank matching and exception rules only | Compare due-to/from balances and settlements |
| Dashboard/reporting | IMPLEMENTED; frontend test coverage | Dashboard metrics/charts, Excel output | Not a consolidated QBO balance report |

Relevant tests include `backend/tests/test_engine.py`, `test_api.py`, `test_qbo_live.py`, `test_raw_bank_imports.py`, `test_roles.py`, `test_periods_actions_inbox.py`, and frontend accounting/metrics/navigation tests. Tests were **not rerun** for this report.

## 14. Gaps and Limitations

1. The target's pending bank-feed acquisition is not solved by the new QBO connection.
2. Actual production authorization, entity coverage and bank mapping still require live acceptance evidence.
3. Raw and QBO-booked paths are intentionally separate; no unified provenance-aware matching ingestion exists yet.
4. Description parsing, cross-run duplicates, fee/split payments and FX require further work.
5. Account-label previews are not a reliable accounting-purpose or posting model.
6. No QBO ledger writes, two-company recovery or intercompany balance reconciliation are implemented.
7. Some older documentation is stale: root `README.md` still describes categorized/COA web uploads and a combined upload/run flow, while current `schemas.py` and `ImportPanel.jsx` implement raw-only upload followed by a separate check. Historical prototype documentation must not override active code.
8. `preferences.get_policy()` still exposes a fixed `qbo_connected=False`; it is not authoritative live-connection status. The QBO connection endpoint is the source of truth.

## 15. Proposed Target Architecture and Workflow Assessment

**Recommendation, not an implementation change:** extend the current registry, engine, reviews, worker and database rather than replace them. Keep two provenance-tagged sources: authorized unresolved bank movements and QBO existing-book evidence. Add persistent economic-event identity and typed mappings before any posting service. Add balance reconciliation after write receipts/read-back are reliable.

| Target step | Assessment |
|---|---|
| 1. Connect all companies | Code exists; each real realm needs authorization/verification |
| 2. Retrieve pending For review items | BLOCKED through Accounting API; no alternative QBO Banking automation implemented |
| 3. Centralize pending visibility | Raw multi-company batches exist; continuous pending-source aggregation is missing |
| 4. Match withdrawals/deposits | Existing exact-opposite/±2-day engine is reusable; split/fee/FX cases missing |
| 5. Select Due To/From accounts | Labels exist; ledger IDs, direction and business-purpose policy missing |
| 6. Present suggestions | IMPLEMENTED for matching runs |
| 7. Approve/reject | IMPLEMENTED locally; not QBO posting approval |
| 8. Write both companies' entries | NOT IMPLEMENTED; requires idempotency and partial-success recovery |
| 9. Verify resulting QBO records | Read plumbing exists; posting-linked read-back verification missing |
| 10. Reconcile balances/exceptions | Bank-pair exceptions exist; balance/settlement reconciliation missing |

Current authorized alternative input is **user-provided structured bank exports**. No direct bank connector or authorized native Banking-screen automation is present.

## 16. Implementation Roadmap — Not Executed

| Phase | Required work / likely files | Dependency and main risk | Required verification |
|---|---|---|---|
| 1. Stabilize live reads | `qbo_client.py`, `qbo_routes.py`, `QboFetchPage.jsx` | Production app/consent; wrong realm or incomplete entity coverage | One bank/date range, pagination, refresh/revoke, report comparison |
| 2. Establish pending source | Extend import services or add an authorized bank connector | Source access and provenance; do not equate book records with feed rows | Original text, signs, IDs, duplicates, missing/corrected records |
| 3. Centralize banking visibility | `database.py`, source services, dashboard/transaction views | Stable bank identity and incremental sync; cross-company leakage | Scope, freshness, deletion/update handling and count reconciliation |
| 4. Improve matching | Engine `matching.py`, `references.py`, `scoring.py` | Trusted inputs; false matches in repeated/split/fee/FX cases | Labelled representative datasets and reservation/regression tests |
| 5. Strengthen mapping/approvals | `preferences.py`, accounting preview, review service, new ledger-ID model | Accountant-approved purposes; balanced but wrong entries | Account types/currencies, directional policy, stale edits and role checks |
| 6. Safe QBO write-back | Separate posting service, durable operations/attempts, worker and migrations | Explicit approval, existing-book checks; one company succeeds while another fails | Sandbox first, timeouts/retries, duplicates, reversal policy and read-back |
| 7. Reconcile intercompany balances | Balance/settlement storage, reports and exception dashboard | Verified ledger account IDs and posting evidence | Opening/activity/closing tie-outs, timing differences and sign conventions |

## 17. Open Questions Requiring Clarification

1. Is the immediate priority unresolved bank-feed matching, or analysis of transactions already recorded in QBO?
2. Which real company/bank/date range is approved for the first read-only acceptance check? Is the production developer app enabled?
3. If pending Banking rows are essential, will accountants supply exports, or is a separately authorized direct-bank provider acceptable?
4. Which exact QBO ledger accounts represent each company's due-to/from, loans, reimbursements and capital activity? Who approves the policy?
5. Must users be restricted to particular customers/companies, rather than current workspace-wide roles?
6. How should fees, partial payments, combined receipts, FX, duplicates and reversals be handled?
7. Does “approved” mean reviewed in this tool, authorized to post, or successfully recorded in both companies? These need distinct states.
8. Before write-back, what is the permitted recovery process when only one company's entry succeeds?
9. What retention, backup, encryption, deployment and reconciliation-frequency requirements apply?

**Conclusion:** the repository provides a useful matching/review foundation and read-only QBO integration plumbing. The critical missing link is an authorized source of unresolved bank movements; a QBO accounting read alone cannot supply the native For review workflow. Stabilize that source and validated account mappings before introducing posting automation.
