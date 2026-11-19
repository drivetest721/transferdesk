# Connect Transfer Desk to a real QuickBooks Online company

## Callback returns 401: local sign-in host check

The callback requires the same active application session that started Connect QuickBooks. `localhost` and `127.0.0.1` have separate browser cookies, even on the same machine.

For the current localhost configuration, use these consistently:

- Open the application at `http://localhost:5173` and sign in there.
- The frontend calls `http://localhost:8000` in development. If `VITE_API_BASE_URL` is explicitly set, it must use that host too.
- `QBO_REDIRECT_URI` is `http://localhost:8000/api/qbo/callback` and `QBO_FRONTEND_URL` is `http://localhost:5173`.
- Keep the callback registered for the Intuit app aligned with the configured callback. Restart the backend/frontend after environment changes.
- Start a fresh connection from the application's Connect QuickBooks button. Do not open the callback URL directly or reuse a previous authorization link. Session-bound state expires after ten minutes and is single use.

The backend now stops a connection before redirecting to Intuit when the API and callback hostnames differ. A callback with no application session shows recovery instructions without bypassing authentication. An expired session still requires signing in and starting over.

The callback URL in server access logs intentionally omits the query string to protect authorization codes. Seeing a logged `/api/qbo/callback` without parameters is not proof that Intuit omitted them. A missing `/favicon.ico` is unrelated to OAuth; callback pages now explicitly request the application's SVG favicon.

Last reviewed: 17 November 2026. This is a read-only accounting-data pilot. There is no demo connection and no QBO posting in this integration.

## 1. The key limitation before you start

The public QBO Accounting API exposes accounting records already saved in the company's books. It does **not** expose Banking > For review pending bank-feed rows, bank-feed refresh time, the bank-reported balance, or bank-rule management/actions. A direct bank connection inside QBO does not make its pending feed available to our application.

Intuit Developer Support confirms the [For review limitation](https://help.developer.intuit.com/s/question/0D5TR00001a1LyM0AU/can-you-confirm-the-supported-api-to-fetch-and-post-banking-for-review-pending-bank-feed-transactions-our-automation-pulls-gl-posted-txns-then-needs-to-acceptmatchcategorize-pending-feed-items-and-create-posted-expensetransferdeposit-records) and the [absence of feed counts/sync timestamps](https://help.developer.intuit.com/s/question/0D5TR00001ZZ7SC0A1/is-there-a-supported-readonly-api-to-get-the-current-bank-transactions-for-review-count-per-oauthauthorized-qbo-company-if-not-is-unattended-ui-automation-permitted-for-this-metric). [Banking rules operate on downloaded bank transactions](https://quickbooks.intuit.com/learn-support/en-us/help-article/banking/set-bank-rules-categorize-online-banking-online/L0mjJl0nD_US_en_US).

Therefore:

| What you see in QBO | What we can retrieve in this pilot | How we label it |
|---|---|---|
| Chart of accounts, type Bank | Account API records | QBO bank account; not proof of a live feed |
| A saved transfer | Transfer entity | Already recorded in QBO |
| An expense/check already added to the books | Purchase entity | Already recorded in QBO |
| A recorded deposit | Deposit entity | Already recorded in QBO |
| Bank-side journal lines | JournalEntry entity lines | Already recorded in QBO |
| Recorded sales receipts/refunds/payments/bill payments affecting a bank | Supported entities listed below | Already recorded in QBO |
| Pending, suggested, excluded or unmatched bank-feed rows | Not exposed by this Accounting API integration | Unavailable, never zero by assumption |
| Which bank rule categorized or auto-added a record | Not established by the fetched entity fields | Rule origin unknown |

**A recorded expense is not evidence that a human entered it.** It may have been manually created, imported, or added by a rule. Conversely, a transfer-looking description is not proof of an intercompany match. Keep raw bank exports for unresolved bank-feed matching. Do not put these booked records into the raw matching pipeline and propose duplicate postings.

## 2. Create the Intuit developer application

1. Open the [Intuit Developer Portal](https://developer.intuit.com/app/developer/myapps) and sign in with an account allowed to administer the integration.
2. Create an app supporting **QuickBooks Online Accounting**. Portal labels can change; choose the Accounting API capability.
3. Open the app's **Keys & OAuth** configuration.
4. For your existing real QBO company, use **Production** credentials. Development credentials connect to sandbox companies, not your real company. Complete any production assessment/approval required by the portal. Having a QBO subscription does not replace developer-app credentials or production enablement.
5. Register the callback URI used by this application. For local development start with `http://localhost:8000/api/qbo/callback` **only if the portal allows that URI for the selected environment**. If production requires HTTPS, use an HTTPS deployment or a secured development tunnel to the backend and register its exact `/api/qbo/callback` URL. Do not use the OAuth Playground callback for this app.
6. Copy the Client ID and Client Secret into `backend/.env`. Do not paste them in chat, commit them, or put them in React/Vite environment variables.

Official reference: [Intuit OAuth 2.0 setup](https://developer.intuit.com/app/developer/qbo/docs/develop/authentication-and-authorization/oauth-2.0). A separate OAuth authorization is required for each QBO company/realm.

## 3. Configure the backend

The following fields have been prepared in the ignored `backend/.env`:

```dotenv
QBO_API_ENVIRONMENT=production
QBO_CLIENT_ID=YOUR_PRODUCTION_CLIENT_ID
QBO_CLIENT_SECRET=YOUR_PRODUCTION_CLIENT_SECRET
QBO_REDIRECT_URI=http://localhost:8000/api/qbo/callback
QBO_FRONTEND_URL=http://localhost:5173
QBO_OAUTH_DATA_KEY=YOUR_GENERATED_FERNET_KEY
```

Generate a dedicated OAuth encryption key once, then paste its output into `QBO_OAUTH_DATA_KEY` locally:

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Store that key securely and back it up. Existing encrypted tokens cannot be recovered by generating a different key. Keep the existing MySQL, bank-number encryption and email settings unchanged.

Use a consistent backend hostname throughout login and OAuth. For the local example, open the frontend at `http://localhost:5173`, configure `frontend/.env.local` with `VITE_API_BASE_URL=http://localhost:8000`, and include `http://localhost:5173` in `QBO_FRONTEND_ORIGINS`. `localhost` and `127.0.0.1` have different cookie hosts. If you deploy using HTTPS, use HTTPS for both application components and register the actual backend callback. Avoid a cross-site frontend/backend cookie configuration; the existing session cookie is SameSite=Lax.

Restart the backend after editing environment variables. Never store your QBO username or password in `.env`.

## 4. Start and authorize

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m backend.manage migrate
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm run dev -- --port 5173 --strictPort
```

1. Sign out and sign back in to Transfer Desk as Manager or Developer after installing this update. This replaces older Strict session cookies with the Lax cookie needed for the top-level Intuit callback.
2. Select the correct customer and local company in the header.
3. Open **Fetch from QBO**. The setup checklist must pass before connecting.
4. Click **Connect QuickBooks** and authorize through Intuit. Select the intended real company in Intuit. Accounting scope is `com.intuit.quickbooks.accounting`; although this scope is broad, our pilot implements reads only, not ledger writes.
5. The callback exchanges the authorization code on the backend and reads CompanyInfo. Tokens are encrypted in MySQL and never returned to React.
6. Compare the returned QBO company name and realm ID with the local company. Confirm the company association before accessing its accounts. If the wrong company was selected, disconnect it and authorize the right company. A configured local QBO realm ID must agree; the same realm cannot be assigned to two local companies in the same environment.
7. Load the real QBO bank accounts. Map each selected QBO account to the correct registered local bank and save the mapping. The QBO Account ID is the authoritative identity within that realm. **AcctNum is a user-defined chart-of-accounts number, not a guaranteed bank number or last-four suffix.** Never map solely because four digits happen to match.
8. Choose a short inclusive date range and one bank for the first fetch. Review results and coverage before expanding the range.

## 5. What we fetch and retain

| Endpoint/entity | Fields used | Purpose |
|---|---|---|
| `companyinfo/{realmId}` | CompanyName, LegalName, Country | Verify company identity |
| Account query | Id, Name, FullyQualifiedName, AccountType, AccountSubType, Active, AcctNum, CurrencyRef, CurrentBalance, MetaData | Discover Bank accounts; CurrentBalance is a QBO book balance |
| Transfer | Id, TxnDate, Amount, FromAccountRef, ToAccountRef, PrivateNote, CurrencyRef, SyncToken, MetaData | Negative sending-bank leg and positive receiving-bank leg |
| Purchase | Id, TxnDate, TotalAmt, AccountRef, Credit, PaymentType, EntityRef, PrivateNote, Line, CurrencyRef, SyncToken, MetaData | Bank expense/check, with credit/reversal flag respected |
| Deposit | Id, TxnDate, TotalAmt, DepositToAccountRef, PrivateNote, Line, CurrencyRef, SyncToken, MetaData | Bank deposit leg |
| JournalEntry | Id, TxnDate, Line.Id, Line.Amount, JournalEntryLineDetail.AccountRef, PostingType, Description, CurrencyRef, SyncToken, MetaData | Bank-side debit/credit lines; debit positive for Bank assets |
| Payment / SalesReceipt | Id, TxnDate, TotalAmt, DepositToAccountRef, PrivateNote, Line, CurrencyRef, SyncToken, MetaData | Money-in bank leg, only when the destination is a selected bank |
| RefundReceipt | Same bank destination fields | Money-out bank leg |
| BillPayment | Id, TxnDate, TotalAmt, Check.BankAccountRef, PrivateNote, Line, CurrencyRef, SyncToken, MetaData | Bank-side check/payment leg; credit-card payments outside selected Bank accounts are excluded |

Non-bank lines, invoices/bills that do not themselves move money in a selected bank, estimates, purchase orders and pending feeds are outside this pilot's bank-leg extraction. This is not a complete export of all QBO entities or all possible banking events. Linked payment/deposit workflows can represent related events across multiple entities; IDs prevent duplicate copies of the same leg, but do not prove distinct economic movements. Compare these workflows against the bank register before using counts as a financial total. Payroll, taxes, special/localized entities and other unsupported records need a later coverage check against QBO reports.

Every fetched leg retains realm, environment, entity type, transaction ID, source line/leg ID, bank Account ID, transaction date, signed amount, currency, document number, private note/line descriptions, SyncToken, metadata and its original entity payload in staging. Descriptions are QBO book descriptions, not guaranteed original bank-feed text. Returned values must not silently acquire an assumed currency. FX Transfer amounts require extra review; this pilot does not synthesize conversions.

Dates filter `TxnDate`, not creation or last-modified time. Queries use pages of 500 records. A fetch is limited to 93 inclusive calendar days, 20 banks and 5,000 entity records across the supported types (10,000 bank legs maximum). An incomplete/failed entity query must fail the fetch rather than display a partial result as complete. A successful fetch stores a snapshot of the supported bank legs; it does not deduplicate all historical snapshots into an import or dashboard total.

API references: [Account](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/account), [Transfer](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/transfer), [Purchase](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/purchase), [Deposit](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/deposit), [JournalEntry](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/journalentry), [Payment](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/payment), [BillPayment](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/billpayment), [SalesReceipt](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/salesreceipt), [RefundReceipt](https://developer.intuit.com/app/developer/qbo/docs/api/accounting/all-entities/refundreceipt), [queries](https://developer.intuit.com/app/developer/qbo/docs/learn/explore-the-quickbooks-online-api/data-queries).

## 6. Rules, provenance and future matching

Use three separate facts: (1) source = QBO Accounting API, (2) book status = already recorded, (3) bank-feed/rule origin = unknown. Do not label rule provenance as verified just because a category, memo or matching amount exists. QBO Account `Active` is not a feed-health check. A successful API query does not refresh the bank feed.

The existing raw matcher remains amount first, opposite direction, dates within two calendar days and compatible bank references. For a future combined workflow, raw exports provide unresolved bank movements and QBO reads provide existing-book evidence. Entity IDs, bank identity and stable bank-leg IDs must guard against duplicate postings; date/amount alone is not a unique identifier. No automatic reclassification, acceptance of pending feeds or posting is enabled here.

## 7. Security and operations

- Server-generated, one-time OAuth state expires in ten minutes and is bound to the signed-in Manager/session and local company.
- The callback removes authorization query parameters from application access logging; tokens, authorization codes and client secrets must never enter audit payloads or frontend responses.
- Confirm the realm before fetching. Connections, state, bank mappings and fetch snapshots are stored in relational tables with audit events.
- Access tokens expire; refresh rotates credentials and must save the latest token response. A database row lock serializes refresh. Reconnection is required if authorization expires or is revoked. See [Intuit token handling](https://developer.intuit.com/app/developer/qbo/docs/develop/authentication-and-authorization/oauth-2.0).
- Disconnect revokes the token through Intuit and removes local token material; old fetch snapshots remain audit evidence. A failed revocation is reported, not silently treated as a successful disconnect.
- Manager/Developer: authorize, confirm, map and disconnect. Reviewer: fetch confirmed mapped banks. Viewer: read status/history/results. Existing role rules apply independently of the UI.
- This initial pilot uses user-triggered reads, not webhooks or background streaming. Rate-limit responses are surfaced for retry; it does not retry ledger writes because no ledger write paths exist.

## 8. First live acceptance checklist

- [ ] Production developer app enabled; credentials and callback set.
- [ ] Schema migration applied; encryption key retained securely.
- [ ] Local app login and callback use consistent hosts.
- [ ] Intuit authorization completed by an authorized person.
- [ ] Returned CompanyInfo and realm match the selected local company.
- [ ] One Bank account mapped manually using authoritative IDs.
- [ ] Fetch a small date range that contains a known saved transfer/expense/deposit.
- [ ] Confirm IDs, dates, amounts, bank direction and currency against QBO's books.
- [ ] Check pagination and compare supported records against a QBO report; investigate excluded types.
- [ ] Verify that pending For review rows are not falsely represented as fetched.
- [ ] Repeated fetches do not feed new raw matching runs or double-count dashboard results.
- [ ] Try a wrong realm, invalid date range, inactive bank, expired state and revoked connection.
- [ ] Test refresh and disconnect; confirm logs contain no tokens/codes/secrets.

**Live status:** credentials and your interactive Intuit authorization are required before we can claim that a real company fetch works. Automated tests can verify protocol handling with mocked Intuit responses, but cannot substitute for this acceptance check.
