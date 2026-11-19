> Current passive-capture update: [Passive QBO response capture](PASSIVE_QBO_CAPTURE.md). User-armed DevTools response observation is now implemented behind a sandbox realm/bank configuration gate. It has not been tested against an actual sandbox session. Earlier mock-only scope below is historical.

> Updated browser milestone (19 November 2026): [Browser synchronization guide](EXTENSION_BROWSER_SYNC.md). Automatic local mock-page sync is now implemented; live QBO collection remains disabled. The fixture-only description below records the earlier milestone.

# QBO Pending Sync Bridge — fixture/import milestone

This extends the existing Transfer Desk application. **Live QBO capture is not enabled. QBO write-back is not implemented.** The Chrome extension reads only a JSON file explicitly selected by the user and sends validated, normalized fields to the local backend.

It has no QBO host permission, content script, browser-cookie permission, network interception, internal-endpoint replay or bank-login integration. Connecting this bridge does not connect to QuickBooks. The existing official Accounting API integration remains a separate, read-only source of recorded book entries.

## 1. What was implemented

| Component | Files | Behavior |
| --- | --- | --- |
| Chrome Manifest V3 extension | `extensions/qbo-pending-sync/` | Local URL allowlist, one-time pairing, signed-in user, scoped company/realm and bank selectors, JSON/optional account metadata pickers, explicit Sync Pending Transactions action, counts and coverage |
| Staging/authentication API | `backend/app/pending_sync.py` | Bounded validation, company/bank mapping, short-lived credentials, idempotent observations, capture status and matching adapter |
| Additive database migration | `backend/migrations/versions/0010_pending_bridge.py` | Four new tables; existing tables/rows are not replaced |
| Existing application UI | `frontend/src/PendingSyncPanel.jsx`, embedded in Import bank files | Mapping, pairing, coverage, observed recommendation filters, staged rows and matching-run navigation |
| Existing matching worker | `services/reconciliation.py` | Retains pending IDs and provenance in results; matcher implementation is unchanged by this milestone |

Original CSV/Excel imports, stored statement snapshots, existing runs/reviews and official QBO book-fetch workflows remain in place. Pending matching runs contain pending observations only, never an implicit mixture of pending rows, saved statements and book entries.

## 2. Windows CMD startup

Use **Command Prompt**, not PowerShell, for the commands in this section. Preserve your existing `.env` and encryption keys.

Backend, from the repository root:

```cmd
cd /d C:\Customer\REAL\QBO
.venv\Scripts\python.exe -m backend.manage migrate
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend, in a second CMD window:

```cmd
cd /d C:\Customer\REAL\QBO\frontend
npm run dev -- --port 5173 --strictPort
```

Open `http://127.0.0.1:5173`. Keep the backend URL/hostname consistent with the existing frontend configuration. MySQL must be running. Stop a process you started with Ctrl+C in its own terminal; do not stop unrelated services.

No new Node server or deployment runtime was added. The extension runs in Chrome and the backend remains Python. The existing React development/build toolchain still uses Node, as before; a built frontend can use your existing static-host deployment.

## 3. Load the Chrome extension

1. Open `chrome://extensions` and enable **Developer mode**.
2. Select **Load unpacked** and choose:

   `C:\Customer\REAL\QBO\extensions\qbo-pending-sync`

3. Pin **AccuVelocity Pending Import** to the toolbar and open it.
4. The popup prominently says **Fixture/import mode — live QBO capture disabled**.
5. Copy the extension origin displayed in the popup, such as `chrome-extension://<32-character-ID>`.
6. Add this non-secret setting to your existing `backend\.env`:

```dotenv
QBO_PENDING_EXTENSION_ORIGINS=chrome-extension://YOUR_ACTUAL_EXTENSION_ID
```

7. Restart the backend to load `.env`. The default blank setting deliberately disables extension exchange. Do not use a wildcard origin. Loading a different extension folder/profile may produce a different ID; register only the extension you reviewed.

The shipped endpoint allowlist and host permissions are limited to `http://127.0.0.1:8000` and `http://localhost:8000`. The popup rejects arbitrary URLs, embedded credentials, paths, queries and fragments. It does not infer or discover network endpoints.

## 4. Register the company and bank source

Sign in to Transfer Desk as **Manager or Developer**. In **Import bank files → Captured pending observations → Map pending bank**:

1. Use the header to select the correct local customer/company.
2. Select that company's registered, active Bank account.
3. Enter the expressly authorized company **realm ID** and its **QBO bank account ID**.
4. Confirm ownership and save.

The QBO account ID is not necessarily the bank's last four digits. Do not infer it from an account suffix. A previously configured company realm or OAuth connection must agree. A realm cannot be assigned to two local companies, and a local bank identity cannot be silently remapped after staging observations. Missing or conflicting mappings fail closed.

This mapping is stored separately from OAuth accounting-bank links. No Intuit credentials or tokens are needed for a user-supplied JSON import, and no OAuth connection is fabricated.

## 5. Pair and import

1. In the application, select **Pair Chrome extension**. Pairing is scoped to the mapped, authorized companies in the selected customer.
2. Paste the one-time code into the extension and select **Pair extension**.
3. The popup identifies the signed-in application user and role. Choose the company/realm and mapped bank.
4. Select an authorized pending-transactions JSON file. Optionally select the corresponding account metadata JSON.
5. Select **Sync Pending Transactions**.
6. Inspect inserted, unchanged, updated, rejected and ambiguous counts, observed/declared rows and completeness. Repeated clicks on the same selection retry the same batch.
7. Back in the application, select **Refresh pending imports**. Check the capture time and coverage.
8. Select **Find transfers from pending imports**. The existing worker/matcher runs and opens the existing Transfers review interface. A saved run can also be reopened from the pending panel.

Pairing codes expire after five minutes and can be exchanged once. Access expires within 30 minutes, is company-scoped, is stored only in Chrome's session storage and is tied to the original application session. Application sign-out, user suspension or a Viewer role prevents further access. **Disconnect** revokes that extension credential; no QBO connection is changed. Pair from the application again when access expires.

## 6. Accepted JSON contract

Only import an expressly authorized, sanitized file. No copied authenticated requests, headers, cookies, CSRF material or tokens. The provider rejects secret-like keys recursively before transmitting anything. The backend accepts only a bounded allowlist of normalized fields; unrelated source/browser fields are not stored.

Supported transaction envelope: a JSON object, optionally inside `data`, with `transactions` or `items`. Account/realm identifiers, if supplied in the source, must agree with the selection. Each row must have a distinct source ID; an absent ID is an error rather than a fabricated identity.

```json
{
  "realmId": "fixture-realm-a",
  "accountId": "567",
  "totalTransactionsCount": 559,
  "transactions": [
    {
      "id": "9448:ofx",
      "txnDate": "2026-06-10",
      "amount": "0.96",
      "currency": "USD",
      "origDescription": "SYNTHETIC interest example",
      "acceptType": "ADD",
      "categorySource": "Rule",
      "suggestionConfidence": "ReadyToGo",
      "assessmentStatus": "NEEDS_REVIEW"
    }
  ]
}
```

This example is **partial**, not a 559-row capture. Amounts are signed decimal values with at most two decimal places. Dates are validated ISO `YYYY-MM-DD`; negative means money out and positive means money in. Currency is never assumed. `capturedAt`, when supplied, must include a timezone and cannot be more than five minutes in the future. When absent, the extension records the local import time: **this is not a verified QBO feed-refresh or source-export timestamp**.

Accepted aliases are deliberately small: `pendingId`/`source_pending_id` for `id`, `date` for `txnDate`, `txnAmount` for `amount`, `description` for `origDescription`, and `bankAccountId` for `accountId`. Other formats fail validation; this milestone does not claim universal compatibility with undocumented QBO payload versions.

Optional row fields retained as observations: `olbTxnId`, `olbAccountId`, `displayDescription`, `acceptType`, `transferFlag`, `creditCardPayment`, `categoryId`, `ruleId`, `ruleName`, `categorySource`, `suggestionConfidence`, `txnPostStatus`, `assessmentStatus`, and `linkedTxns` IDs. OLB account identity is preserved separately from QBO bank identity. No field is interpreted as a posting instruction.

Optional account metadata envelope:

```json
{
  "realmId": "fixture-realm-a",
  "accounts": [
    {"id": "564", "numTxnToReview": 434},
    {"id": "567", "numTxnToReview": 559}
  ]
}
```

Only the selected account's metadata is used. Account 564's count never becomes account 567's count. Metadata must identify the selected bank exactly once. The transactions envelope's declared total takes priority when present.

## 7. Safe synthetic verification

Bundled files under `extensions\qbo-pending-sync\fixtures` are clearly synthetic, inert test inputs. They are not automatically inserted into the application or mixed with your real companies.

Use a disposable test database or a separate **Fixture QA** customer with two clearly marked test companies. Do not attach synthetic realms to real companies:

| Test company | Local bank suffix | Fixture realm | QBO bank ID |
| --- | --- | --- | --- |
| Fixture A | 5354 | fixture-realm-a | 567 |
| Fixture B | 0143 | fixture-realm-b | 567 |

- Import `partial-559-three-items.json` for Fixture A: three inserted, 3/559, incomplete. Repeat: unchanged, no duplicate staged observations. Optional `account-metadata.json` also contains bank 564 to exercise account isolation.
- Select `transfer-a.json` for Fixture A and `transfer-b.json` for Fixture B. These are opposite synthetic 15,000 movements with reciprocal bank references in different realms sharing QBO bank ID 567.
- Run pending matching for Fixture A. Transfers must show a proposed intercompany candidate, never a posted ledger entry. Existing review actions remain local application decisions.
- Close/reopen the extension and use Check connection; pairing lasts only within its session/time limit. Sign out of the app and verify extension access fails.
- Check keyboard Tab/Enter/Escape and arrow-key operation of the popup's custom selectors. For manual visual verification, the popup must show the mode warning, paired user, selected realm/bank, file selection, and a readable incomplete/complete result.

An automated Chrome check is provided in `frontend/pending-extension-browser-check.cjs`. It requires a fresh disposable backend on 8001, Vite on 5174, an isolated Chrome debugging profile and a test-only extension copy explicitly configured for 8001. It refuses an already initialized database. Its captured popup screenshot is stored under ignored `backend/data/pending-extension-browser-result/`, not uploaded anywhere.

## 8. Completeness, identity and matching rules

- Identity is a case-sensitive hash of **realm + QBO bank ID + pending source ID**. IDs are user-observed identifiers whose upstream stability is unverified; they are not official accounting entity IDs.
- Repeating a batch returns unchanged counts. Reusing its ID for different content is rejected. New batches update changed observations and preserve previous values through batch/audit records. Concurrent imports serialize to prevent duplicate insertion.
- Two same-day, same-amount, same-description rows with different IDs remain separate. The existing engine's ambiguity/duplicate protections apply; they are not automatically merged or deleted.
- Complete means the **user-supplied declared coverage** agrees with actual distinct supplied rows, starts at offset zero, has no `hasMore` flag and no declared pagination gaps. It is not independent proof of QBO completeness.
- Missing capture means **Unknown / Not synced**, never zero. A complete valid source reporting total zero can display zero supplied rows. Previously retained observations are not marked posted, excluded or deleted.
- Capture age over 24 hours is marked stale and excluded from new pending matching. A late older capture cannot overwrite a newer observation. Capture time remains user-supplied/import-time evidence, not bank-feed verification.
- Matching uses each bank's latest reported capture only. Historical observations remain auditable but do not leak into a newer zero/partial capture's current candidate set. Partial valid captures may produce candidates only from the actual rows supplied; missing counterparts remain missing.
- The adapter creates a deterministic raw-input snapshot using the existing import/blob/run infrastructure. Repeating semantically unchanged inputs reuses the queued/completed run instead of creating duplicate candidate/review sets. Changed observations can produce a new historical run; prior approvals are not copied silently.
- No currency conversion, inferred bank ownership, automatic posting or interpretation of `ADD`, `Rule`, `ReadyToGo` or `NEEDS_REVIEW` as a ledger confirmation.
- Existing company period controls, bank pause controls, exception rules, review version checks and conflict checks remain active.

## 9. API and local storage

All routes use `/api/qbo/pending-observations`:

| Method / suffix | Access / purpose |
| --- | --- |
| POST `/mapping` | Cookie-authenticated Manager/Developer; explicit immutable realm/bank binding |
| POST `/pair` | Signed-in Reviewer/Manager/Developer; five-minute company-scoped pairing code |
| POST `/exchange` | Registered extension origin plus one-use code; session-bound 30-minute bearer |
| POST `/disconnect` | Revoke that paired bearer |
| GET `/status` | Authenticated, company-scoped coverage, limited row preview, observed type counts and run link |
| POST `/import` | Authorized Reviewer+; normalized JSON only, maximum 1 MB / 2,000 rows |
| POST `/match` | Authorized Reviewer+; existing period gates and matching queue |

Normalized import fields: `batch_id`, timezone-qualified `captured_at`, fixed `capture_method=USER_SUPPLIED_QBO_JSON`, `company_id`, `realm_id`, `qbo_bank_account_id`, `source_file_digest`, `declared_total` (nullable), `observed_item_count`, `page_start`, `has_more`, `pagination_gaps`, and `rows`.

New tables: `pending_bank_mappings`, `pending_bridge_tokens` (credential hashes only), `pending_observation_batches` (safe normalized batch history), `pending_observations` (current observation plus first/last seen). Original fixture JSON is not retained wholesale. QBO OAuth/accounting tables are not repurposed. Matching uses the existing `imports`, `uploaded_files`, `runs`, `transaction_observations`, `match_candidates`, reviews and audit tables.

Team assignments are enforced on these new bridge routes and on pending-source run/import/export access. A paired credential cannot authenticate legacy unrelated APIs. Existing workspace-wide CSV/bookkeeping access policy is otherwise unchanged; this addition does not claim to redesign the application into a multi-tenant SaaS.

Secrets and authentication headers are not recorded. Pending validation responses omit rejected input values. Body size is checked before JSON decoding, including chunked bodies. Extension-origin CORS is scoped to this bridge; the regular application-origin policy remains intact.

## 10. LAN deployment and future live access

For an approved LAN deployment, terminate **HTTPS** at your existing trusted local proxy, use trusted certificates, and retain normal application authentication. Explicitly add the exact HTTPS backend origin to `config.mjs` and its exact host permission to `manifest.json`, reload the extension, register its actual extension origin on the backend, and restart. Do not use public forwarding services or wildcard hosts. Plain HTTP LAN URLs are rejected by the extension.

`PendingObservationProvider` defines `get_company_accounts()` and `collect_pending()`. Only `FixtureProvider` exists. `createProvider('live')` throws an explicit disabled error.

Before any future live adapter: obtain clear owner authorization and review the permitted collection mechanism, data minimization, company identity, permissions, pagination, rate limits, authentication boundaries and QBO terms. This implementation contains no private-network-response capture or replay mechanism waiting to be switched on. Intuit login or DevTools visibility is not treated as permission.

Known limits: manual file selection, supported JSON envelope only, 1 MB/2,000 rows per batch, no page-merging wizard, fixed 24-hour capture-age policy, row preview limited to 100 per mapped bank, no automatic source deletion or guaranteed cross-source economic deduplication. All QBO mutations remain outside this milestone.

## 11. Verification commands

```cmd
cd /d C:\Customer\REAL\QBO
.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend
npm test
npm run build
```

The initial implementation passed 102 backend tests (one opt-in MySQL test skipped), 43 frontend tests and the production build. A separate disposable MySQL test applied all migrations through 0010 and verified observation staging, cross-company matching, persisted pending provenance and run idempotency. No production QBO access was used.

The unpacked Manifest V3 extension also passed an actual isolated Chrome check: pairing, company/bank selection, file import, 3/559 incomplete coverage, duplicate retry, two-realm 15,000 candidate, existing Transfers display and server-side credential disconnect. A test-only copy used the explicitly allowlisted QA port 8001; the shipped extension retains its localhost:8000 defaults. The additive migration was applied to the existing application MySQL schema after disposable testing; existing company, bank, import, run and review counts were preserved, and no synthetic pending data was seeded there.
