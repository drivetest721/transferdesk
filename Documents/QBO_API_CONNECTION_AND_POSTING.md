# QBO Connection & Posting — Technical Reference

> Historical reference from the source migration project. Paths and manual token steps below describe that project, not the current Transfer Desk. Current implementation uses `backend/app/qbo_client.py`, `qbo_routes.py`, `posting_routes.py`, `services/posting_plans.py` and `services/posting_execution.py`, with in-app OAuth and migration 0015. Follow [the current posting cycle audit and runbook](QBO_POSTING_CYCLE_AUDIT.md) for setup, supported operations and verification status.

How this project connects to **QuickBooks Online (QBO)** and posts (creates) data in it
through the official **Intuit QBO REST API v3**.

> Scope: Stage B of the migration — reading normalized QBD data from MySQL and writing it
> into the correct QBO company. (Stage A — QBD extraction — is out of scope here.)

---

## 1. High-Level Architecture

```
MySQL (normalized QBD source data)
        │
        ▼
MigrationService  (app/services/migration_service.py)
  • resolves store → entity → connection → realm_id
  • orders & batches records
  • idempotency via migration_cross_references
        │
        ▼
mapper  (app/connectors/qbo/mapper.py)
  • translates QBD payloads → QBO JSON payloads
        │
        ▼
QBOClient  (app/connectors/qbo/client.py)
  • OAuth2 Bearer auth, token auto-refresh
  • httpx POST/GET against Intuit REST API v3
  • QBO_WRITE_ENABLED master guard
        │
        ▼
https://quickbooks.api.intuit.com/v3/company/{realm_id}/...
```

### Key files

| File | Responsibility |
|---|---|
| `app/connectors/qbo/auth.py` | Token encryption (Fernet), expiry check, refresh against Intuit token endpoint |
| `app/connectors/qbo/client.py` | `QBOClient` — synchronous REST client (query, create, update, delete, reports) |
| `app/connectors/qbo/mapper.py` | `translate_*` functions: QBD record dict → QBO payload dict |
| `app/services/migration_service.py` | Orchestration: ordering, concurrency, idempotency, error logging |
| `app/services/connection_service.py` + `app/api/qbo_connections.py` | CRUD for `qbo_connections` rows via FastAPI |
| `app/models/qbo_connection.py` | SQLAlchemy model for the `qbo_connections` table |
| `app/config.py` | `.env`-driven settings (client id/secret, write guard, encryption key) |
| `scripts/update_tokens.py` | Manually paste fresh OAuth Playground tokens into the DB (encrypted) |
| `scripts/check_qbo_connection.py` | Smoke-test a connection via `CompanyInfo`, persist refreshed tokens |
| `scripts/run_migration.py` | CLI entry point for the full SQL → QBO migration run |

---

## 2. Authentication — OAuth 2.0

QBO API access uses **OAuth 2.0 Authorization Code** credentials issued by an Intuit app:

- `QBO_CLIENT_ID` / `QBO_CLIENT_SECRET` — app credentials (from the Intuit Developer portal), stored in `.env`.
- **Access token** — short-lived (~60 min) Bearer token sent on every request.
- **Refresh token** — long-lived (~100 days) token used to mint new access tokens.

### 2.1 Getting the initial tokens (current workflow)

There is no in-app OAuth browser flow wired up yet. Tokens are obtained manually:

1. Open the **Intuit OAuth 2.0 Playground**: <https://developer.intuit.com/v2/OAuth2Playground/RedirectUrl>
2. Authorize with the target QBO company's credentials. Note the **Realm ID** (QBO company ID).
3. Copy the *Access Token* and *Refresh Token*.
4. Paste them into `NEW_ACCESS_TOKEN` / `NEW_REFRESH_TOKEN` in `scripts/update_tokens.py`,
   set `TARGET_REALM_ID`, then run:

   ```powershell
   python scripts\update_tokens.py
   ```

5. The script **Fernet-encrypts** both tokens, writes them to the matching
   `qbo_connections` row, sets `access_token_expires_at = now + 55 min`, and marks the
   connection `VERIFIED`.
6. **Immediately clear the pasted token values from the script** — never commit them.

### 2.2 Token storage — encrypted at rest

Tokens are **never stored or logged in plaintext**. `app/connectors/qbo/auth.py` provides:

```python
encrypt_token(plaintext, key)   # Fernet symmetric encryption
decrypt_token(ciphertext, key)  # decryption; result is never logged
```

The key is `TOKEN_ENCRYPTION_KEY` in `.env` (base64-url-encoded 32-byte Fernet key):

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Ciphertext lives in `qbo_connections.access_token_encrypted` / `refresh_token_encrypted`.

### 2.3 Automatic token refresh

`auth.py` defines:

- `is_token_expired(expires_at)` — true when fewer than **120 seconds** remain.
- `refresh_tokens(refresh_token, client_id, client_secret)` — POSTs to Intuit's token endpoint:

```
POST https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer
Content-Type: application/x-www-form-urlencoded
Authorization: Basic base64(client_id:client_secret)

grant_type=refresh_token&refresh_token=<current refresh token>
```

Response: `{ access_token, refresh_token, expires_in }`.

Inside `QBOClient`, refresh happens in two ways:

1. **Proactive** — `_ensure_valid_token()` runs before building request headers; if the
   stored expiry is within the 2-minute buffer, it refreshes first.
2. **Reactive** — any request that returns **HTTP 401** triggers `_force_token_refresh()`
   and one retry.

After every refresh the client invokes the `on_token_refresh` callback with the **newly
encrypted** token pair + expiry, so the caller (e.g. `MigrationService._persist_refreshed_tokens`)
can write the rotated tokens back to `qbo_connections` (Intuit rotates the refresh token too).

---

## 3. The `qbo_connections` Table — One Row per Company

Model: `app/models/qbo_connection.py`.

| Column | Purpose |
|---|---|
| `target_entity_id` | FK to `qbo_entities` — the QBO company this connection serves |
| `environment` | `PRODUCTION` or `SANDBOX` |
| `realm_id` | QBO company ID (from OAuth); globally unique per environment |
| `expected_company_name` / `verified_company_name` | Used by CompanyInfo verification |
| `connection_status` | `NOT_CONNECTED` → … → `VERIFIED` (migration requires `VERIFIED`) |
| `access_token_encrypted` / `refresh_token_encrypted` | Fernet ciphertext only |
| `access_token_expires_at`, `last_refreshed_at` | Refresh bookkeeping |

Constraints:

- `UNIQUE(environment, realm_id)` — a realm may be registered only once per environment.
- `UNIQUE(target_entity_id, environment)` — one connection per entity per environment.

**Routing rule** (enforced before any write):

```
source_store → entity_store_mapping → target_entity_id
            → qbo_connections (PRODUCTION, status=VERIFIED, realm_id set)
            → QBO API base URL /v3/company/{realm_id}/...
```

`MigrationService._resolve_context()` refuses to run if any link in that chain is missing
(no store, no mapping, no connection, connection not `VERIFIED`, or no `realm_id`).

Connections are created via the FastAPI endpoints in `app/api/qbo_connections.py`
(`POST /qbo/connections`), or by seed scripts (`setup_new_entity.py`). Token values are
**never** returned by the API.

---

## 4. `QBOClient` — The REST API Client

File: `app/connectors/qbo/client.py`. One instance = one connection (one realm, one environment).

### 4.1 Base URLs and request shape

```python
_BASE_URLS = {
    "PRODUCTION": "https://quickbooks.api.intuit.com/v3/company",
    "SANDBOX":    "https://sandbox-quickbooks.api.intuit.com/v3/company",
}
```

Every request:

- URL: `{base}/{realm_id}/{resource}` with query param `minorversion=65`
- Headers:

  ```
  Authorization: Bearer <access_token>
  Accept: application/json
  Content-Type: application/json
  ```

- Transport: **httpx (sync)** — the migration pipeline calls it from worker threads
  (`asyncio.to_thread`), so no async wrapper is required.

### 4.2 Reads

| Method | Endpoint | Notes |
|---|---|---|
| `query(sql)` | `GET /query?query=<QBO SQL>` | Returns the entity list from `QueryResponse`; retries on 401 (token refresh) and 429 (exponential backoff `4^attempt`, max 30 s, up to 4 attempts) |
| `get_company_info()` | `GET /companyinfo/{realm_id}` | Used to verify the connection points at the right company |
| `get_transaction(type, id)` | `GET /{type}/{id}` | Fetches a txn (needed for its `SyncToken` before delete) |
| `get_report(name, params)` | `GET /reports/{name}` | P&L / Balance Sheet for reconciliation |
| `find_*_by_name(...)` | via `query()` | Account / Class / Customer / Vendor / Item lookups (names are quote-escaped; includes inactive records) |
| `find_txn_by_doc_number(type, doc)` | via `query()` | Duplicate-DocNumber (error 6140) recovery |

### 4.3 Writes (posting) — all funnel through `_create()`

```python
def _create(self, entity_type, payload):
    if not self._write_enabled:
        raise WriteBlockedError(...)          # ← master safety guard
    POST {base}/{realm_id}/{entity_type.lower()}?minorversion=65
    body = json.dumps(payload)
```

Behavior:

- **Write guard**: if `QBO_WRITE_ENABLED=false` in `.env`, every create/update/delete raises
  `WriteBlockedError` — the pipeline then counts the record as a *dry-run skip*. Reads
  always work, so a dry run fully resolves classes/accounts without mutating QBO.
- **401** → one forced token refresh + retry.
- **429** → exponential backoff (up to 4 attempts).
- Other non-2xx → raises `httpx.HTTPStatusError` with the first 500 chars of the QBO error
  body (which contains Intuit error codes like 6140/6240).
- Returns the created entity object from the response (`resp.json()[entity_type]`),
  whose `Id` becomes the stored QBO ID.

Typed wrappers (one per QBO entity):

| Client method | QBO endpoint (POST) |
|---|---|
| `create_class(name)` | `/class` |
| `create_account(payload)` | `/account` |
| `update_account(id, sync_token, payload)` | `/account` with `Id` + `SyncToken` + `sparse: true` (QBO updates are POSTs) |
| `create_customer` / `create_vendor` / `create_item` | `/customer`, `/vendor`, `/item` |
| `create_invoice` / `create_payment` / `create_sales_receipt` / `create_credit_memo` | `/invoice`, `/payment`, `/salesreceipt`, `/creditmemo` |
| `create_bill` / `create_bill_payment` / `create_vendor_credit` | `/bill`, `/billpayment`, `/vendorcredit` |
| `create_purchase(payload)` | `/purchase` — QBD **Check / Paycheck / Liability Check / Sales-Tax Check** all become QBO `Purchase` |
| `create_deposit` / `create_journal_entry` | `/deposit`, `/journalentry` |
| `reactivate(type, id, sync_token)` | sparse update `Active: true` for inactive masters |
| `delete_transaction(type, id, sync_token)` | `POST /{type}?operation=delete` (also write-guarded) |

---

## 5. Posting Pipeline — `MigrationService`

File: `app/services/migration_service.py`. Entry point: `MigrationService.run(store_id, entity_id, start_date, end_date, batch_size)`.

### 5.1 Context resolution (before any API call)

1. Load `SourceStore`, `QBOEntity`, verify `entity_store_mapping` exists.
2. Load the **PRODUCTION** `qbo_connections` row for the entity; require
   `connection_status = VERIFIED` and a non-null `realm_id`.
3. Decrypt tokens with `TOKEN_ENCRYPTION_KEY` and build a `QBOClient`
   (wiring `on_token_refresh` → persist rotated tokens to the DB).
4. Load all existing `migration_cross_references` rows (status `SUCCEEDED`) into an
   in-memory map `source_qbd_id → qbo_id` for idempotency.

### 5.2 Store → QBO Class resolution

Each store posts its transactions tagged with a **QBO Class** equal to its store number
(strategy configurable via `store_dimension_mappings`):

1. If the mapping row says strategy `NONE` → no class on any line.
2. If a cached `target_qbo_class_id` exists → use it.
3. Otherwise `SELECT * FROM Class WHERE Name = '<store_number>'`; if missing and writes
   are enabled → `POST /class` to create it; cache the resulting ID in
   `store_dimension_mappings`.

The resolved `class_id` is injected into every transaction line by the mapper
(`ClassRef: {value: class_id}`).

### 5.3 Migration order

Masters first (so transactions can reference them by QBO ID), then transactions in a
dependency-safe order:

```
Accounts → Customers → Vendors → Items
→ Invoice → SalesReceipt → Bill → CreditMemo → VendorCredit
→ Check → Paycheck → PayrollLiabilityCheck → SalesTaxPaymentCheck
→ JournalEntry → ReceivePayment → BillPayment → Deposit   (deposits last)
```

### 5.4 Master posting (merge-first)

For each account/customer/vendor/item:

1. **Skip** if its source ID is already in the cross-reference map.
2. Translate the raw QBD payload via `mapper.translate_account/customer/vendor/item`.
3. **Search QBO by name first** (merge strategy). If found:
   - link to the existing record (save cross-reference, no create);
   - reactivate it if inactive;
   - for accounts: name+`AccountType` must match (subtype differences never block linking);
     a *type* mismatch on an inactive account is resolved by renaming it `... (OLD-{id})`,
     deactivating it, and creating a fresh account; an active mismatch is raised as an error.
4. If not found and writes enabled → `create_*` and record the returned `Id`.
5. Save `migration_cross_references` row: `(source_object_id → qbo_type, qbo_id)`.
6. Commit the DB after every batch (default 20) so progress survives failures.

### 5.5 Transaction posting (concurrent)

Per transaction type, three phases:

1. **Prepare** (sequential): load each raw QBD payload (JSON from `raw_qbd_objects`),
   skipping already-migrated txn IDs.
2. **Push** (concurrent): up to `_TXN_WORKERS = 10` simultaneous QBO creates via
   `asyncio.Semaphore` + `asyncio.to_thread` (QBO production limit is 500 req/min —
   10 workers stays well under it). Each push runs `_push_transaction()`:

   ```
   mapper.translate_<type>(payload, cross_refs, class_id)  →  QBO JSON payload
   qbo.create_<entity>(payload)                            →  {"Id": ...}
   ```

3. **Record** (sequential): save cross-references / exceptions and commit.

QBD → QBO transaction type map:

| QBD type | Mapper function | QBO entity |
|---|---|---|
| Invoice | `translate_invoice` | `Invoice` |
| SalesReceipt | `translate_sales_receipt` | `SalesReceipt` |
| Bill | `translate_bill` | `Bill` |
| CreditMemo | `translate_credit_memo` | `CreditMemo` |
| VendorCredit | `translate_vendor_credit` | `VendorCredit` |
| Check | `translate_check` | `Purchase` |
| Paycheck | `translate_paycheck` | `Purchase` |
| Payroll Liability Check | `translate_payroll_liability_check` | `Purchase` |
| Sales Tax Payment Check | `translate_sales_tax_payment` | `Purchase` |
| JournalEntry | `translate_journal_entry` | `JournalEntry` |
| ReceivePayment | `translate_receive_payment` | `Payment` |
| BillPayment | `translate_bill_payment` | `BillPayment` |
| Deposit | `translate_deposit` | `Deposit` |

### 5.6 Payload translation rules (`mapper.py`)

- Never invent data; never hard-code Class IDs, entity IDs, or realm IDs.
- All QBD `ListID`/`TxnID` references are resolved through the cross-reference map
  (`_ref` raises `MappingError` if a required reference is missing; `_opt_ref` returns `None`).
- Amounts are passed as **strings** to preserve decimal precision.
- `class_id` is injected per line (`ClassRef`), supplied by the caller.
- A `MappingError` (e.g. empty journal lines, unresolvable account) causes the record to be
  **skipped** and reported, never posted half-formed.

Example — a deposit as actually posted:

```json
POST /v3/company/{realm_id}/deposit?minorversion=65
{
  "DepositToAccountRef": { "value": "<qbo bank account id>" },
  "TxnDate": "2024-07-01",
  "PrivateNote": "QBD memo",
  "Line": [
    {
      "Amount": "1234.56",
      "DetailType": "DepositLineDetail",
      "DepositLineDetail": {
        "AccountRef": { "value": "<qbo income account id>" },
        "ClassRef":   { "value": "<store class id>" }
      }
    }
  ]
}
```

Example — journal entry lines are built from QBD `JournalDebitLineRet` /
`JournalCreditLineRet` with `PostingType: "Debit" | "Credit"` under
`JournalEntryLineDetail`, each carrying `AccountRef` and `ClassRef`.

### 5.7 Idempotency & duplicate recovery

- **Primary**: `migration_cross_references` (unique on source object ID). Any rerun skips
  records whose cross-reference status is `SUCCEEDED`. Saves use a DB savepoint so a
  concurrent duplicate insert never poisons the session.
- **QBO error 6140** (*Duplicate Document Number*): the txn probably already exists in QBO.
  The service looks it up by `DocNumber`:
  - same date **and** amount (±$0.02) → true duplicate → link the existing QBO ID;
  - different date/amount → the DocNumber was legitimately reused → retry the create with
    a suffixed DocNumber (`{ref}-{src_id[:6]}`) so both transactions exist.
- **QBO error 6240** (*Duplicate Name*, masters): re-search by name and link to the found
  record (same AccountType required for accounts).

### 5.8 Error handling

Every failed record is written to `migration_exceptions`
(`validation_code = MIGRATION_WRITE_FAILED`, message truncated to 2000 chars) inside its own
savepoint, and counted in the run summary
(`MigrationResult: created / skipped / failed / errors / dry_run`). One bad record never
aborts the run.

---

## 6. Configuration Reference (`.env`)

| Variable | Purpose |
|---|---|
| `QBO_ENVIRONMENT` | `sandbox` or `production` (connection rows carry their own env too) |
| `QBO_CLIENT_ID` / `QBO_CLIENT_SECRET` | Intuit app credentials used for token refresh |
| `QBO_REDIRECT_URI` | Reserved for a future in-app OAuth flow |
| `QBO_WRITE_ENABLED` | **Master guard.** `false` = dry run (reads only); `true` = real creates/updates/deletes |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for encrypting tokens at rest |
| `QBD_STORE_MAP` | JSON map of QBD company names → store numbers (used for Class naming) |

---

## 7. Operational Runbook

```powershell
# 0. One-time per company: create entity + mapping + connection row
python scripts\setup_new_entity.py            # (or via POST /qbo/connections)

# 1. Load fresh OAuth tokens (paste from OAuth Playground, then clear them!)
python scripts\update_tokens.py

# 2. Verify the connection (CompanyInfo check; persists refreshed tokens)
python scripts\check_qbo_connection.py --entity-id 3

# 3. Dry run — resolves everything, posts nothing (QBO_WRITE_ENABLED=false)
python -m scripts.run_migration --store-code ARTHUR_SUBWAY

# 4. Real posting — set QBO_WRITE_ENABLED=true in .env, then rerun
python -m scripts.run_migration --store-code ARTHUR_SUBWAY --start-date 2024-01-01 --end-date 2024-12-31
```

Reruns are safe: already-migrated records are skipped via cross-references, and duplicate
DocNumbers are reconciled automatically.

---

## 8. Security Notes

- Tokens are Fernet-encrypted at rest; plaintext tokens are never logged and never returned
  by any API endpoint.
- `scripts/update_tokens.py` requires pasting live tokens temporarily — **clear them
  immediately after running and never commit them**.
- `QBO_WRITE_ENABLED=false` is the default; nothing can be created, updated, or deleted in
  QBO until it is explicitly flipped to `true`.
- Realm IDs are enforced unique per environment, so data can never be posted into the wrong
  company via a mis-shared connection row.
