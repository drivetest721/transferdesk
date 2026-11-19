> Current passive-capture update: [Passive QBO response capture](PASSIVE_QBO_CAPTURE.md). User-armed DevTools response observation is now implemented behind a sandbox realm/bank configuration gate. It has not been tested against an actual sandbox session. Earlier mock-only scope below is historical.

# AccuVelocity browser synchronization

## 1. What this release does

The existing extension now supports automatic synchronization from an explicitly labelled **local mock Banking page**. It also retains user-selected JSON import. Both feed the existing pending staging API, database and matching worker.

**It does not collect live QBO banking rows. OAuth connection does not activate a browser collector. No QBO write-back is implemented.** On a real QBO Banking tab, the status is **LIVE COLLECTION NOT AUTHORIZED**.

## 2. Implementation status

| Status | Functionality |
|---|---|
| IMPLEMENTED AND TESTED | Provider normalization, exact realm/bank lookup, complete/partial states, retry-safe batches, observation updates, duplicate prevention, matching adapter, existing CSV/OAuth regressions |
| IMPLEMENTED AND TESTED | Local mock page loading, refresh, company/bank switches, changed suggestions, pagination, missing/duplicate observations and simulated failure controls |
| IMPLEMENTED AND TESTED | Manifest V3 background coordinator, local mock content script, popup status, automatic/mock opt-in and manual Sync Now |
| IMPLEMENTED BUT UNTESTED | Deployment to a particular HTTPS LAN hostname; its TLS, host allowlist and extension permission must be configured and verified for that host |
| BLOCKED PENDING AUTHORIZATION | A real QBO pending-feed acquisition mechanism and its technical/access review |
| NOT IMPLEMENTED | Live collection adapter, automatic real-QBO company/bank identification, real-QBO pagination collection, QBO write-back |

Automated mock tests cannot establish actual QBO page-selector compatibility or stability of QBO pending IDs. Those require a separately approved live provider and validation.

## 3. Architecture

```text
QBO tab URL -> background URL classification -> LIVE COLLECTION NOT AUTHORIZED
                 (no QBO page content or network access)

Local mock Banking page -> isolated mock-content.js -> background.mjs
    -> exact realm + QBO account mapping -> MockBrowserProvider
    -> authenticated pending-observations/import -> existing staging tables
    -> complete capture -> pending-observations/match -> existing worker/matcher
    -> existing Transfers / review / transaction history

Selected JSON file -> FixtureProvider -> same existing authenticated ingestion API
```

Main modules:

| File | Responsibility |
|---|---|
| `manifest.json` | MV3 service worker, local-only content script and host permissions |
| `page-context.mjs` | URL detection and exact realm/account mapping; no name/suffix matching |
| `mock-content.js` | Wait for mock loading to finish, debounce DOM changes, emit context/snapshot changes |
| `background.mjs` | Chrome events, sender validation, paired backend communication, tab state and manual retry |
| `sync-controller.mjs` | Per-realm/bank serialization, fingerprints, durable retry payloads, coverage status and matching requests |
| `provider.mjs` | FixtureProvider, MockBrowserProvider, disabled FutureAuthorizedQBOProvider and normalization |
| `mock-banking/` | Fictional localhost test page with switch/load/pagination/failure controls |
| `backend/app/pending_sync.py` | Existing ingestion/status/matching endpoints, extended bounded observation validation |

No schema migration is needed for these extra observation fields: they use the existing JSON observation/batch columns. No second matching engine was added.

## 4. Windows setup

Use a **test workspace/database**, not your working customer data, for fictional mock transactions. The application never seeds mock customers or banks automatically.

From the repository root, activate the environment and start the backend:

```powershell
cd C:\Customer\REAL\QBO
.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

For CMD, activate with `.venv\Scripts\activate.bat`; the Python command is the same. Run your existing setup/migrations first if this is a new workspace.

Start the frontend in another terminal:

```powershell
cd C:\Customer\REAL\QBO\frontend
npm run dev -- --port 5173 --strictPort
```

Open `http://localhost:5173` or use the same hostname as your configured API/callback for OAuth. The extension bridge uses a separate paired application credential; it never reuses QBO cookies.

### Load the existing extension

1. Open `chrome://extensions` and enable Developer mode.
2. Select **Load unpacked** and choose `C:\Customer\REAL\QBO\extensions\qbo-pending-sync`.
3. If it was previously loaded, select **Reload** and accept the updated permission prompt. Then refresh any already-open mock page so the new content script is injected.
4. Pin AccuVelocity Pending Sync and open it. Copy the extension origin displayed in the popup.
5. In your existing untracked `backend/.env`, set:

```dotenv
QBO_PENDING_EXTENSION_ORIGINS=chrome-extension://YOUR_ACTUAL_EXTENSION_ID
QBO_PENDING_MOCK_ENABLED=true
```

6. Restart the backend. Do not use a wildcard extension origin. Mock mode defaults to disabled.

The added `tabs` permission reads tab URL metadata so the worker can detect navigation and distinguish mock Banking pages from real QBO Banking pages. Non-QBO URLs are not recorded or transmitted. There is no QBO host permission, QBO content script, cookies permission, debugger permission or network interception permission. The only content script runs on the explicitly named localhost mock path.

### Map test companies and banks

In the test workspace, create a test customer with two companies and these bank mappings. The company display names are arbitrary; the exact identifiers control routing.

| Mock source | Local company | Registered bank | Realm | QBO account ID |
|---|---|---|---|---|
| Company A / bank 567 | Test company A | Checking ending 5354 | `realm-a` | `567` |
| Company A / bank 568 | Test company A | Savings ending 5504 | `realm-a` | `568` |
| Company B / bank 567 | Test company B | Checking ending 0143 | `realm-b` | `567` |

Use **Import bank files -> Captured pending observations -> Map pending bank**. Confirm ownership. Register appropriate bank currency/ownership and company matching periods. Do not change a real company's configured QBO realm merely to make it fit the mock page.

The duplicated `567` is intentional: account IDs are scoped by realm. Neither a display name nor a last-four suffix selects the local company/bank automatically.

### Pair and enable automatic mock sync

1. In the application, select **Pair Chrome extension** for the test customer's mapped companies.
2. Paste the one-time code in the extension and select **Pair extension**.
3. Enable **Automatically sync local mock Banking pages**. Leave **Start matching after complete mock captures** enabled to exercise the complete pipeline.
4. Open `http://localhost:8000/__qbo_mock__/` (or the matching `127.0.0.1` URL).
5. Wait for mock loading to finish. The extension imports the data without selecting a file. Open the popup to see received/new/updated/unchanged counts, coverage, source mode and matching status.
6. Switch to mock Company B to supply the opposite bank entries. Complete captures queue or reuse matching runs for the customer's eligible captured companies, so both company views can be reassessed.
7. Refresh pending imports in the application and open the matching run, or refresh Transfers in the relevant company/customer scope.

The pairing code expires after five minutes. Paired access lasts up to 30 minutes and is tied to the original signed-in application session. Sign-out, suspension or expired access requires pairing again. No hardcoded production credential is supplied.

## 5. Synchronization behaviour

- Opening/loading the mock Banking page emits WAITING FOR DATA, then synchronizes only after its explicit loading marker is false and the source JSON is available.
- Page and company/bank changes are debounced. Same-context events are serialized.
- Equivalent captures within 60 seconds skip duplicate ingestion; a later refresh or manual Sync Now can refresh the observation timestamp.
- A failed transport keeps its pending batch ID in session storage. Retry uses that same batch, including when the worker restarts. A changed capture gets a different batch. The backend remains the final idempotency authority.
- Partial data is **PARTIAL**, never SYNCED. Unknown totals, non-zero page offsets, has-more flags and pagination gaps are not complete coverage.
- Automatic mock matching excludes partial/stale bank snapshots and non-mock captures; it does not combine mock data with user-supplied financial JSON. Disabling mock mode also prevents those captures from entering new matching runs. Existing explicit manual matching remains available for the existing review workflow.
- A complete empty capture does not delete retained observations or mark them posted. It does not start a zero-row matching run.
- A successful import followed by a matching-period or other matching error shows ERROR with an explanation that the observations were saved. Sync Now can retry; it does not bypass period/access checks.
- Navigation to an unrelated page clears that tab's mock context. A real QBO Banking tab only shows the disabled-live-provider status.

## 6. Observation fields

The normalizer supports `id`, `olbTxnId`, `olbTxnDate`, `olbTxnCreateDate`, `qboAccountId`, `olbAccountId`, original/display descriptions, signed `amount`, `openBalance`, `acceptType`, `creditCardPayment`, `transfer`, `addAsQboTxn.txnFdmName`, allowed detail fields including `categoryId`, rule/category/suggestion fields, linked IDs/details, `matchTransactionsMap`, assessment/post/explanation/enrichment statuses.

ISO source dates retain the bank-supplied calendar day rather than shifting to a different day in UTC; the original timestamp is retained separately. Original and display descriptions remain separate. Monetary values use signed decimal amounts. Backend validation rejects a normalized date that contradicts a supplied ISO bank date.

Nested evidence is size/depth constrained, and secret-like fields are rejected recursively. Unrelated response metadata is not transmitted as a raw browser dump. ADD, rule suggestions and ReadyToGo never create a posted accounting record: `book_status` remains unknown and `posting_instruction` remains false.

## 7. Verification commands and manual checks

```powershell
cd C:\Customer\REAL\QBO
python -m pytest backend/tests/test_pending_sync.py backend/tests/test_qbo_live.py backend/tests/test_import_matching_cycle.py -q
cd frontend
npm test
npm run build
```

Focused JS tests are in `frontend/src/browserSync.test.js`; they use the actual extension provider/controller modules. Backend tests cover the new structured evidence, explicit mock opt-in, retained observations and complete-capture matching through the existing worker.

On the mock page, verify: Refresh page -> no new economic rows; Change suggestion -> updated observation; bank/company switch -> exact new mapping; Page 1/2 -> PARTIAL; All rows -> declared complete; duplicate source ID -> ERROR; distinct IDs with equal amounts -> preserved; Hide one supplied row -> PARTIAL; Fail next automatic sync -> ERROR then Sync Now retries safely.

Normal Chrome installation uses **Load unpacked**, not command-line extension injection. Browser automation here used the installed test Chromium with a disposable profile, a temporary port-adjusted extension copy and isolated SQLite data. It did not use the accountant's QBO session or the workspace MySQL data.

## 8. LAN configuration and remaining blockers

The default allowlist remains localhost/127.0.0.1 on port 8000. For a reviewed LAN deployment, add the exact trusted **HTTPS origin** to `ALLOWED_BACKENDS` in `config.mjs` and its exact `https://HOST[:PORT]/*` host permission in `manifest.json`, then reload the extension. Configure a trusted TLS endpoint and the backend's exact extension-origin allowlist. Arbitrary typed URLs, credentials in URLs, and wildcard hosts remain rejected. The mock page/content script remains localhost-only. No new Node server is required for deployment.

Live pending acquisition remains blocked until the owner supplies an expressly authorized collection method and its review is complete. The future provider interface intentionally throws **LIVE COLLECTION NOT AUTHORIZED**. Live company/bank detection, real pending pagination, stability of source identifiers and any real-QBO selector/access behaviour are not implemented or validated by this mock milestone.

When mock testing is finished, disable automatic mock sync and set `QBO_PENDING_MOCK_ENABLED=false`, then restart the backend. Preserve or remove test data using your established test-workspace procedures; this extension does not reset your database.

Chrome references used for the architecture: [Tabs API](https://developer.chrome.com/docs/extensions/reference/api/tabs), [service worker lifecycle](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle), [isolated content scripts](https://developer.chrome.com/docs/extensions/develop/concepts/content-scripts).
