# Passive QBO Network-response capture

> **Updated 27 November 2026:** capture is no longer limited to one sandbox realm/bank set in `.env`. Every company and bank listed in `backend/customers.json` with `pending_capture: true` is captured; the company comes from the response or the tab's `switchCompany?companyId=` URL. The `QBO_PENDING_PASSIVE_*` settings below are obsolete. See [FULL_CYCLE_SETUP_AND_TEST.md](FULL_CYCLE_SETUP_AND_TEST.md).

## What is implemented

The extension can observe allowlisted **completed Fetch/XHR response bodies** through `chrome.devtools.network`. You open Inspect/DevTools and refresh or browse QBO yourself. The extension does not issue or replay a QBO request, navigate QBO, press pagination controls, collect cookies/authorization headers, or perform accounting actions.

No additional QBO OAuth permission is requested by this collector. It uses the existing application pairing token to send normalized observations to the local backend. Its manifest declares a DevTools page; it does not request Chrome's debugger or cookies permissions.

**Inspect/DevTools must remain open.** The collector does not run invisibly after Inspect is closed. Open Inspect before the human refresh; requests completed before capture started are not swept into a new capture.

## Enable the first sandbox company/bank

Live capture remains off by default. The repository does not contain the actual sandbox target identifiers in `.env`; the following are routing identifiers, not API credentials.

1. In the existing application, map the exact sandbox Realm ID and QBO account ID to the correct active local company/bank under Captured pending observations. Verify bank ownership and currency. Do not use a display name or last four digits as a QBO account ID.
2. In the untracked `backend/.env`, configure:

```dotenv
QBO_API_ENVIRONMENT=sandbox
QBO_PENDING_PASSIVE_ENABLED=true
QBO_PENDING_PASSIVE_REALM_ID=YOUR_ACTUAL_SANDBOX_REALM_ID
QBO_PENDING_PASSIVE_BANK_ID=YOUR_ACTUAL_QBO_ACCOUNT_ID
QBO_PENDING_EXTENSION_ORIGINS=chrome-extension://YOUR_ACTUAL_EXTENSION_ID
```

The initial implementation is intentionally restricted to one configured sandbox realm and one bank. Do not change a working production OAuth configuration to sandbox just for this test; use the sandbox workspace/configuration. This collector itself makes no QBO OAuth or accounting API calls.

3. Restart the Python backend. Reload the existing extension at `chrome://extensions`, then close/reopen Inspect so Chrome loads the new DevTools page.
4. Pair the extension with the signed-in application as before. Keep the local-backend origin allowlisted; no credential or endpoint URL should be copied from QBO's Network panel.
5. In QBO, open Bank Transactions -> Pending / For review and clear search/date filters. Open Inspect/DevTools.
6. Open the extension, confirm the pending-view checkbox and select **Start passive capture**. This explicitly arms only that inspected tab and configured sandbox bank.
7. Refresh QBO manually. As the browser receives eligible response pages, the popup shows received/declared counts and PARTIAL or SYNCED. If further pages are needed, load them yourself through normal QBO browsing.
8. After complete coverage, the extension sends/reuses the existing matching request. If matching is blocked by company-period restrictions, observations remain saved and the error explains that matching did not start.
9. Use **Stop capture** to disarm the observer. **Retry saved capture** retries local ingestion/matching only; it does not resend anything to QBO.

## Identity and response contract

Only HTTPS hosts `qbo.intuit.com` or its subdomains and the explicitly allowlisted `/ats/v1/.../banking/getTransactions` / `getInitialData` response paths are eligible. These are observed browser responses, **not a public API integration or a request-replay client**. Unknown paths are ignored.

Supported transaction responses supply:

- An explicit, unambiguous `realmId`, `realm_id` or `companyRealmId` in the response envelope, or `realmId`/`realm_id` in its URL.
- An explicit QBO bank ID in the envelope or consistent row `qboAccountId`/`accountId`/`bankAccountId` values.
- A `transactions`/`items` array, `totalTransactionsCount`, and `offset`/`pageStart` (or those offset fields in the response URL).
- Valid pending identifiers, bank dates, descriptions, signed decimal amounts and observed or verified mapped currency.

If a single response contains all declared rows, offset zero can be established from that full response. Otherwise missing page offsets prevent a complete capture. Optional metadata with no realm is ignored; contradictory identity stops capture. A transaction response with no verifiable realm is **not assigned using the configured target or the company display name**.

Actual QBO response variants have not been validated against your sandbox yet. If the real browser response omits the supported realm/offset fields, the extension stops or reports the coverage limitation. A sanitized structural example is then needed to add a specific identity/pagination adapter. Do not paste request headers, cookies, CSRF values or tokens.

## Coverage and duplicates

- Coverage is for the human-confirmed, unfiltered pending view. The observer cannot independently inspect undisclosed POST filters; clear filters before arming it. Detected search/date query parameters prevent declaring complete.
- Contiguous positions from zero through declared total minus one, unique pending IDs, matching realm/bank and consistent totals are required.
- The first-page response starts a new sweep. A changed total also discards accumulated page coverage. A capture window is limited to two minutes; refresh to restart a stale sweep.
- Repeated source IDs at different page positions or changing IDs at an existing position are errors, not silently deduplicated rows. Equal dates/amounts/descriptions with different IDs remain distinct.
- Only complete captures trigger automatic matching. Partial data remains visibly partial. Missing rows are not marked posted/deleted/excluded.
- Current ingestion limits remain **2,000 rows and 1 MB per normalized capture**. Exceeding a limit produces an error rather than truncation or false success. Larger captures need a separately implemented bounded multi-batch snapshot protocol.
- The backend retains the existing provisional `(realm, QBO bank, pending ID)` observation identity and audit history. Production source-ID stability still needs validation.
- Passive, mock and user-selected JSON modes remain separately labelled. Automatic passive matching is scoped to passive captures; book entries are never treated as pending-feed observations.

## Verification and remaining limits

Implemented and tested with synthetic completed-response fixtures: URL allowlist, no request/header/body-credential access, page accumulation, coverage gaps, repeated IDs, wrong realm/bank, filtered views, date/amount/currency normalization, backend sandbox opt-in, customer isolation, idempotent ingestion and delivery into the existing matching worker.

Not yet verified: an actual authorized sandbox Banking session, the exact response/realm/pagination shape in that session, or larger-than-limit collection. No actual QBO company was accessed or changed during these automated tests. The sandbox target IDs have not been guessed or enabled in your `.env`.

Relevant files: `devtools.html`, `devtools.mjs`, `passive-provider.mjs`, `background.mjs`, `sync-controller.mjs`, `backend/app/pending_sync.py`, `frontend/src/passiveSync.test.js`, `backend/tests/test_passive_sync.py`.

Chrome API reference: [DevTools Network API](https://developer.chrome.com/docs/extensions/reference/api/devtools/network). `onRequestFinished` supplies completed-request metadata and `getContent()` reads its response body; neither operation replays the QBO request.
