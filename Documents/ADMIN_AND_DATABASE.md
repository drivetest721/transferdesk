# Administration and MySQL

This document records the company/account setup, database storage and logging now implemented in Transfer Desk.

## What the administrator can do

- Add a company with a permanent code, display name, legal name and transaction-name aliases.
- Edit company names/aliases, or pause/resume a company with a recorded reason.
- Add bank/card accounts under that company: account name, bank name, last four digits, type, optional currency and ownership verification.
- Edit account labels/currency/verification, or pause/resume an individual account with a reason.
- Add administrator/accountant sign-ins and pause/resume other users. The current administrator cannot pause their own sign-in; at least one active administrator is required.
- View who changed a record, when it changed, previous/new values, outcome and request reference.
- View request logs separately from the business audit history.

Codes, account company, account type and last four digits are permanent identifiers. Correct a mistaken account by pausing it and registering its replacement. The last four digits must be unique within a company for the current matching model; leading zeros are preserved. Only the last four digits are stored, not full account numbers.

## Starting the application

MySQL is installed locally. A separate project instance has been created on **127.0.0.1:3307**, database **qbo_transfer_desk**. The pre-existing Windows **MySQL80** service on its original port was not changed. Its password is not needed for this project instance.

From the project root, first install dependencies if needed:

```powershell
./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
./.venv/Scripts/python.exe -m backend.local_mysql start
./.venv/Scripts/python.exe -m backend.manage migrate
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev -- --port 5173 --strictPort
```

Open **http://127.0.0.1:5173/**. On first use, create your administrator in the setup form. No default application password has been created. The existing company/account records are already imported; open **Administration** to check their labels and bank details. An empty database opens Administration automatically after initial setup.

The instance starter generates random MySQL credentials and writes the application connection URL to ignored `backend/.env`. Server-local credentials and data live under ignored `backend/data/local-mysql/`. Do not put either file in Git or send them in chat. Connection passwords are never printed by setup commands.

After stopping the API/frontend, stop only the project database with:

```powershell
./.venv/Scripts/python.exe -m backend.local_mysql stop
```

To use an existing MySQL server instead, set `QBO_DATABASE_URL` in `backend/.env` using `backend/.env.example`, then run migrations. The configured user needs schema privileges for setup. `QBO_MYSQL_SERVER` can override the installed `mysqld.exe` location used by the project instance helper.

## Pause behaviour

| State | New work | Existing records |
| --- | --- | --- |
| Active company + active account | Can import and match | Readable |
| Paused account | Excluded from account selection; imports and queued runs using it are blocked | Results, reviews and Excel remain readable |
| Paused company | Excluded from company selection; all its accounts become effectively paused | Results and history remain readable |
| Company resumed | Independently active accounts become available again; independently paused accounts stay paused | No history is removed |
| Paused user | Sessions are revoked and sign-in is blocked | Their audit history is retained |

Queued jobs recheck current state before starting. A job already executing can finish against its captured registry snapshot. Changing company/account settings invalidates older staged batches for new runs; reimport the files using the new settings. A historical match is never silently recoded because an administrator changed a company name or status. Migrated pre-registry batches remain readable but must be reimported before new matching runs; they cannot bypass pause checks.

## Database records

| Table | Stored information |
| --- | --- |
| `companies` | Permanent codes, names, aliases, active/paused state, reasons, versions and timestamps |
| `bank_accounts` | Company ownership, bank/account labels, last four digits, type, currency, verification and state |
| `users` | User identity, role, active/paused state and salted password hash |
| `sessions` | Hashed session tokens, user, expiry and revocation |
| `imports` | Import manifest, validation summary/errors and registry snapshot |
| `uploaded_files` | Original uploaded bytes, filename, role, hash, size and company/account references |
| `runs` | Configuration, queue state, attempts, summary/result payload and errors |
| `transaction_observations` | Every normalized raw/supplemental observation, provenance and integer cents, per run |
| `match_candidates` | Source/counterpart IDs, transfer type, score, status and explanation, per run |
| `reviews` | Latest versioned accountant decision and note |
| `review_history` | Append-only prior review changes |
| `audit_events` | Business/authentication events, actor, before/after values, outcome and request reference |
| `request_logs` | HTTP method, route, status, duration, actor/IP and request reference |
| `application_state` | Serializes initial admin setup and registry identity changes |
| `alembic_version` | Applied schema revision |

Relationships use foreign keys and indexed IDs. Monetary matching uses integer cents. Timestamps are UTC ISO 8601 values and are displayed in the browser's local time. Raw files and matching results are authoritative database records; local working files can be restored from stored upload bytes. Completed results and Excel downloads no longer depend on `result.json` remaining on disk.

Schema: `backend/schema.sql`. Versioned migration: `backend/migrations/versions/0001_company_administration.py`. Apply with `python -m backend.manage migrate`; do not apply the illustrative schema file separately to a populated application database.

## Audit and application logs

Company/account/user creation, edits, pause/resume, imports, queued/started/completed/failed runs, reviews, sign-in/sign-out and Excel downloads are audited. Changes and their audit event are committed in the same database transaction. Rejected/failed requests are logged with their target resource and request reference. Review-history and business-event records have no edit/delete API.

Passwords, password hashes, session tokens, database URLs, file bytes and complete transaction payloads are excluded from audit/log details. Account suffixes, company settings, review notes and coverage summaries remain part of their intended business records.

Request responses include `X-Request-ID`. `application.log` and `worker-events.log` use structured JSON, 5 MB rotation and five retained files each. These operational logs live in `QBO_DATA_DIR`; database request/audit records persist independently. The worker console log is only for process startup diagnostics.

An administrator with direct database privileges can still alter database records; application audit history is not a cryptographic tamper-proof archive. There is no QBO posting or OAuth connection in this phase.

## Access controls

Administrators manage setup and see audit/request logs. Accountants can use registered active companies/accounts, import files, review results and download Excel; admin APIs reject their requests. Current scope is a single workspace shared by its users, not per-company user permissions.

Passwords use salted PBKDF2-SHA256 with 600,000 iterations. Sessions expire after 12 hours; only token hashes are stored. Browser cookies are HttpOnly and SameSite Strict, with Secure enabled when served over HTTPS. Origins are explicitly allowed, and repeated failed sign-ins are rate limited. Keep the development services bound to loopback as configured.

## Existing-data migration

The original SQLite file was opened read-only and retained. A one-time copy moved **4 companies, 43 accounts, 11 imports, 12 runs, 7 current reviews and 7 history entries** to MySQL, including upload bytes, normalized observations and result candidates. No old run or review was deleted. Imported account bank names that were not supplied are marked `Not specified`; administrators can fill them in.

For another installation, `python -m backend.manage import-legacy` prompts for the old SQLite path. It verifies file hashes and requires an empty destination import store. It will not overwrite existing imports.

## Backup and restore

Back up MySQL with a transactional database dump, including BLOB contents. Keep `backend/.env` and server credentials separately in protected storage. A database dump includes uploaded financial files, matching results and audit/review history; the working-file cache is not a substitute for a database backup. Do not copy the live MySQL data directory as a backup. The old SQLite source remains unchanged for migration verification. No automated backup schedule is configured in this local phase.

## Verification

- 24 backend tests passed with the isolated SQLite test adapter; the combined suite passed all 25 tests when the real-MySQL integration test was enabled.
- A separate real-MySQL integration test passed for migrations, administrator setup, registered accounts, uploads, worker runs, concurrent review version locking, pause gates, persisted results and audit/request records.
- Four frontend tests and the production build passed.
- Real-MySQL browser checks passed for initial setup, company/account creation, pause/resume, exclusion of inactive accounts, matching, review save, Excel download and audit display. Desktop and mobile screenshots were inspected.
- The notebook still uses the shared matching engine; its source/result audit checks the 1,716-row pre-extraction baseline.

To run the MySQL test, explicitly set `QBO_TEST_DATABASE_URL` to a disposable database ending in `_test`; the test resets only that schema. `backend.tests.serve_admin --reset` and `frontend/admin-browser-check.cjs` are local QA helpers for the separate test database and ports 8001/5174, not the user's application database.

## Latest administration update

See [ADMIN_CHANGES.md](ADMIN_CHANGES.md) for customer/company selection, short names, detailed company and bank cards, protected full account numbers, collapsible sections, complete activity details and event-triggered HTML email. The latest verification passed 31 backend tests including real MySQL, four frontend tests and the production build. The existing workspace was copied from the isolated project MySQL instance on port 3307 into the configured MySQL server on port 3306 after verifying the destination was empty. Both copies remain; use the configured server for current work.
