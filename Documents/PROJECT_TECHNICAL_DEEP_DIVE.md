# Transfer Desk — Technical Deep Dive

**Inspection date:** 17 November 2026.  
**Companion:** [PROJECT_UNDERSTANDING.md](PROJECT_UNDERSTANDING.md).  
**Method:** static, read-only inspection of application code, schemas, migrations, test sources and documentation. This document is the only file created for this task. No application imports/startup, dependency installation, test execution, database connection/migration, financial-record inspection or QBO requests were performed. Configuration source and variable names were inspected; credential files and values were not.

Line references describe this repository snapshot and may move after subsequent edits. A test's existence is not a passing execution result. Earlier implementation-session results are historical evidence only. Live environment readiness and real-company results are not revalidated here.

## 1. Executive Technical Summary

The current application has two deliberately separate processing paths:

1. **Structured bank exports → validation → matching worker → suggestions → local accountant decisions → Excel.**
2. **Intuit OAuth → confirmed QBO realm → mapped Bank accounts → supported recorded-transaction queries → independent fetch snapshots.**

The first is the established workflow. The second has implementation and mocked protocol tests, but this inspection cannot establish successful live-company operation. Neither path implements QBO accounting writes or native Banking Add/Match actions.

The most important gap is **unresolved transaction acquisition**: the standard QBO Accounting API does not supply the native **Bank Transactions → For review** queue or its suggestions. The repository has no alternative production connector that accesses that queue. Reading an already-recorded Transfer/Purchase/Deposit is not pending bank-feed retrieval.

Reuse the registry, source validation, matching engine, review services, worker and audit system. Do not add posting until unresolved-source provenance, purpose-specific ledger mappings, durable idempotency and two-company recovery are designed and verified.

## 2. Complete Repository Structure

The tree below enumerates source/configuration-template/documentation files, not installed packages or runtime/customer data. Excluded: dependency/cache/build/Git internals, private environment files, logs, temporary artifacts, uploaded financial records, generated spreadsheets and database files. Customer-data directories are named only; their records were not inspected.

```text
QBO/
|-- backend/
|   |-- app/
|   |   |-- engine/
|   |   |   |-- __init__.py
|   |   |   |-- downloads.py
|   |   |   |-- excel.py
|   |   |   |-- loaders.py
|   |   |   |-- matching.py
|   |   |   |-- models.py
|   |   |   |-- references.py
|   |   |   |-- runner.py
|   |   |   |-- scoring.py
|   |   |   `-- validation.py
|   |   |-- services/
|   |   |   |-- __init__.py
|   |   |   |-- imports.py
|   |   |   |-- jobs.py
|   |   |   |-- reconciliation.py
|   |   |   |-- results.py
|   |   |   `-- reviews.py
|   |   |-- __init__.py
|   |   |-- activity.py
|   |   |-- admin_routes.py
|   |   |-- audit.py
|   |   |-- auth.py
|   |   |-- auth_routes.py
|   |   |-- bank_activity.py
|   |   |-- bank_exceptions.py
|   |   |-- bank_security.py
|   |   |-- company_periods.py
|   |   |-- database.py
|   |   |-- http_logging.py
|   |   |-- import_templates.py
|   |   |-- inbox.py
|   |   |-- logging_config.py
|   |   |-- main.py
|   |   |-- migration.py
|   |   |-- notification_routes.py
|   |   |-- notifications.py
|   |   |-- permissions.py
|   |   |-- preferences.py
|   |   |-- qbo_client.py
|   |   |-- qbo_normalize.py
|   |   |-- qbo_routes.py
|   |   |-- registry.py
|   |   |-- schemas.py
|   |   |-- settings.py
|   |   |-- storage.py
|   |   |-- team.py
|   |   |-- upload_security.py
|   |   `-- worker.py
|   |-- migrations/
|   |   |-- versions/
|   |   |   |-- 0001_company_administration.py
|   |   |   |-- 0002_reference_pages.py
|   |   |   |-- 0003_admin_context_notifications.py
|   |   |   |-- 0004_workspace_roles.py
|   |   |   |-- 0005_team_details.py
|   |   |   |-- 0006_notification_reads.py
|   |   |   |-- 0007_record_notes.py
|   |   |   |-- 0008_notification_archive.py
|   |   |   `-- 0009_qbo_connections.py
|   |   `-- env.py
|   |-- tests/
|   |   |-- conftest.py
|   |   |-- helpers.py
|   |   |-- serve_admin.py
|   |   |-- test_admin.py
|   |   |-- test_admin_details_notifications.py
|   |   |-- test_api.py
|   |   |-- test_bank_relationships.py
|   |   |-- test_engine.py
|   |   |-- test_inbox.py
|   |   |-- test_mysql.py
|   |   |-- test_periods_actions_inbox.py
|   |   |-- test_qbo_live.py
|   |   |-- test_raw_bank_imports.py
|   |   |-- test_roles.py
|   |   |-- test_settings.py
|   |   |-- test_team_details.py
|   |   `-- test_upload_security.py
|   |-- .env.example
|   |-- .gitignore
|   |-- __init__.py
|   |-- alembic.ini
|   |-- local_mysql.py
|   |-- manage.py
|   |-- README.md
|   |-- requirements.txt
|   `-- schema.sql
|-- frontend/
|   |-- public/
|   |   `-- favicon.svg
|   |-- qa/
|   |   |-- controls.html
|   |   `-- controls.jsx
|   |-- src/
|   |   |-- accountingEntry.js
|   |   |-- accountingEntry.test.js
|   |   |-- AccountingEntryPreview.jsx
|   |   |-- ActivityLog.jsx
|   |   |-- AdminPanel.jsx
|   |   |-- api.js
|   |   |-- AppIcon.jsx
|   |   |-- approvalMetrics.test.js
|   |   |-- AuthGate.jsx
|   |   |-- BankExceptions.jsx
|   |   |-- cardAccent.js
|   |   |-- chartTooltip.js
|   |   |-- chartTooltip.test.js
|   |   |-- CollapsiblePanel.jsx
|   |   |-- CompanyAdministration.jsx
|   |   |-- CompanyPeriod.jsx
|   |   |-- controls.css
|   |   |-- CustomSelect.jsx
|   |   |-- dashboard.css
|   |   |-- dashboard.js
|   |   |-- Dashboard.jsx
|   |   |-- dashboard.test.js
|   |   |-- dashboardDemo.js
|   |   |-- DateInput.jsx
|   |   |-- DescriptionNote.jsx
|   |   |-- EmailPreferences.jsx
|   |   |-- ExampleText.jsx
|   |   |-- exceptionOptions.js
|   |   |-- fieldExamples.js
|   |   |-- FieldLabel.jsx
|   |   |-- help.js
|   |   |-- help.test.js
|   |   |-- ImportPanel.jsx
|   |   |-- KeyboardAccess.jsx
|   |   |-- keyboardShortcuts.js
|   |   |-- keyboardShortcuts.test.js
|   |   |-- main.jsx
|   |   |-- ModalCard.jsx
|   |   |-- navigation.js
|   |   |-- navigation.test.js
|   |   |-- NotificationBell.jsx
|   |   |-- NotificationCenter.jsx
|   |   |-- NotificationReader.jsx
|   |   |-- NotificationsInbox.jsx
|   |   |-- OwnerCharts.jsx
|   |   |-- PageNote.jsx
|   |   |-- pages.css
|   |   |-- popover.js
|   |   |-- popover.test.js
|   |   |-- processingMetrics.js
|   |   |-- processingMetrics.test.js
|   |   |-- QboConnectionSummary.jsx
|   |   |-- QboFetchPage.css
|   |   |-- QboFetchPage.jsx
|   |   |-- rawFileSelection.js
|   |   |-- rawFileSelection.test.js
|   |   |-- review.js
|   |   |-- review.test.js
|   |   |-- roles.js
|   |   |-- settingsNavigation.js
|   |   |-- SettingsPages.jsx
|   |   |-- SmartTable.jsx
|   |   |-- styles.css
|   |   |-- TeamPanel.jsx
|   |   |-- time.js
|   |   |-- time.test.js
|   |   |-- TimeInput.jsx
|   |   |-- Toggle.jsx
|   |   |-- Tooltips.jsx
|   |   |-- TransferBankEntries.jsx
|   |   |-- uploadValidation.js
|   |   |-- uploadValidation.test.js
|   |   |-- useAnchoredPopover.js
|   |   |-- useReconciliation.js
|   |   |-- useRegistry.js
|   |   |-- validation.js
|   |   |-- validation.test.js
|   |   |-- WarningToast.jsx
|   |   |-- workspace.css
|   |   `-- workspace.jsx
|   |-- .env.example
|   |-- .gitignore
|   |-- admin-browser-check.cjs
|   |-- admin-details-browser-check.cjs
|   |-- controls-browser-check.cjs
|   |-- index.html
|   |-- package-lock.json
|   |-- package.json
|   `-- README.md
|-- notebooks/
|   |-- audit_pipeline.py
|   |-- build_notebook.py
|   |-- description_gate_source.py
|   |-- execute_notebook.py
|   |-- finish_suggestions.py
|   |-- Interbank_Intercompany_Workflow.ipynb
|   |-- README.md
|   |-- requirements.txt
|   |-- resolution_tests_source.py
|   |-- scored_export_source.py
|   |-- strict_mapping_source.py
|   |-- suggestion_review_source.py
|   |-- validate_notebook_inputs.py
|   `-- workflow_cells.py
|-- excel_pilot/
|   |-- build_pilot.py
|   |-- check_complete_review.py
|   |-- complete_ngasw_review.py
|   |-- create_light_review.py
|   |-- format_workbook.py
|   |-- ngasw_four_company.py
|   |-- plain_corrected_review.py
|   |-- README.md
|   |-- reference_rules.py
|   |-- requirements.txt
|   |-- transaction_mapping.py
|   |-- two_sheet_review.py
|   |-- validate_excel.ps1
|   |-- validate_mapping.ps1
|   `-- validate_ngasw_first.ps1
|-- qbo_sprint1/
|   |-- main.py
|   |-- README.md
|   `-- requirements.txt
|-- Accu_VBO/ [input/reference data omitted]
|-- Rules/ [input/reference data omitted]
|-- .gitignore
|-- ADMIN_AND_DATABASE.md
|-- ADMIN_CHANGES.md
|-- BACKEND_PLAN.md
|-- Bank Transfer Desk QBO version.html
|-- Bank Transfer Desk V1 Old.html
|-- Bank Transfer Desk V2.html
|-- Excel_Intercompany_Pilot_Plan.md
|-- IMPLEMENTATION_CHECKS.md
|-- PIPELINE_AUDIT.md
|-- PROJECT_UNDERSTANDING.md
|-- QBO_Intercompany_Project_Discussion_Through_Sprint1.md
|-- QBO_LIVE_CONNECTION_GUIDE.md
|-- README.md
|-- REFERENCE_UI_COMPARISON.md
`-- PROJECT_TECHNICAL_DEEP_DIVE.md
```

### Entry points and responsibilities

| Entry point / area | Responsibility |
|---|---|
| `frontend/index.html` → `frontend/src/main.jsx` | React root, AuthGate, shared controls and application shell |
| `backend/app/main.py:44`, `create_app()`; module-level `app` | FastAPI construction, routers, middleware and worker lifecycle |
| `backend/app/worker.py`, `work()` | One bounded matching/notification worker, queue recovery and exclusive locks |
| `backend/app/engine/runner.py`, `ReconciliationEngine` | Shared notebook/API matching implementation |
| `backend/app/database.py` / `storage.py` | SQLAlchemy Core tables and transactional persistence; not declarative ORM models |
| `backend/manage.py` | Explicit schema/admin/legacy-import management commands |
| `backend/migrations/env.py` | Alembic connection and migration execution |
| `notebooks/build_notebook.py`, `execute_notebook.py` | Notebook construction/execution utilities; not the web-service entry point |
| `qbo_sprint1/main.py` | Separate historical SQLite prototype, not the current service |
| `frontend/*browser-check.cjs`, `frontend/qa/` | Development QA, including Chrome DevTools Protocol; not a QBO Banking automation backend |

### Existing startup procedure — documented, not executed

After dependencies are already installed and MySQL/configuration/schema are prepared:

```powershell
# Repository root, terminal 1
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2
cd frontend
npm run dev -- --port 5173 --strictPort
```

Default frontend: `http://127.0.0.1:5173`; backend: `http://127.0.0.1:8000`. `VITE_API_BASE_URL` changes the browser API target; `QBO_FRONTEND_ORIGINS` configures backend allowed origins. The main application requires configured MySQL; schema setup is an explicit separate administrative step. No migration was run for this review.

For OAuth, login/API/callback hostnames must be consistent; see [QBO_LIVE_CONNECTION_GUIDE.md](QBO_LIVE_CONNECTION_GUIDE.md). The app starts its worker automatically. `frontend/package.json` defines `dev`, `build`, `preview` and `test`. No deployed cloud/reverse-proxy topology was verified. Older `qbo_sprint1` startup instructions are not current-app deployment instructions.

## 3. Database Schema

### 3.1 Engine, connection and transaction model

- **Production:** MySQL through `mysql+pymysql`, SQLAlchemy Core and PyMySQL. `settings.database_url()` builds the URL from `MYSQL_*` fields or falls back to `QBO_DATABASE_URL`; no actual values are included here.
- **Tests/legacy:** SQLite. `Storage.initialize()` enables SQLite FK enforcement/WAL and creates the test metadata; MySQL expects an initialized Alembic schema.
- `Storage.connection()` commits on success and rolls back on exceptions. `lock_run()` locks a run; `lock_admin()` locks the application-state row. SQL values use bound parameters.
- MySQL pools use pre-ping and recycling. `worker.work()` also obtains an exclusive database advisory lock. `services.jobs.claim()` uses `FOR UPDATE SKIP LOCKED` in MySQL.
- Table definitions are in `backend/app/database.py`; generated DDL is in `backend/schema.sql`. The catalog below describes **declared code schema**, not live database introspection.

### 3.2 Column-level catalog

**Inventory:** 24 active application tables and 201 declared columns. The separate Alembic version table is framework migration bookkeeping, not a model in `database.py`; legacy prototype/diagnostic schemas are documented in Section 3.5.

Types are SQLAlchemy declarations: `String(n)` → VARCHAR(n), `Integer`/`BigInteger` → integer types, `Boolean` → dialect boolean, `longtext` → MySQL LONGTEXT and generic TEXT elsewhere, `blob` → MySQL LONGBLOB and generic large binary elsewhere. JSON is mostly serialized into text, not a native validated JSON column. Timestamps are generally ISO strings in `String(40)`, not SQL DATETIME; dates use `String(10)`.

PK implies non-null. FK relationships shown are the declarations in code. “Logical” references are not physical FKs unless listed. No global cascading-delete policy is declared.

#### `application_state`

Singleton administration lock/version row. Source: [`database.py:10`](backend/app/database.py#L10).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `Integer` | PK | No | Record identity. |
| `version` | `Integer` | ? | No | Optimistic edit version. |

Primary key: `(id)`.

#### `qbo_connections`

Current OAuth authorization per local company. Source: [`database.py:12`](backend/app/database.py#L12).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `company_id` | `String(32)` | PK; FK ? companies.id | No | Local company association. |
| `environment` | `String(16)` | ? | No | Intuit production/sandbox environment. |
| `realm_id` | `String(40)` | ? | No | Authorized QBO company identifier. |
| `status` | `String(24)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `tokens_encrypted` | `longtext` | ? | Yes | Encrypted OAuth token response; no value disclosed. |
| `expires_at` | `String(40)` | ? | Yes | Access-token expiry (ISO string). |
| `company_info` | `longtext` | ? | No | Serialized safe CompanyInfo identity fields. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(company_id)`.
Unique constraint: `UniqueConstraint('environment', 'realm_id', name='uq_qbo_realm')`.

#### `qbo_oauth_states`

Short-lived hashed state bound to company, user and session. Source: [`database.py:17`](backend/app/database.py#L17).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `state_hash` | `String(64)` | PK | No | SHA-256 of one-time OAuth state. |
| `company_id` | `String(32)` | FK ? companies.id | No | Local company association. |
| `user_id` | `String(32)` | FK ? users.id | No | Application user association. |
| `session_hash` | `String(64)` | ? | No | SHA-256 binding to the authorizing session. |
| `environment` | `String(16)` | ? | No | Intuit production/sandbox environment. |
| `expires` | `String(40)` | ? | No | Session/OAuth-state expiry (ISO string). |
| `consumed` | `Boolean` | ? | No | Single-use state consumed flag. |

Primary key: `(state_hash)`.

#### `qbo_bank_links`

Verified QBO Account ID to local bank mapping. Source: [`database.py:21`](backend/app/database.py#L21).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `company_id` | `String(32)` | PK; FK ? companies.id | No | Local company association. |
| `qbo_account_id` | `String(40)` | PK | No | QBO Account entity ID within the company realm. |
| `bank_account_id` | `String(32)` | FK ? bank_accounts.id | No | Registered local bank association. |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(company_id, qbo_account_id)`.
Unique constraint: `UniqueConstraint('company_id', 'bank_account_id', name='uq_qbo_local_bank')`.

#### `qbo_fetches`

Recorded-book fetch metadata and independent snapshot. Source: [`database.py:25`](backend/app/database.py#L25).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `company_id` | `String(32)` | FK ? companies.id | No | Local company association. |
| `realm_id` | `String(40)` | ? | No | Authorized QBO company identifier. |
| `environment` | `String(16)` | ? | No | Intuit production/sandbox environment. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `status` | `String(24)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `start_date` | `String(10)` | ? | No | Inclusive requested transaction start date. |
| `end_date` | `String(10)` | ? | No | Inclusive requested transaction end date. |
| `bank_count` | `Integer` | ? | No | Count of selected banks. |
| `row_count` | `Integer` | ? | No | Count of normalized bank legs saved. |
| `details` | `longtext` | ? | No | JSON entity counts, selected bank IDs, rows/raw entities or failure details. |

Primary key: `(id)`.

#### `customers`

Customer identity and activity. Source: [`database.py:30`](backend/app/database.py#L30).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `notes` | `Text` | ? | Yes | Optional descriptive/audit notes. |
| `id` | `String(32)` | PK | No | Record identity. |
| `name` | `String(160)` | ? | No | Human-readable name. |
| `pseudoname` | `String(80)` | server_default='' | No | Short display name. |
| `contact_name` | `String(160)` | ? | Yes | Customer contact person. |
| `email` | `String(254)` | ? | Yes | Contact/notification email. |
| `status` | `String(16)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `pause_reason` | `String(500)` | ? | Yes | Reason for an activity/status change. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(id)`.

#### `companies`

Local company identity, customer and metadata. Source: [`database.py:35`](backend/app/database.py#L35).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `code` | `String(40)` | unique=True | No | Stable local company code. |
| `name` | `String(160)` | ? | No | Human-readable name. |
| `legal_name` | `String(200)` | ? | Yes | Company legal name. |
| `customer_id` | `String(32)` | FK ? customers.id | Yes | Owning customer. |
| `pseudoname` | `String(80)` | server_default='' | No | Short display name. |
| `details` | `longtext` | ? | Yes | Company hierarchy, tools, QBO realm metadata and local period dates. |
| `aliases` | `Text` | ? | No | Serialized recognized company names. |
| `status` | `String(16)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `pause_reason` | `String(500)` | ? | Yes | Reason for an activity/status change. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(id)`.

#### `bank_accounts`

Registered bank identity, currency, status and encrypted number. Source: [`database.py:42`](backend/app/database.py#L42).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `company_id` | `String(32)` | FK ? companies.id | No | Local company association. |
| `name` | `String(160)` | ? | No | Human-readable name. |
| `bank_name` | `String(160)` | ? | No | Recorded financial institution name. |
| `pseudoname` | `String(80)` | server_default='' | No | Short display name. |
| `details` | `longtext` | ? | Yes | Bank metadata including manually recorded feed/tool details. |
| `account_number_encrypted` | `longtext` | ? | Yes | Encrypted bank account number. |
| `last_four` | `String(4)` | ? | No | Four-digit local bank suffix, preserving zeros. |
| `account_type` | `String(16)` | ? | No | Bank/Card classification. |
| `currency` | `String(3)` | ? | Yes | Declared ISO currency code, nullable when unknown. |
| `ownership_verified` | `Boolean` | ? | No | Explicit ownership-verification flag. |
| `status` | `String(16)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `pause_reason` | `String(500)` | ? | Yes | Reason for an activity/status change. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(id)`.
Unique constraint: `UniqueConstraint('company_id', 'last_four', name='uq_company_bank_suffix')`.

#### `users`

Workspace identity, role and team metadata. Source: [`database.py:51`](backend/app/database.py#L51).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `username` | `String(80)` | unique=True | No | Sign-in identifier. |
| `display_name` | `String(160)` | ? | No | User-facing name. |
| `password_hash` | `String(300)` | ? | No | Salted password hash; no value disclosed. |
| `email` | `String(254)` | server_default='' | No | Contact/notification email. |
| `team_details` | `longtext` | ? | Yes | JSON assignments/responsibility/posting preferences; not access enforcement. |
| `role` | `String(16)` | ? | No | Workspace role or uploaded-file role, according to table. |
| `status` | `String(16)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(id)`.

#### `sessions`

Hashed application sessions. Source: [`database.py:57`](backend/app/database.py#L57).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `token_hash` | `String(64)` | PK | No | SHA-256 session token; raw token not stored here. |
| `user_id` | `String(32)` | FK ? users.id | No | Application user association. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `expires` | `String(40)` | ? | No | Session/OAuth-state expiry (ISO string). |
| `revoked` | `Boolean` | ? | No | Session revoked flag. |

Primary key: `(token_hash)`.

#### `imports`

Validated or invalid raw-file import manifest. Source: [`database.py:60`](backend/app/database.py#L60).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `data` | `longtext` | ? | No | Serialized import manifest, file metadata, errors and registry snapshot. |

Primary key: `(id)`.

#### `uploaded_files`

Durable uploaded bytes, hashes and file metadata. Source: [`database.py:61`](backend/app/database.py#L61).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `import_id` | `String(32)` | FK ? imports.id | No | Input import association. |
| `company_id` | `String(32)` | FK ? companies.id | Yes | Local company association. |
| `bank_account_id` | `String(32)` | FK ? bank_accounts.id | Yes | Registered local bank association. |
| `filename` | `String(255)` | ? | No | Original uploaded filename. |
| `role` | `String(20)` | ? | No | Workspace role or uploaded-file role, according to table. |
| `sha256` | `String(64)` | ? | No | Uploaded file digest. |
| `byte_count` | `BigInteger` | ? | No | File byte length. |
| `content` | `blob` | ? | No | Stored input bytes. |
| `details` | `longtext` | ? | No | Serialized extended metadata. |

Primary key: `(id)`.

#### `runs`

Persistent matching queue and result snapshot. Source: [`database.py:66`](backend/app/database.py#L66).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `import_id` | `String(32)` | FK ? imports.id | No | Input import association. |
| `status` | `String(20)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |
| `config` | `longtext` | ? | No | Serialized run settings. |
| `error` | `Text` | ? | Yes | Run failure message. |
| `result_path` | `Text` | ? | Yes | Local/legacy result artifact location. |
| `attempts` | `Integer` | server_default='0' | No | Execution/delivery attempt count. |
| `result_data` | `longtext` | ? | Yes | Serialized completed matching result. |

Primary key: `(id)`.
Index: `Index('ix_runs_status', runs.c.status, runs.c.created)`.

#### `transaction_observations`

Per-run normalized transaction evidence. Source: [`database.py:72`](backend/app/database.py#L72).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `run_id` | `String(32)` | PK; FK ? runs.id | No | Matching run association. |
| `id` | `String(32)` | PK | No | Record identity. |
| `company_code` | `String(80)` | ? | No | Company code. |
| `account` | `String(100)` | ? | No | Source bank suffix/string. |
| `date` | `String(10)` | ? | No | Transaction date, YYYY-MM-DD. |
| `cents` | `BigInteger` | ? | No | Signed integer cents. |
| `origin` | `String(60)` | ? | No | Raw/reference observation origin. |
| `data` | `longtext` | ? | No | Full normalized source record including provenance. |

Primary key: `(run_id, id)`.

#### `match_candidates`

Per-run matching proposals and engine status. Source: [`database.py:77`](backend/app/database.py#L77).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `run_id` | `String(32)` | PK; FK ? runs.id | No | Matching run association. |
| `id` | `String(32)` | PK | No | Record identity. |
| `source_id` | `String(32)` | ? | No | Source observation identity within a run (logical association). |
| `counterpart_id` | `String(32)` | ? | Yes | Counterpart observation identity (logical association). |
| `kind` | `String(20)` | ? | No | Interbank/intercompany candidate type. |
| `status` | `String(60)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `score` | `Integer` | ? | No | Integer evidence percentage (not probability). |
| `data` | `longtext` | ? | No | Source/counterpart candidate row and evidence. |

Primary key: `(run_id, id)`.
Index: `Index('ix_candidate_source', candidates.c.run_id, candidates.c.source_id)`.

#### `reviews`

Latest local accountant decision per source/run. Source: [`database.py:83`](backend/app/database.py#L83).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `run_id` | `String(32)` | PK; FK ? runs.id | No | Matching run association. |
| `source_id` | `String(32)` | PK | No | Source observation identity within a run (logical association). |
| `candidate_id` | `String(32)` | ? | No | Chosen candidate identity within a run (logical association). |
| `counterpart_id` | `String(32)` | ? | Yes | Counterpart observation identity (logical association). |
| `decision` | `String(40)` | ? | No | Local accountant decision, not QBO posting status. |
| `note` | `Text` | ? | No | Accountant review explanation. |
| `time` | `String(40)` | ? | No | Event/decision time (ISO string). |
| `version` | `Integer` | ? | No | Optimistic edit version. |

Primary key: `(run_id, source_id)`.

#### `review_history`

Append-only application review history. Source: [`database.py:87`](backend/app/database.py#L87).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `Integer` | PK; autoincrement=True | No | Record identity. |
| `run_id` | `String(32)` | FK ? runs.id | No | Matching run association. |
| `source_id` | `String(32)` | ? | No | Source observation identity within a run (logical association). |
| `data` | `longtext` | ? | No | Versioned decision snapshot and actor. |
| `time` | `String(40)` | ? | No | Event/decision time (ISO string). |

Primary key: `(id)`.

#### `audit_events`

Business event actor, outcome and change data. Source: [`database.py:90`](backend/app/database.py#L90).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `time` | `String(40)` | ? | No | Event/decision time (ISO string). |
| `request_id` | `String(32)` | ? | Yes | Logical request-log correlation ID. |
| `actor_id` | `String(32)` | ? | Yes | Logical actor user ID; no physical FK declared. |
| `actor_name` | `String(160)` | ? | No | Recorded actor display/username. |
| `action` | `String(80)` | ? | No | Business event name. |
| `entity_type` | `String(40)` | ? | No | Business resource type. |
| `entity_id` | `String(100)` | ? | Yes | Business resource identity (logical/polymorphic). |
| `outcome` | `String(16)` | ? | No | Success/failure outcome. |
| `before_data` | `longtext` | ? | Yes | Serialized redacted prior value. |
| `after_data` | `longtext` | ? | Yes | Serialized redacted resulting value. |
| `details` | `longtext` | ? | Yes | Serialized extended metadata. |
| `ip_address` | `String(64)` | ? | Yes | Request IP metadata. |

Primary key: `(id)`.
Index: `Index('ix_audit_time', audit_events.c.time)`.

#### `request_logs`

Request method/path/status/timing metadata. Source: [`database.py:97`](backend/app/database.py#L97).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `time` | `String(40)` | ? | No | Event/decision time (ISO string). |
| `method` | `String(12)` | ? | No | HTTP method. |
| `route` | `String(200)` | ? | No | Route/path template without financial payload. |
| `status` | `Integer` | ? | No | HTTP response status code. |
| `duration_ms` | `Integer` | ? | No | Request duration in milliseconds. |
| `actor_id` | `String(32)` | ? | Yes | Logical actor user ID; no physical FK declared. |
| `ip_address` | `String(64)` | ? | Yes | Request IP metadata. |

Primary key: `(id)`.

#### `user_preferences`

Versioned personal profile/alert settings. Source: [`database.py:101`](backend/app/database.py#L101).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `user_id` | `String(32)` | PK; FK ? users.id | No | Application user association. |
| `data` | `longtext` | ? | No | Serialized record/settings payload. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(user_id)`.

#### `workspace_preferences`

Versioned workspace policy and relationship JSON. Source: [`database.py:104`](backend/app/database.py#L104).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `key` | `String(60)` | PK | No | Workspace setting key. |
| `data` | `longtext` | ? | No | Serialized record/settings payload. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(key)`.

#### `notification_rules`

Event/threshold notification configuration. Source: [`database.py:107`](backend/app/database.py#L107).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `notes` | `Text` | ? | Yes | Optional descriptive/audit notes. |
| `id` | `String(32)` | PK | No | Record identity. |
| `name` | `String(160)` | ? | No | Human-readable name. |
| `active` | `Boolean` | ? | No | Rule activity flag. |
| `customer_id` | `String(32)` | FK ? customers.id | Yes | Owning customer. |
| `company_id` | `String(32)` | FK ? companies.id | Yes | Local company association. |
| `event_type` | `String(80)` | ? | No | Event selector for notification. |
| `condition` | `longtext` | ? | No | Serialized threshold/operator definition. |
| `recipients` | `Text` | ? | No | Serialized recipient list. |
| `subject` | `String(200)` | ? | No | Email/notification subject. |
| `version` | `Integer` | ? | No | Optimistic edit version. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `updated` | `String(40)` | ? | No | Last update time (ISO string). |

Primary key: `(id)`.

#### `notification_outbox`

Durable recipient-specific email delivery work. Source: [`database.py:112`](backend/app/database.py#L112).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `id` | `String(32)` | PK | No | Record identity. |
| `rule_id` | `String(32)` | FK ? notification_rules.id | No | Originating notification rule. |
| `event_id` | `String(32)` | FK ? audit_events.id | No | Originating audit event. |
| `recipients` | `Text` | ? | No | Serialized recipient list. |
| `recipient_key` | `String(254)` | ? | No | Recipient identity used for delivery deduplication. |
| `subject` | `String(200)` | ? | No | Email/notification subject. |
| `html_body` | `longtext` | ? | No | Stored HTML notification body. |
| `text_body` | `longtext` | ? | No | Stored plain-text alternative. |
| `status` | `String(20)` | ? | No | Record/job/connection state; meaning is table-specific. |
| `attempts` | `Integer` | ? | No | Execution/delivery attempt count. |
| `last_error` | `Text` | ? | Yes | Most recent delivery failure message. |
| `next_attempt` | `String(40)` | ? | Yes | Next delivery attempt time. |
| `created` | `String(40)` | ? | No | Creation time (ISO string). |
| `sent_at` | `String(40)` | ? | Yes | Successful delivery time. |

Primary key: `(id)`.
Unique constraint: `UniqueConstraint('rule_id', 'event_id', 'recipient_key', name='uq_notification_rule_event_recipient')`.

#### `notification_reads`

Per-user read/archive state. Source: [`database.py:121`](backend/app/database.py#L121).

| Column | Declared type | Key / relationship | Nullable | Purpose |
|---|---|---|---|---|
| `user_id` | `String(32)` | PK; FK ? users.id | No | Application user association. |
| `notification_id` | `String(32)` | PK; FK ? notification_outbox.id | No | Notification delivery identity. |
| `read_at` | `String(40)` | ? | No | Read timestamp; empty string can represent unread. |
| `archived_at` | `String(40)` | ? | Yes | Archive timestamp; null means inbox. |

Primary key: `(user_id, notification_id)`.


### 3.3 Relationship and persistence interpretation

- `customers → companies → bank_accounts`; registry API normalizes effective activity when a parent is paused.
- `companies → qbo_connections` is one current connection per local company. `(environment, realm_id)` is unique, so a realm cannot be attached twice in the same environment.
- OAuth states reference company and user; their session hash is checked against the current session but has no FK to `sessions`.
- QBO bank links use `(company_id, qbo_account_id)` as PK and constrain one local bank mapping per company. These mappings are not intercompany clearing-account mappings.
- `imports → uploaded_files` preserves input bytes and metadata; `imports → runs → observations/candidates/reviews/history` preserves matching work.
- Candidate/source/review IDs refer logically to per-run observations/candidates. Not every such relationship has a composite physical FK; application services enforce key integrity and pair reservations.
- Raw money is represented as integer cents. Candidate scores are integer percentages in relational candidate columns; result JSON/UI use fractions, converted in `Storage.save_result()` at `storage.py:125`.
- `qbo_fetches.details` contains entity counts, selected QBO account IDs and normalized legs with original entity payloads. There is **no normalized, incremental QBO entity table**. Repeated snapshots are history, not globally merged transactions.
- Intercompany account labels, bank exceptions, matching/posting preferences and period permissions are stored in versioned `workspace_preferences` JSON. User assignments live in `users.team_details`, not a company-access join table.
- `audit_events.actor_id` and request references are primarily logical history fields; audit retention is not an immutable external ledger.

### 3.4 Migration chain

| Revision | Change |
|---|---|
| `0001_company_administration` | Initial application metadata; destructive downgrade disabled |
| `0002_reference_pages` | Personal/workspace preference storage |
| `0003_admin_context_notifications` | Customer context, extended company/bank details, notification rules/outbox |
| `0004_workspace_roles` | Legacy role names normalized to current roles |
| `0005_team_details` | Team details and email fields |
| `0006_notification_reads` | Per-user notification state |
| `0007_record_notes` | Additional record notes |
| `0008_notification_archive` | Notification archive timestamp |
| `0009_qbo_connections` | OAuth connection/state, bank mappings and fetch snapshots |

Several migrations import **current** metadata and call `create(..., checkfirst=True)`; the first calls `metadata.create_all()`. This can make fresh-install revision contents differ from historical contents. Validate both clean and incremental migration paths before production rollout. This report does not assert the deployed revision.

Missing for the eventual automation: source-event ingestion/watermarks/tombstones; normalized QBO records; business-purpose/ledger-ID mappings; durable allocation/match identity across runs; approval-to-post operations; per-realm posting attempts, receipts and compensation; and period/balance/settlement reconciliation records. Extend the current schema rather than assume a replacement is necessary.

### 3.5 Separate historical and diagnostic schemas

`qbo_sprint1/main.py:35 init_db()` declares the following independent SQLite schema. It is not connected to the main MySQL worker or OAuth tables. These are static DDL definitions, not client records:

```sql
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, qbo_realm_id TEXT UNIQUE, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS bank_accounts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), code TEXT NOT NULL, bank_name TEXT NOT NULL, nickname TEXT NOT NULL, masked_number TEXT, currency TEXT NOT NULL DEFAULT 'USD', active INTEGER NOT NULL DEFAULT 1, UNIQUE(company_id,code));
CREATE TABLE IF NOT EXISTS intercompany_mappings(id INTEGER PRIMARY KEY, from_company_id INTEGER NOT NULL REFERENCES companies(id), to_company_id INTEGER NOT NULL REFERENCES companies(id), due_from_account TEXT NOT NULL, due_to_account TEXT NOT NULL, UNIQUE(from_company_id,to_company_id), CHECK(from_company_id<>to_company_id));
CREATE TABLE IF NOT EXISTS import_batches(id INTEGER PRIMARY KEY, filename TEXT NOT NULL, file_sha256 TEXT NOT NULL, uploaded_at TEXT NOT NULL, imported INTEGER NOT NULL, duplicates INTEGER NOT NULL, rejected INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bank_transactions(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), bank_account_id INTEGER NOT NULL REFERENCES bank_accounts(id), transaction_date TEXT NOT NULL, amount_cents INTEGER NOT NULL, description TEXT NOT NULL, source_id TEXT, bank_reference TEXT, currency TEXT NOT NULL, source_fingerprint TEXT NOT NULL, batch_id INTEGER NOT NULL REFERENCES import_batches(id), imported_at TEXT NOT NULL, UNIQUE(bank_account_id,source_fingerprint));
CREATE INDEX IF NOT EXISTS ix_transactions_date_amount ON bank_transactions(transaction_date,amount_cents);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, event_time TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL);
```

`excel_pilot/check_complete_review.py:10` also creates a temporary in-memory SQLite `tx` table with `id TEXT, co TEXT, account TEXT, dt TEXT, cents INTEGER, bank INTEGER` for diagnostic queries. It has no declared PK/FK and is not application persistence. No additional persistent direct-bank or QBO Banking-source database was identified in these code paths.

## 4. QuickBooks Integration Architecture

### 4.1 Source/function inventory

All accounting calls currently go through direct HTTPX REST, not an Intuit SDK. Prefix `Q` below means `backend/app/qbo_routes.py`; `C` means `backend/app/qbo_client.py`. Functions are implementation evidence, not proof of live acceptance.

| File:function | Inputs | Output / purpose | API relation and limitation |
|---|---|---|---|
| C:`configuration()` | Environment-variable names | Server-only configuration dict | Does not test credentials against Intuit |
| C:`setup_status()` / `ready()` | Configuration | Readiness/missing fields/problems; validated config or 503 | Checks presence/format, not developer-app approval |
| C:`encrypt_tokens(data)` / `decrypt_tokens(data)` | Token dict / encrypted string | Fernet ciphertext / token dict | Requires separately retained OAuth encryption key |
| C:`oauth_request(url,data)` | Fixed token/revoke URL and grant/revoke fields | Validated token response or empty revoke result | OAuth POST only; no accounting POST. Generic sanitized errors |
| C:`expiry(tokens)` | `expires_in` | ISO access expiry | Access expiry is separate from refresh authorization lifetime |
| C:`access_token(storage,company_id,force,used_token)` | Local company and optional failed token | `(access_token, connection)` | Locks connection, refreshes near expiry or once after 401; persists rotation |
| C:`api_get(realm,environment,token,path,params)` | Validated realm, fixed environment host, resource path | HTTP response | GET only; fixed production/sandbox hosts, timeout, no redirects |
| C:`response_data(response)` | HTTP response | JSON dict or sanitized HTTPException | 429 rate limit, 401 reconnect, upstream/Fault validation; no general backoff scheduler |
| C:`get(storage,company_id,path,params)` | Local company/resource | Accounting response dict | Correct realm/token selected from company connection; one refresh retry |
| C:`query_all(storage,company_id,entity,where)` | Whitelisted entity/filter | Paginated list of entity dicts | 500/page; 5,000 per query ceiling; not a universal arbitrary-query endpoint |
| Q:`manager(request)` | Signed-in request | Permission enforcement | Manager/Developer only for connection/mapping lifecycle |
| Q:`local_company(storage,id,active)` | Local identifier | Company/customer activity data | Validates existence and optionally parent/company activity |
| Q:`connection()` / `public_connection()` | Storage/id or connection row | Current connection / redacted public shape | Never returns token ciphertext to React |
| Q:`require_connection(storage,id)` | Company | Confirmed connection | Rejects inactive, unconfirmed or mismatched environment |
| Q:`status(company_id,request)` | Path company | `{setup,connection,mappings,history,capabilities}` | Local status; does not prove feed health or live credential validity |
| Q:`authorize(company_id,request)` | Local company and session | `{authorization_url}` | Creates 10-minute hashed state and sends browser to Intuit Accounting consent |
| Q:`callback(request)` | `state`, `code`, `realmId` or OAuth error | Safe HTML callback result | Binds user/session/company/env, single-use state, expected realm and uniqueness checks |
| Q:`callback_page(message,success)` | Sanitized message | No-store HTML / success postMessage | No tokens/codes returned; callback error HTML generally uses default HTTP 200 |
| Q:`confirm(company_id,Confirm,request)` | Returned `realm_id` | `{status:'connected'}` | Human confirms local company ↔ QBO identity; no automatic name-match proof |
| Q:`disconnect(company_id,request)` | Company | `{status:'disconnected'}` | Intuit token revoke, then local connection/link removal; failure preserves retryable connection |
| Q:`discover(storage,company_id)` / `banks()` | Confirmed company | Account dict list / `{items}` | Query restricted to Bank accounts, including inactive records |
| Q:`map_bank(company_id,BankLink,request)` | QBO Account ID, local bank ID | `{status:'mapped'}` | Active/same-company/known-currency checks; mapping is explicit, not suffix auto-detection |
| Q:`fetch(company_id,FetchRequest,request)` | Inclusive dates; selected mapped QBO Account IDs | Saved snapshot via `public_fetch()` | Supported booked entities only; synchronous, bounded, not CDC/streaming |
| Q:`public_fetch(storage,company_id,id)` / `fetch_detail()` | Company and snapshot ID | Snapshot metadata, counts and normalized rows | Enforces snapshot-company association and removes `raw_entity` from public rows |
| `qbo_normalize.py:bank_legs()` | Entity, record, selected account IDs, realm, environment | List of signed bank legs | Entity-specific extraction, Decimal amounts, stable identity; no pending-feed metadata |

The exact definition-line index is provided below, generated from the inspected syntax trees.

**backend/app/qbo_routes.py**: [`manager():22`](backend/app/qbo_routes.py#L22), [`local_company():25`](backend/app/qbo_routes.py#L25), [`connection():32`](backend/app/qbo_routes.py#L32), [`public_connection():36`](backend/app/qbo_routes.py#L36), [`require_connection():40`](backend/app/qbo_routes.py#L40), [`status():48`](backend/app/qbo_routes.py#L48), [`authorize():58`](backend/app/qbo_routes.py#L58), [`callback_page():72`](backend/app/qbo_routes.py#L72), [`callback():81`](backend/app/qbo_routes.py#L81), [`confirm():127`](backend/app/qbo_routes.py#L127), [`disconnect():138`](backend/app/qbo_routes.py#L138), [`discover():152`](backend/app/qbo_routes.py#L152), [`banks():158`](backend/app/qbo_routes.py#L158), [`map_bank():169`](backend/app/qbo_routes.py#L169), [`fetch():194`](backend/app/qbo_routes.py#L194), [`public_fetch():237`](backend/app/qbo_routes.py#L237), [`fetch_detail():246`](backend/app/qbo_routes.py#L246).

**backend/app/qbo_client.py**: [`configuration():19`](backend/app/qbo_client.py#L19), [`setup_status():25`](backend/app/qbo_client.py#L25), [`ready():37`](backend/app/qbo_client.py#L37), [`encrypt_tokens():42`](backend/app/qbo_client.py#L42), [`decrypt_tokens():43`](backend/app/qbo_client.py#L43), [`oauth_request():47`](backend/app/qbo_client.py#L47), [`expiry():60`](backend/app/qbo_client.py#L60), [`access_token():62`](backend/app/qbo_client.py#L62), [`api_get():74`](backend/app/qbo_client.py#L74), [`response_data():80`](backend/app/qbo_client.py#L80), [`get():90`](backend/app/qbo_client.py#L90), [`query_all():98`](backend/app/qbo_client.py#L98).

**backend/app/qbo_normalize.py**: [`bank_legs():6`](backend/app/qbo_normalize.py#L6).

### 4.2 OAuth lifecycle and realm safety

1. React `QboFetchPage.authorize()` opens the Intuit popup and requests a backend authorization URL.
2. `authorize()` validates Manager access and active customer/company; stores hashed state, user ID, session hash, environment and expiry.
3. Intuit returns to `GET /api/qbo/callback`. Middleware captures callback parameters and removes the raw query string from the ASGI scope before access logging.
4. `callback()` atomically consumes valid state; verifies session/user/environment and any expected realm recorded in company details; rejects another local company's realm.
5. Backend exchanges the code and reads `/v3/company/{realm}/companyinfo/{realm}`. **CompanyInfo.Id is an entity ID, not necessarily the realm ID**; returned name/identity are presented for human verification.
6. Tokens are encrypted into `qbo_connections`; status is `awaiting_confirmation`. `confirm()` moves it to `connected`.
7. Bank discovery/mapping and user-triggered fetch become available. Refresh is **on demand**, not an independent token-renewal schedule.
8. Disconnect revokes the token and removes local connection/mapping rows; old snapshots remain. Pending states for the company are invalidated.

OAuth Accounting scope is `com.intuit.quickbooks.accounting`. Its permission scope is broader than the GET-only ledger behaviour implemented by this application. Production versus sandbox is backend configuration; they must not be mixed.

### 4.3 External API inventory

| External request | Purpose | Writes QBO accounting records? |
|---|---|---|
| Browser Intuit authorization URL | Interactive consent | No |
| POST OAuth bearer-token endpoint | Authorization-code exchange / refresh | No, authorization state only |
| POST Intuit token-revoke endpoint | Disconnect | No, authorization state only |
| GET `/v3/company/{realm}/companyinfo/{realm}` | Returned company identity | No |
| GET `/v3/company/{realm}/query` | Account or supported transaction query | No |

No transaction creation/update function or accounting POST/PATCH/DELETE client was identified. A complete ledger COA query is not implemented: `discover()` requests `AccountType = 'Bank'`. Internal file evidence can contain COA data, which is a separate capability.

## 5. Multi-Company Architecture

Each local company has its own realm/environment/token bundle, bank links and fetch history. One Intuit user can consent to several companies, but each realm must be separately authorized. Switching the header selection reuses the selected company's valid saved connection; ordinary app-side switching does not itself require reauthorization.

`workspace.jsx::useWorkspace()` persists customer/company context; `useReconciliation.selectCompany()` loads a matching run for the selected scope. `QboFetchPage` resets bank/results UI state on company changes and checks the active company before applying asynchronous results. Backend QBO queries look up the connection by local company ID and construct the URL from that row's realm.

**Isolation limitations:** mapping/import/snapshot checks protect company identity, but the workspace role is not a per-company authorization grant. `permissions.py` allows authenticated role-based reads, and user team assignments are not enforced as resource-access boundaries. A user changing a path ID may access another permitted workspace company's records. Treat this as a trusted shared workspace, not tenant isolation.

There is no “synchronize every company” coordinator. Reads are explicitly requested per selected company/date range. Global environment configuration and one current connection per company also mean the same local company cannot hold production and sandbox connections simultaneously.

## 6. Banking Data Sources

### 6.1 Raw export path

```text
User-supplied CSV/XLSX/XLS
 → POST /api/imports → schema/registry/body limits → malware scan
 → services/imports.validate_batch() → engine.load() → stored import
 → POST /api/runs → jobs.enqueue()/claim() → worker.process_run()
 → load + hash/registry/period checks → match + result validation
 → Storage.save_result() → observations/candidates/run JSON
 → run/transactions/reviews endpoints → Transfers/Dashboard → XLSX
```

Sources: `main.py:107`, `schemas.py`, `registry.py:164`, `upload_security.py`, `services/imports.py`, `services/reconciliation.py:8`, `storage.py:125`.

Input fields: date, description, signed Amount or Spent/Received; explicit company/bank metadata; optional currency. Normalized records include cents, account type, source file hash/sheet/row, description, direction/ownership basis and repeated-observation count. A file's Account field must agree with the selected bank if supplied. Names/suffixes alone are not proof of bank ownership.

Only raw files are accepted through the current public web upload contract; one file per registered bank per check. Header/blank rows are excluded from validated row counts. Files are limited to 30 MiB each/150 MiB combined; request-body overhead is bounded separately. PDF/OCR/arbitrary statement extraction is absent. Categorized/COA reference support remains in the internal engine/notebook, not this upload selector.

Import status is `validated` or `invalid`; run status is `queued`, `running`, `completed` or `failed`. Matching statuses distinguish matched, suggested, known-account/missing-counterpart and unresolved. Local reviewer status is a separate field. A page refresh recovers saved work; updated bank/company versions can require reimport.

### 6.2 QBO booked-data path

```text
Authorized QBO company
 → POST .../banks → Account query → explicit local mapping
 → POST .../fetch → query_all() for eight whitelisted entity types
 → bank_legs() → final connection/registry/mapping checks
 → qbo_fetches snapshot + audit event
 → fetch response/history read → QboFetchPage tables
```

This path **does not call the raw matching engine, enqueue a matching run, or enter Dashboard totals**. It stages already-recorded book evidence. Refresh means another user-triggered fetch, not a bank-feed refresh or real-time subscription.

| Entity | Bank-side extraction |
|---|---|
| Transfer | `FromAccountRef` negative / `ToAccountRef` positive, using Amount |
| Purchase | `AccountRef`, TotalAmt, credit flag affects sign |
| Deposit | `DepositToAccountRef`, positive TotalAmt |
| JournalEntry | Selected Bank AccountRef lines; asset-bank Debit positive / Credit negative |
| Payment, SalesReceipt | Selected DepositToAccountRef, positive TotalAmt |
| BillPayment | `Check.BankAccountRef`, negative TotalAmt; nonselected credit-card accounts excluded |
| RefundReceipt | Selected DepositToAccountRef, negative TotalAmt |

Each normalized leg contains `id`, `realm_id`, `environment`, `entity_type`, `qbo_transaction_id`, `qbo_line_id`, `qbo_account_id`, transaction `date`, Decimal-string `amount`, optional entity `currency`, description, document number, SyncToken, metadata, FX information, local bank metadata and explicit provenance/status fields. Original entity JSON is stored but removed from public result rows.

Status is fixed as **already recorded**; `feed_origin` is **unknown** and `bank_rule_origin` **not exposed**. PrivateNote/line descriptions are book text, not guaranteed original bank narration. A bank leg is not necessarily a unique economic transfer across related Payment/Deposit workflows.

Limits: 93 inclusive days, up to 20 unique selected bank IDs, pages of 500, 5,000 company entity records across supported types, maximum 10,000 bank legs. Queries filter `TxnDate`, not LastUpdatedTime. Failures during entity extraction do not save a successful partial snapshot. Some validation failures occur before a fetch-history row is created; this is not a complete sync-attempt ledger. No CDC, deleted-record sync, webhook ingestion or global snapshot upsert is implemented.

### 6.3 Missing sources and live verification

| Source | Repository conclusion |
|---|---|
| Native Banking For review / excluded queue | No implemented or verified reader; standard Accounting API limitation |
| Direct bank/aggregator data | No active connector identified |
| Browser-extracted QBO Banking data | No production extractor identified |
| Bank statements | Structured user exports only; no direct bank login or PDF parser |

Intuit's [Developer Support clarification](https://help.developer.intuit.com/s/question/0D5TR00001a1LyM0AU/can-you-confirm-the-supported-api-to-fetch-and-post-banking-for-review-pending-bank-feed-transactions-our-automation-pulls-gl-posted-txns-then-needs-to-acceptmatchcategorize-pending-feed-items-and-create-posted-expensetransferdeposit-records) distinguishes pending-feed retrieval/review actions from Accounting API operations. That limitation is not cured by having a connected bank inside QBO. Actual live-company reads, supported-entity completeness and environment readiness remain unverified here.

## 7. Banking Suggestions

**QBO-generated** native pending categories, bank-rule suggestions, transfer matches and For review status are not retrieved by the current API path. There is no production browser reader, bank-rule API client or native feed-action executor.

**Application-generated** candidate pairs, confidence scores, bank-reference explanations and accounting-entry previews come from the local engine/registry/preferences. They are not QBO's own recommendations.

Historical categorized file evidence can include “Matched to”/“Added to” accounting text parsed by `references.py`; that is historical imported evidence, not a live QBO suggested-match endpoint. Existing local `Rules/` reference material is not a synchronized QBO banking-rule database. Current bank-pair exceptions are the application's own policy rules.

## 8. Intercompany Matching Logic

### Function-level inventory

| Source:function | Inputs → outputs | Algorithm / limits |
|---|---|---|
| `loaders.py:23 parse_date`, `:35 parse_cents` | Source value → date/integer cents | Normalization/validation, not fuzzy matching |
| `loaders.py:86 load_transactions` | Company files + metadata → transactions/inventory/errors/exclusions | Reads structured rows; source-derived ID includes file hash/sheet/row. Repeated content identities are flagged |
| `references.py:30 load_current_evidence` | Reference inputs/config → evidence/owners/metadata/inventory/supplements | COA/categorized support; missing raw-month supplementation is not live QBO syncing |
| `references.py:148 bank_transfer_references` | Description + signed cents → account hints and direction-conflict flag | Supported masked checking/savings/transfer patterns; not arbitrary semantic similarity |
| `references.py:155 historical_targets`, `:166 historical_match_support` | Transaction(s) → suggested historical company/account/transfer evidence | Parses supported historical action text |
| `references.py:177 existing_qbo_match_corroborated`, `:198 cross_company_corroborated` | Pair → corroboration flags | Recorded date/amount/account/company evidence, not a universal live dedup check |
| `references.py:210 current_evidence_allows_pair`, `:215 bank_identity_support` | Pair → eligibility/identity decision | Conflicting identity blocks pair; unknown evidence is not invented |
| `matching.py:19 possible_pairs` | Rows, focus company, phase, date window, eliminated IDs → pair list | Opposite cents, ±2 days, distinct appropriate companies/banks, currency/reference checks, option degrees |
| `matching.py:78 apply_decisions` | Pair list + decisions/blocked sets → eliminated IDs | Detects competing confirmations, cross-stage conflicts, repeated identities and rejected candidates |
| `matching.py:118 pair_priority` | Pair → ranking value | Existing/historical corroboration and reciprocal/one-sided hints; ranking is separate from confidence |
| `matching.py:132 build_candidate_review` | Candidate graph and source rows → interbank/intercompany frames and omissions | Mutual unique best options and bank identity; reserves legs; preserves suggestions/missing/unclassified states |
| `matching.py:235 build_review_tables` | Candidate review → expanded source/counterpart rows and audit metadata | Every retained candidate gets explicit status/evidence; no posting approval implied |
| `scoring.py:19 pair_confidence` | Source/counterpart/unique → integer score and reason list | Transparent evidence weights and uncertainty caps, not probability |
| `validation.py:2 validate_result`, `:27 validate_pair_sets` | Engine/result → validation or exception | Verifies pairing/result invariants before publishing |
| `runner.py ReconciliationEngine.match/result` | Loaded engine → candidates/result object | Builds interbank before intercompany; returns `postingApproved=False` |
| `services/reviews.py:9 save_review` | Stored run + ReviewRequest → decision/version record | Optimistic concurrency, pair reservation, exceptions and local period gates |

### Rules and unsupported cases

- Exact equal magnitude/opposite cents; fixed inclusive **±2 calendar days**. Known different currencies reject a pair; missing currency reduces certainty rather than assuming USD.
- Description account references and verified ownership are stronger evidence than amount/date alone. Identical last-four digits across companies can be ambiguous. Local bank schema also constrains suffix uniqueness **within** a company, which cannot represent every possible real bank arrangement without future adjustment.
- No general-purpose embeddings/fuzzy description similarity or arbitrary bank-reference-number equality engine was found. Historical normalized description lookup is narrower than either claim.
- Partial transfers, fee-adjusted totals, one-to-many allocations and FX conversion matching are absent; they fall into manual/unresolved work rather than being forced to match.
- Scores start from amount/date/ownership evidence and add references/history/transfer wording/uniqueness. Caps include ambiguity, repeated observations, uncertain direction/ownership and missing currency. Bands: score >85 green, <50 red, otherwise yellow. Output score is not guaranteed accuracy.
- `match()` constructs both phases with empty human decision maps. Do not assume it fully approves/eliminates all interbank work before intercompany suggestions. The graph and later review reservations require their own cross-stage regression evidence.
- Cross-company matching uses **local company codes and files**, not live realm-keyed snapshots. Realms can eventually identify source companies, but current QBO fetches are not inputs to this engine.
- Duplicate controls protect source observations and pair reuse within a run. Different exports/runs can produce different source identities; this is not cross-run economic-event deduplication or write idempotency.

## 9. Account Mapping Logic

### Two distinct mappings

1. **Bank identity:** `qbo_routes.map_bank()` validates QBO Account ID against discovered Bank accounts, local company/bank activity and known currencies; persists `qbo_bank_links`. QBO AcctNum is a chart number, not a guaranteed bank suffix. Full account numbers are separately encrypted, not inferred from QBO chart numbers.
2. **Intercompany labels:** `preferences.py:137 get_mappings()` automatically generates same-customer company pairs; `set_mappings()` validates distinct/known/same-customer pairs and saves `account_a/account_b` labels under versioned `workspace_preferences['intercompany_accounts']`.

`frontend/src/accountingEntry.js:1 accountingEntry(row,registry,pairs)` returns `{lines,issues}`. Same-company transfers get two bank lines. Separate companies get a bank and intercompany clearing line each. The code checks equal/opposite cents, unique bank identity, customer and known currency consistency. Saved pair orientation determines which label belongs to each company. `AccountingEntryPreview.jsx` fetches mappings and renders the proposal.

**Accounting distinction:** raw bank money-out is negative, but crediting a Bank asset is the corresponding GL direction. Money-in generally debits that Bank asset. The preview uses these bank-asset signs; labels must still be accountant-approved.

### Coverage and accounting risks

Due To/From, receivable/payable or loan names can be manually saved. There is no validated QBO ledger-ID/account-type registry for these labels, no rule deciding loan versus reimbursement versus contribution, and no full purpose/direction-specific reciprocal mapping policy. A balanced four-line example can still be the wrong treatment.

Mapping creation/updates are Manager/Developer operations with optimistic versions and audit events. This is local configuration, not QBO account creation. Before posting, mapping must validate each realm's ledger Account ID, type, currency, purpose, direction and permitted period **on the server**, not trust browser preview arithmetic.

## 10. QBO Write-Back Functions

| Requested operation | Current function / endpoint / payload / safety |
|---|---|
| Create JournalEntry | None identified; not implemented |
| Create Expense/Purchase | None identified; not implemented |
| Create Deposit | None identified; not implemented |
| Create Transfer | None identified; not implemented |
| Update recorded transaction | None identified; not implemented |
| Post reciprocal entries in both companies | None identified; not implemented |

There are therefore no implemented ledger-write request schemas, posting validation, write retries, receipts, compensating actions or duplicate-posting guarantees to document. OAuth token POSTs and local review/configuration POSTs are not accounting writes. “Mark reviewed” saves an application decision; it does not execute an Intuit ledger operation.

The engine/result model explicitly keeps `postingApproved=False`; `Policy.auto_post` is disabled by schema. Existing preview controls must not be interpreted as executable posting capability.

Future duplicate protection must distinguish: already recorded QBO entry, unresolved bank movement, app-generated proposal, approved posting operation and successful read-back receipt. Stable operation IDs and uncertain-timeout recovery are needed before retrying. Creation of an accounting record still does not execute native Banking Add/Match or guarantee that the pending feed item is cleared.

## 11. Frontend Architecture

### Components, calls and state

| Area | Main files | API calls / state |
|---|---|---|
| Authentication | `AuthGate.jsx`, `api.js` | `/auth/setup-status`, bootstrap/login/me/logout; server cookie, not a browser token store |
| Context/navigation | `main.jsx:38`, `workspace.jsx:7`, `navigation.js:20` | Registry + hash routes; selected customer/company persisted in localStorage |
| Dashboard | `Dashboard.jsx:23`, `OwnerCharts.jsx`, `processingMetrics.js` | Run lists/results/reviews/coverage; demo explicitly separate; local time benchmarks, measured engine runtime where present |
| Import | `ImportPanel.jsx`, `rawFileSelection.js` | Import-template downloads, multipart `/imports`, separate `/runs` through hook |
| Matching/results | `useReconciliation.js:5`, `main.jsx` | Poll run status, fetch grouped transactions/unclassified/reviews, save decisions, download Excel |
| Comparison | `TransferBankEntries.jsx`, `AccountingEntryPreview.jsx` | Signed direction cards, evidence, saved mapping read; proposed entry only |
| QBO | `QboFetchPage.jsx:16`, `QboConnectionSummary.jsx` | Company status, authorize/confirm/banks/mapping/fetch/history/disconnect; no production demo generator |
| Settings | `SettingsPages.jsx`, `CompanyAdministration.jsx`, `TeamPanel.jsx`, `BankExceptions.jsx`, `CompanyPeriod.jsx` | Registry/admin/team/preferences/policy/mapping/exception/period endpoints |
| Transaction log | `ActivityLog.jsx` | Activity filters and transfer history endpoints; recorded business events, not a bank-reconciliation ledger |
| Notifications | `NotificationBell.jsx`, `NotificationsInbox.jsx`, `NotificationReader.jsx`, `NotificationCenter.jsx` | Inbox read/archive and rule/delivery/preview endpoints; bell refresh and keyboard navigation |
| Tables/controls | `SmartTable.jsx:24`, `CustomSelect.jsx`, Date/TimeInput, Tooltips, KeyboardAccess | Shared local search/sort/filter/pagination/scrolling and accessibility behaviour |

React hooks manage page state; no Redux/store framework or React Router dependency is declared. `useReconciliation` uses generation tokens/mount checks to ignore stale results, polls jobs roughly every 800 ms, stores a last-run pointer, and reloads latest completed work for selected company/customer. `api.request()` includes credentials and turns server errors into readable messages. `allPages()` gathers paginated records.

Personal digest/staleness preferences are stored, but no independent daily-digest/staleness scheduler was identified. The worker delivers event-generated outbox items and retries; a saved time field alone does not establish a scheduled workflow.

Some tables fetch multiple server pages, then `SmartTable` filters/sorts locally. This works for pilot volumes but is not proof of scalable server-side filtering across an unbounded transaction warehouse.

**Functional versus placeholder:** raw matching/reviews/import controls call real local services; QBO controls call real backend read/authorization endpoints but live operation is unverified; Dashboard demo is an explicit fixture mode; accounting previews are not posting; posting limits/preferences do not implement a posting workflow. There is no separate complete reconciliation module.

## 12. Backend API Inventory

### Conventions

- **A:** any authenticated application role; **R:** Reviewer/Manager/Developer; **M:** Manager/Developer; **D:** Developer; **VMD:** Viewer/Manager/Developer settings-read access.
- “Read” means business-data read. Request logging and some export/reveal events still write local audit data. Every local POST must be classified by its actual effect, not assumed to be an external QBO write.
- Current middleware allows authenticated GET/HEAD reads broadly; selected route helpers add stricter checks. Notification recipient checks scope inbox records to the signed-in user's email. These are not blanket company access controls.
- Paths are exact active-app route declarations. The signatures below are extracted from syntax only, without starting FastAPI or opening a database. `Request`/injected objects are not body fields; typed Pydantic objects are JSON bodies, except explicit Form/File.

**74 application route declarations identified. No external QBO ledger-write endpoint is among them.**

### `backend/app/activity.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/activity` | List filtered workspace transaction/business history | A | `request: Request, query: str='', person: str='', action: str='', company: str='', days: int=Query(0, ge=0, le=3660), page: int=Query(1, ge=1)` | {items,total,options,page} | Business read; request logging may write locally | [`activity():54`](backend/app/activity.py#L54) |
| GET `/api/activity/transactions/{run_id}/{source_id}` | Read the history of one transfer | A | `request: Request, run_id: str, source_id: str` | {items:transfer events} | Business read; request logging may write locally | [`transfer_history():60`](backend/app/activity.py#L60) |

### `backend/app/admin_routes.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| POST `/api/admin/customers` | Create a customer | M | `request: Request, body: CustomerBody` | Customer record: id/name/contact/status/version/timestamps | Local database/state write | [`customer_create():151`](backend/app/admin_routes.py#L151) |
| POST `/api/admin/customers/{identifier}` | Edit customer details | M | `identifier: str, request: Request, body: CustomerBody` | Updated customer record and version | Local database/state write | [`customer_update():155`](backend/app/admin_routes.py#L155) |
| POST `/api/admin/customers/{identifier}/status` | Change customer activity | M | `identifier: str, request: Request, body: StatusChange` | Customer record with changed status/reason/version | Local database/state write | [`customer_status():159`](backend/app/admin_routes.py#L159) |
| GET `/api/admin/accounts/{identifier}/number` | Reveal full bank number with audit | M | `identifier: str, request: Request` | {account_number: decrypted value or null}; no-store | Business read/download + explicit local audit | [`account_number():163`](backend/app/admin_routes.py#L163) |
| GET `/api/registry` | Read customers/companies/public bank metadata | A | `request: Request` | {customers,companies,accounts}; public metadata | Business read; request logging may write locally | [`get_registry():169`](backend/app/admin_routes.py#L169) |
| POST `/api/admin/companies` | Create local company | M | `request: Request, body: CompanyCreate` | Public company record with parsed aliases/details/display_name | Local database/state write | [`company_create():173`](backend/app/admin_routes.py#L173) |
| POST `/api/admin/companies/{identifier}` | Edit local company | M | `identifier: str, request: Request, body: CompanyUpdate` | Updated public company record/version | Local database/state write | [`company_update():177`](backend/app/admin_routes.py#L177) |
| POST `/api/admin/companies/{identifier}/status` | Change company activity | M | `identifier: str, request: Request, body: StatusChange` | Public company record with status/reason/version | Local database/state write | [`company_status():181`](backend/app/admin_routes.py#L181) |
| POST `/api/admin/companies/{identifier}/accounts` | Register a bank under company | M | `identifier: str, request: Request, body: AccountCreate` | Public bank record; encrypted number omitted, account_number_present flag | Local database/state write | [`account_create():185`](backend/app/admin_routes.py#L185) |
| POST `/api/admin/accounts/{identifier}` | Edit bank metadata | M | `identifier: str, request: Request, body: AccountUpdate` | Updated public bank record/version | Local database/state write | [`account_update():189`](backend/app/admin_routes.py#L189) |
| POST `/api/admin/accounts/{identifier}/status` | Change bank activity | M | `identifier: str, request: Request, body: StatusChange` | Raw bank status/reason/version record; may include encrypted-number field (see security finding) | Local database/state write | [`account_status():193`](backend/app/admin_routes.py#L193) |
| GET `/api/admin/audit` | Read audit events | VMD | `request: Request, page: int=1, action: str='', entity_id: str='', outcome: str=''` | {items,total,page} | Business read; request logging may write locally | [`audit():197`](backend/app/admin_routes.py#L197) |
| GET `/api/admin/request-logs` | Read technical request logs | D | `request: Request, page: int=1, before: str=''` | {items,total} | Business read; request logging may write locally | [`logs():212`](backend/app/admin_routes.py#L212) |
| GET `/api/admin/users` | Read team and role settings | VMD | `request: Request` | {items, qbo_posting_enabled:false, company_assignments_enforce_access:false} | Business read; request logging may write locally | [`user_list():222`](backend/app/admin_routes.py#L222) |
| POST `/api/admin/users` | Create workspace user | M | `request: Request, body: UserCreate` | Public user | Local database/state write | [`user_create():231`](backend/app/admin_routes.py#L231) |
| POST `/api/admin/users/{identifier}/details` | Edit user details/team settings | M | `identifier: str, request: Request, body: UserDetails` | Public user | Local database/state write | [`user_details():247`](backend/app/admin_routes.py#L247) |
| POST `/api/admin/users/{identifier}/role` | Change role and revoke affected sessions | M | `identifier: str, request: Request, body: RoleChange` | Public user; affected sessions revoked | Local database/state write | [`user_role():268`](backend/app/admin_routes.py#L268) |
| POST `/api/admin/users/{identifier}/status` | Change user activity | M | `identifier: str, request: Request, body: StatusChange` | Public user; affected sessions revoked as appropriate | Local database/state write | [`user_status():289`](backend/app/admin_routes.py#L289) |

### `backend/app/auth_routes.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/auth/setup-status` | Determine whether initial administrator is needed | Public; bootstrap only while uninitialized | `request: Request` | {needs_setup} | Business read; request logging may write locally | [`setup_status():26`](backend/app/auth_routes.py#L26) |
| POST `/api/auth/bootstrap` | Create the first Manager only | Public; bootstrap only while uninitialized | `request: Request, body: Bootstrap` | {message} | Local database/state write | [`bootstrap():32`](backend/app/auth_routes.py#L32) |
| POST `/api/auth/login` | Authenticate and establish session | Public; bootstrap only while uninitialized | `request: Request, response: Response, body: Login` | Public user + HttpOnly session cookie | Local database/state write | [`login():44`](backend/app/auth_routes.py#L44) |
| GET `/api/auth/me` | Read signed-in public user | A | `request: Request` | Public user | Business read; request logging may write locally | [`me():52`](backend/app/auth_routes.py#L52) |
| POST `/api/auth/logout` | Revoke session and clear cookie | A | `request: Request, response: Response` | {message}; session revoked and cookie removed | Local database/state write | [`logout():56`](backend/app/auth_routes.py#L56) |

### `backend/app/bank_activity.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/registry/bank-activity` | Compute latest raw-snapshot bank averages | A | `request: Request` | {items,basis}; latest completed snapshot averages | Business read; request logging may write locally | [`get_bank_activity():29`](backend/app/bank_activity.py#L29) |

### `backend/app/bank_exceptions.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/settings/bank-exceptions` | Read bank-pair exception policy | A | `request: Request` | {value:[exception rules],version} | Business read; request logging may write locally | [`list_exceptions():38`](backend/app/bank_exceptions.py#L38) |
| POST `/api/settings/bank-exceptions` | Create exception/notification rule according to source | M | `request: Request, body: ExceptionBody` | {item:created exception rule,version} | Local database/state write | [`create():65`](backend/app/bank_exceptions.py#L65) |
| POST `/api/settings/bank-exceptions/{code}` | Update exception/notification rule according to source | M | `code: str, request: Request, body: ExceptionBody` | {item:updated exception rule,version} | Local database/state write | [`update():68`](backend/app/bank_exceptions.py#L68) |

### `backend/app/company_periods.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/settings/company-periods` | Read company period and permission statuses | A | `request: Request` | {items:company-code keyed status,timezone} | Business read; request logging may write locally | [`get_periods():55`](backend/app/company_periods.py#L55) |
| POST `/api/admin/companies/{identifier}/period-permission` | Grant/revoke reasoned 10-business-day permission | M | `identifier: str, request: Request, body: PermissionBody` | Period status/permission/expiry | Local database/state write | [`grant_permission():64`](backend/app/company_periods.py#L64) |

### `backend/app/import_templates.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/import-template.csv` | Download a raw CSV template | A | `request: Request, bank_account_id: str \| None=None` | CSV bytes, attachment | Business read; request logging may write locally | [`csv_template():27`](backend/app/import_templates.py#L27) |
| GET `/api/import-template.xlsx` | Download a raw Excel template | A | `request: Request, bank_account_id: str \| None=None` | XLSX bytes, attachment | Business read; request logging may write locally | [`excel_template():32`](backend/app/import_templates.py#L32) |

### `backend/app/inbox.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/notifications` | List current/previous-month recipient notifications | A + recipient/window check | `request: Request, archived: bool=False` | {items,unread,archived,retention} | Business read; request logging may write locally | [`inbox():27`](backend/app/inbox.py#L27) |
| GET `/api/notifications/{identifier}` | Read one recipient-scoped notification | A + recipient/window check | `identifier: str, request: Request` | {id,subject,html_body,text_body,created,read_at,archived_at} | Business read; request logging may write locally | [`notification_detail():34`](backend/app/inbox.py#L34) |
| POST `/api/notifications/{identifier}/read` | Mark notification read | A + recipient/window check | `identifier: str, request: Request` | {read,archived} | Local database/state write | [`mark_read():55`](backend/app/inbox.py#L55) |
| POST `/api/notifications/{identifier}/unread` | Mark notification unread | A + recipient/window check | `identifier: str, request: Request` | {read,archived} | Local database/state write | [`mark_unread():57`](backend/app/inbox.py#L57) |
| POST `/api/notifications/{identifier}/archive` | Archive notification | A + recipient/window check | `identifier: str, request: Request` | {read,archived} | Local database/state write | [`archive():59`](backend/app/inbox.py#L59) |
| POST `/api/notifications/{identifier}/unarchive` | Restore archived notification | A + recipient/window check | `identifier: str, request: Request` | {read,archived} | Local database/state write | [`unarchive():61`](backend/app/inbox.py#L61) |

### `backend/app/main.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/health` | Read service/database-mode indicator | Public; bootstrap only while uninitialized | `` | {status,qbo_connected:false,database} | Business read; request logging may write locally | [`health():102`](backend/app/main.py#L102) |
| POST `/api/imports` | Validate and persist raw bank files | R | `manifest: Annotated[str, Form()], files: Annotated[list[UploadFile], File()]` | Public import manifest/status/files/errors/summary | Local database/state write | [`upload():107`](backend/app/main.py#L107) |
| GET `/api/imports/{identifier}` | Read validated/invalid import details | A | `identifier: str` | Public import manifest/status/files/errors/summary | Business read; request logging may write locally | [`get_import():172`](backend/app/main.py#L172) |
| POST `/api/runs` | Queue matching for validated import | R | `request: RunRequest` | {id,import_id,status,created,updated,error,attempts,summary?} | Local database/state write | [`create_run():175`](backend/app/main.py#L175) |
| GET `/api/runs/{identifier}` | Read matching job state/summary | A | `identifier: str` | Public run; summary when complete | Business read; request logging may write locally | [`get_run():182`](backend/app/main.py#L182) |
| GET `/api/runs` | List latest scoped matching jobs | A | `company: str='', customer_id: str='', status: Literal['queued', 'running', 'completed', 'failed'] \| None=None` | {items:[id,status,created,company,customer_id,file_count]} | Business read; request logging may write locally | [`list_runs():185`](backend/app/main.py#L185) |
| GET `/api/runs/{identifier}/transactions` | Read paginated filtered matching groups | A | `identifier: str, kind: Literal['Interbank', 'Intercompany'] \| None=None, status: Literal['all', 'matched', 'suggested', 'missing'] \| None=None, query: str='', account: str \| None=None, month: str \| None=None, page: int=Query(1, ge=1), page_size: int=Query(100, ge=1, le=250)` | {items:[{id,source,options}],total,page,page_size,focus_company,companies,source,customer_id} | Business read; request logging may write locally | [`transactions():203`](backend/app/main.py#L203) |
| GET `/api/runs/{identifier}/transactions/{transaction_id}` | Read one source/candidate group | A | `identifier: str, transaction_id: str` | {id,source,options} | Business read; request logging may write locally | [`transaction():213`](backend/app/main.py#L213) |
| GET `/api/runs/{identifier}/unclassified` | Read unclassified source rows | A | `identifier: str` | {items:[unclassified source rows]} | Business read; request logging may write locally | [`unclassified():221`](backend/app/main.py#L221) |
| GET `/api/runs/{identifier}/reviews` | Read decisions and history for a run | A | `identifier: str` | {items:source-ID keyed review map,history} | Business read; request logging may write locally | [`reviews():224`](backend/app/main.py#L224) |
| POST `/api/runs/{identifier}/reviews` | Save reviewed/held/rejected decision | R | `identifier: str, request: ReviewRequest` | Review record with decision/note/IDs/time/version | Local database/state write | [`review():231`](backend/app/main.py#L231) |
| GET `/api/runs/{identifier}/export.xlsx` | Export filtered matches/reviews to Excel | A | `identifier: str, kind: Literal['Interbank', 'Intercompany'] \| None=None, status: Literal['all', 'matched', 'suggested', 'missing'] \| None=None, query: str='', account: str \| None=None, month: str \| None=None, decisions_only: bool=False` | XLSX bytes; Interbank and Intercompany sheets | Business read/download + explicit local audit | [`export():238`](backend/app/main.py#L238) |

### `backend/app/notification_routes.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/admin/notifications` | Read notification-rule configuration | VMD | `request: Request` | {items,events,metrics,delivery} | Business read; request logging may write locally | [`rules():55`](backend/app/notification_routes.py#L55) |
| POST `/api/admin/notifications` | Create exception/notification rule according to source | M | `request: Request, body: RuleBody` | Public notification rule with parsed condition/recipients/version | Local database/state write | [`create():80`](backend/app/notification_routes.py#L80) |
| POST `/api/admin/notifications/preview` | Render email preview without sending | M | `request: Request, body: RuleBody` | {subject,html,text,preview_only:true} | Local HTML computation; no ledger write | [`preview():84`](backend/app/notification_routes.py#L84) |
| POST `/api/admin/notifications/{identifier}` | Update exception/notification rule according to source | M | `identifier: str, request: Request, body: RuleBody` | Updated public notification rule/version | Local database/state write | [`update():93`](backend/app/notification_routes.py#L93) |
| GET `/api/admin/notifications/deliveries` | Read notification delivery history | VMD | `request: Request, page: int=Query(1, ge=1)` | {items,total,delivery}; bodies omitted | Business read; request logging may write locally | [`deliveries():97`](backend/app/notification_routes.py#L97) |
| GET `/api/admin/notifications/deliveries/{identifier}/preview` | Read stored delivery HTML | VMD | `identifier: str, request: Request` | {subject,html} | Business read; request logging may write locally | [`delivery_preview():107`](backend/app/notification_routes.py#L107) |
| POST `/api/admin/notifications/deliveries/{identifier}/retry` | Requeue email delivery | M | `identifier: str, request: Request` | {message}; local email work requeued | Local database/state write | [`retry():115`](backend/app/notification_routes.py#L115) |

### `backend/app/preferences.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/preferences` | Read own profile/alert preferences | A | `request: Request` | {profile:{...,user_version},alerts,version,email_delivery_enabled:false} | Business read; request logging may write locally | [`preferences():99`](backend/app/preferences.py#L99) |
| POST `/api/preferences/profile` | Save own profile | R | `request: Request, body: Profile` | Full personal response: profile (with user_version), alerts, preference version and delivery flag | Local database/state write | [`profile():103`](backend/app/preferences.py#L103) |
| POST `/api/preferences/alerts` | Save own alert preferences | R | `request: Request, body: Alerts` | Full personal response: profile (with user_version), alerts, preference version and delivery flag | Local database/state write | [`alerts():107`](backend/app/preferences.py#L107) |
| GET `/api/settings/policy` | Read matching/future-posting policy | A | `request: Request` | {value,version,qbo_connected:false,date_window_days:2} | Business read; request logging may write locally | [`get_policy():129`](backend/app/preferences.py#L129) |
| POST `/api/settings/policy` | Save permitted policy settings | M | `request: Request, body: Policy` | {value,version} | Local database/state write | [`set_policy():133`](backend/app/preferences.py#L133) |
| GET `/api/settings/intercompany-accounts` | Read automatically generated company pairs and saved labels | A | `request: Request` | {value:[company pairs/account labels],version,automatically_generated:true} | Business read; request logging may write locally | [`get_mappings():137`](backend/app/preferences.py#L137) |
| POST `/api/settings/intercompany-accounts` | Save company-pair account labels | M | `request: Request, body: Mappings` | {value,version} | Local database/state write | [`set_mappings():154`](backend/app/preferences.py#L154) |

### `backend/app/qbo_routes.py`

| Method / route | Purpose | Auth | Parameters / body model | Response contract | Effect | Source function |
|---|---|---|---|---|---|---|
| GET `/api/qbo/companies/{company_id}` | Read per-company QBO connection/readiness/history | A | `company_id: str, request: Request` | {setup,connection,mappings,history,capabilities}; tokens excluded | Business read; request logging may write locally | [`status():48`](backend/app/qbo_routes.py#L48) |
| POST `/api/qbo/companies/{company_id}/authorize` | Start company-bound Intuit authorization | M | `company_id: str, request: Request` | {authorization_url} | Local state/audit write; returns Intuit browser URL | [`authorize():58`](backend/app/qbo_routes.py#L58) |
| GET `/api/qbo/callback` | Consume authorization and stage verified company identity | M + original valid OAuth session/state | `request: Request` | No-store HTML; sanitized message/popup completion | Local OAuth-state/token write + Intuit authorization POST + CompanyInfo GET | [`callback():81`](backend/app/qbo_routes.py#L81) |
| POST `/api/qbo/companies/{company_id}/confirm` | Confirm local-company/QBO realm association | M | `company_id: str, body: Confirm, request: Request` | {status:'connected'} | Local database/state write | [`confirm():127`](backend/app/qbo_routes.py#L127) |
| POST `/api/qbo/companies/{company_id}/disconnect` | Revoke OAuth and remove local connection/mappings | M | `company_id: str, request: Request` | {status:'disconnected'} | Local connection/link write + Intuit token revoke | [`disconnect():138`](backend/app/qbo_routes.py#L138) |
| POST `/api/qbo/companies/{company_id}/banks` | Read Bank accounts from confirmed QBO realm | R | `company_id: str, request: Request` | {items:[safe QBO Account fields]} | Intuit accounting GET; local audit write | [`banks():158`](backend/app/qbo_routes.py#L158) |
| POST `/api/qbo/companies/{company_id}/bank-mapping` | Save explicit QBO-to-local bank association | M | `company_id: str, body: BankLink, request: Request` | {status:'mapped'} | Intuit accounting GETs + local snapshot/mapping/audit write | [`map_bank():169`](backend/app/qbo_routes.py#L169) |
| POST `/api/qbo/companies/{company_id}/fetch` | Read supported QBO book legs into local snapshot | R | `company_id: str, body: FetchRequest, request: Request` | Snapshot metadata, entity_counts, rows without raw_entity | Intuit accounting GETs + local snapshot/mapping/audit write | [`fetch():194`](backend/app/qbo_routes.py#L194) |
| GET `/api/qbo/companies/{company_id}/fetches/{fetch_id}` | Read one company-scoped fetch snapshot | A | `company_id: str, fetch_id: str, request: Request` | Saved snapshot metadata/rows; failure details if applicable | Business read; request logging may write locally | [`fetch_detail():246`](backend/app/qbo_routes.py#L246) |

### Request-body model index

The field names/types below document schemas only; no actual submitted values, secrets or financial records are included. Pydantic constraints/defaults/validators remain authoritative in the cited files. Many writes require an `expected_version` to reject stale edits. Child models describe company metadata, bank metadata, team details, conditions and mapping pairs.

| Model | Base | Declared fields/types | Source |
|---|---|---|---|
| `ToolConnection` | BaseModel | name: str; status: Literal['not_connected', 'planned', 'manual_import', 'connected'] | [`admin_routes.py:16`](backend/app/admin_routes.py#L16) |
| `CompanyDetails` | BaseModel | notes: str; posting_start_date: str; posting_end_date: str; company_type: str; summary: str; inhouse_manager: str; outhouse_manager: str; customer_handler: str; manager: str; handled_by: str; contact_email: str; country: str; reporting_currency: str; qbo_realm_id: str; tools: list[ToolConnection] | [`admin_routes.py:21`](backend/app/admin_routes.py#L21) |
| `BankDetails` | BaseModel | feed_type: Literal['manual', 'bank_feed', 'api']; connection_status: Literal['not_connected', 'pending', 'active', 'error']; account_holder: str; manager: str; purpose: str; branch: str; swift_code: str; qbo_account_id: str; opened_date: str; closed_date: str; notes: str | [`admin_routes.py:49`](backend/app/admin_routes.py#L49) |
| `CompanyCreate` | BaseModel | code: str; name: str; legal_name: str \| None; aliases: list[str]; customer_id: str \| None; pseudoname: str; details: CompanyDetails | [`admin_routes.py:76`](backend/app/admin_routes.py#L76) |
| `CompanyUpdate` | BaseModel | name: str; legal_name: str \| None; aliases: list[str]; pseudoname: str; details: CompanyDetails; expected_version: int | [`admin_routes.py:87`](backend/app/admin_routes.py#L87) |
| `AccountCreate` | BaseModel | name: str; bank_name: str; last_four: str; account_type: Literal['Bank', 'Card']; currency: str \| None; ownership_verified: bool; pseudoname: str; details: BankDetails; account_number: str \| None; initial_status: Literal['active', 'inactive', 'closed'] | [`admin_routes.py:97`](backend/app/admin_routes.py#L97) |
| `AccountUpdate` | BaseModel | name: str; bank_name: str; currency: str \| None; ownership_verified: bool; pseudoname: str; details: BankDetails; account_number: str \| None; expected_version: int | [`admin_routes.py:111`](backend/app/admin_routes.py#L111) |
| `StatusChange` | BaseModel | status: Literal['active', 'paused', 'inactive', 'closed']; reason: str; expected_version: int | [`admin_routes.py:123`](backend/app/admin_routes.py#L123) |
| `UserCreate` | BaseModel | username: str; display_name: str; password: str; role: Literal['viewer', 'reviewer', 'manager', 'developer']; email: str; team: TeamDetails | [`admin_routes.py:130`](backend/app/admin_routes.py#L130) |
| `CustomerBody` | BaseModel | notes: str; name: str; pseudoname: str; contact_name: str; email: str; expected_version: int \| None | [`admin_routes.py:140`](backend/app/admin_routes.py#L140) |
| `UserDetails` | BaseModel | display_name: str; email: str; team: TeamDetails; expected_version: int | [`admin_routes.py:238`](backend/app/admin_routes.py#L238) |
| `RoleChange` | BaseModel | notes: str; role: Literal['viewer', 'reviewer', 'manager', 'developer']; expected_version: int | [`admin_routes.py:261`](backend/app/admin_routes.py#L261) |
| `Login` | BaseModel | username: str; password: str | [`auth_routes.py:14`](backend/app/auth_routes.py#L14) |
| `Bootstrap` | Login | username: str; display_name: str; password: str | [`auth_routes.py:19`](backend/app/auth_routes.py#L19) |
| `ExceptionBody` | BaseModel | name: str; source_account_id: str; target_account_id: str; action: Literal['require_note', 'require_manager', 'block', 'warn']; condition: Literal['any', 'amount_above', 'amount_below', 'description_contains']; threshold: float; keyword: str; direction: Literal['one_way', 'both']; active: bool; notes: str; expected_version: int | [`bank_exceptions.py:16`](backend/app/bank_exceptions.py#L16) |
| `PermissionBody` | BaseModel | reason: str; expected_version: int; revoke: bool | [`company_periods.py:57`](backend/app/company_periods.py#L57) |
| `Condition` | BaseModel | metric: Literal['event', 'missing_count', 'suggestion_count', 'maximum_amount', 'transaction_amount']; operator: Literal['gt', 'gte', 'lt', 'lte', 'eq', 'ne']; threshold: float | [`notification_routes.py:17`](backend/app/notification_routes.py#L17) |
| `RuleBody` | BaseModel | notes: str; name: str; active: bool; customer_id: str \| None; company_id: str \| None; event_type: str; condition: Condition; recipients: list[str]; subject: str; expected_version: int \| None | [`notification_routes.py:24`](backend/app/notification_routes.py#L24) |
| `Profile` | BaseModel | display_name: str; email: str; timezone: Literal['UTC', 'America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Asia/Kolkata']; date_format: Literal['MM/DD/YYYY', 'DD/MM/YYYY', 'YYYY-MM-DD']; landing_status: Literal['all', 'matched', 'suggested', 'missing']; expected_version: int; expected_user_version: int \| None | [`preferences.py:18`](backend/app/preferences.py#L18) |
| `Alerts` | BaseModel | digest: bool; stale: bool; failures: bool; approvals: bool; digest_time: str; stale_days: int; expected_version: int | [`preferences.py:29`](backend/app/preferences.py#L29) |
| `Policy` | BaseModel | review_threshold: int; intrabank_method: Literal['transfer', 'journal']; intercompany_method: Literal['paired_journal']; second_approval: bool; approval_limit_cents: int; block_closed: Literal[True]; auto_post: Literal[False]; expected_version: int | [`preferences.py:40`](backend/app/preferences.py#L40) |
| `Mapping` | BaseModel | company_a: str; company_b: str; account_a: str; account_b: str | [`preferences.py:52`](backend/app/preferences.py#L52) |
| `Mappings` | BaseModel | pairs: list[Mapping]; expected_version: int | [`preferences.py:59`](backend/app/preferences.py#L59) |
| `Confirm` | BaseModel | realm_id: str | [`qbo_routes.py:122`](backend/app/qbo_routes.py#L122) |
| `BankLink` | BaseModel | qbo_account_id: str; bank_account_id: str | [`qbo_routes.py:163`](backend/app/qbo_routes.py#L163) |
| `FetchRequest` | BaseModel | start_date: date; end_date: date; qbo_account_ids: list[str] | [`qbo_routes.py:187`](backend/app/qbo_routes.py#L187) |
| `FileMetadata` | BaseModel | company: str; role: Literal['raw']; bank_account_id: str \| None; account: str \| None; account_type: Literal['Bank', 'Card', 'Unknown']; currency: str; ownership_verified: bool | [`schemas.py:6`](backend/app/schemas.py#L6) |
| `ImportManifest` | BaseModel | focus_company: str; files: list[FileMetadata] | [`schemas.py:23`](backend/app/schemas.py#L23) |
| `RunRequest` | BaseModel | import_id: str; date_from: date \| None; date_to: date \| None; supplement_categorized: bool | [`schemas.py:43`](backend/app/schemas.py#L43) |
| `ReviewRequest` | BaseModel | transaction_id: str; candidate_id: str; decision: Literal['Reviewed', 'Held for review', 'Candidate rejected']; note: str; expected_version: int | [`schemas.py:57`](backend/app/schemas.py#L57) |
| `TeamDetails` | BaseModel | assignment_mode: Literal['all', 'selected']; company_ids: list[str]; posting_mode: Literal['none', 'unlimited', 'limited']; posting_limit_cents: int \| None; posting_currency: str; notes: str; job_title: str | [`team.py:11`](backend/app/team.py#L11) |

`Bootstrap` also inherits username/password fields from `Login`. Secret field **names** are schema documentation, not secret values.

### Framework-generated and historical routes

FastAPI also exposes `/openapi.json`, `/docs`, `/docs/oauth2-redirect` and `/redoc`; these are listed as public by middleware. Public setup/login routes are exceptions to normal sign-in requirements. The OAuth callback is **not** anonymous: the signed-in Manager/session must still be valid.

The historical `qbo_sprint1/main.py` is a separate unauthenticated SQLite prototype and should not be exposed as the current service. Its declarations are listed for completeness, not recommended for production use:

| Historical method/route | Parameters | Source |
|---|---|---|
| GET `/health` | `` | [`health():71`](qbo_sprint1/main.py#L71) |
| POST `/companies` | `item: Company` | [`add_company():73`](qbo_sprint1/main.py#L73) |
| GET `/companies` | `` | [`companies():81`](qbo_sprint1/main.py#L81) |
| POST `/banks` | `item: Bank` | [`add_bank():84`](qbo_sprint1/main.py#L84) |
| GET `/banks` | `` | [`banks():93`](qbo_sprint1/main.py#L93) |
| POST `/mappings` | `item: Mapping` | [`add_mapping():96`](qbo_sprint1/main.py#L96) |
| GET `/mappings` | `` | [`mappings():106`](qbo_sprint1/main.py#L106) |
| POST `/imports/csv` | `file: UploadFile=File(...)` | [`import_csv():111`](qbo_sprint1/main.py#L111) |
| GET `/transactions` | `company_code: str \| None=None, limit: int=100` | [`transactions():152`](qbo_sprint1/main.py#L152) |
| GET `/audit-logs` | `limit: int=100` | [`audit_logs():161`](qbo_sprint1/main.py#L161) |

The older prototype has its own `companies`, `bank_accounts`, `intercompany_mappings`, `import_batches`, `bank_transactions` and `audit_logs` SQLite tables defined in `init_db()`. They are **not** additional tables in the active MySQL model. Its per-bank fingerprint unique constraint is a prototype import policy, not evidence that the current engine has global cross-run deduplication.

## 13. Security Findings

| Area | Evidence / current protection | Risk / recommendation |
|---|---|---|
| Credentials | `settings.py`, `qbo_client.configuration()`, `.env.example`; secrets remain server-side | Actual file permissions, deployment secret manager and key backup/rotation are UNKNOWN; do not copy credentials into frontend environment variables |
| Password/session | `auth.py` PBKDF2-SHA256 with salt/600,000 iterations, session hashes/expiry, login-failure throttling; `auth_routes.py` HttpOnly/Lax cookie, Secure on HTTPS | Verify proxy/TLS scheme handling; existing privileged role grants and recovery policy need operational review |
| OAuth state | User/session/company/environment binding, 10-minute expiry, one-time consume, realm checks | Needs real callback-host/browser acceptance; failures should be monitored without logging codes |
| OAuth encryption | Fernet ciphertext in `qbo_connections`, independent environment key | Encrypting tokens does not encrypt transaction payloads or backups; rotation/re-encryption tooling absent |
| Company isolation | Same-company bank mapping, cross-customer import rejection, snapshot/company association | Workspace reads are not per-company authorization; add server-enforced membership if tenant/customer isolation is required |
| Role separation | `permissions.py`, route helpers; Viewer read-only settings, Reviewer fetch/review, Manager connections, Developer request logs | UI company assignments/posting limits are not security enforcement for posting or company resources |
| Input/API | Pydantic, bound SQL parameters, typed dates, allowed entity list, fixed Intuit hosts, bank/version checks | No general distributed request-rate limiter or asynchronous QBO sync orchestrator identified |
| Uploads | Body/file/archive size gates, Defender fail-closed scan, hash checks | Windows scanner dependency; test scanner double is not production health evidence |
| Audit/logging | `audit.event()`, request IDs, filtered secrets, callback query removal, run/review events | DB-admin edits remain possible; reverse-proxy/CDN logs need independent redaction and retention; not a tamper-proof external audit ledger |
| Financial retention | Upload bytes and raw QBO entity payloads retained in DB/local run artifacts | Define access, retention, deletion, backups and at-rest protections; no deployment-wide controls verified |
| API permission scope | App implements read-only ledger calls | Intuit Accounting OAuth scope is broader; enforce write service isolation before any future expansion |

Additional implementation observations:

- `registry.py:150 change_status()` returns the raw bank row for bank status updates rather than `account_public()`. Its response can contain the encrypted bank-number field even though normal bank reads/create/edit responses omit it. This is unnecessary ciphertext exposure to a privileged client, not evidence that a plaintext number or OAuth token was exposed. Route the response through the public serializer in a future fix and add a regression test. No code was changed here.
- `/api/health` and `/api/settings/policy` return a fixed `qbo_connected=False`. They are **not authoritative connection-health checks**; use the per-company QBO status endpoint.
- `Storage.initialize()` checks presence of an Alembic version table, not that the database is at the newest required revision. Migration readiness must be checked operationally.
- The callback presents errors in a sanitized HTML page with default HTTP 200. Monitoring cannot infer every OAuth failure from HTTP status alone; dedicated failed-authorization telemetry would improve visibility.
- Some preflight QBO failures have request logs but not a `qbo_fetches` attempt row. Fetch history is not yet a comprehensive scheduler/attempt log.
- `activity.entries()` loads history/audits into memory before filtering/paging; large-scale volume and log visibility require review.

No exploitation, secret inspection or security configuration change was performed.

## 14. Functionality Status Matrix

Only the requested six labels are used below. **IMPLEMENTED BUT UNTESTED** means this review found implementation but did not execute it; test coverage is identified separately. It does not deny prior development checks. **WORKING AND VERIFIED** is reserved for an evidenced execution/acceptance result and is not newly assigned by static inspection.

| Feature | Status | Relevant files | Test evidence inspected | Limitation / next action |
|---|---|---|---|---|
| QBO OAuth lifecycle | IMPLEMENTED BUT UNTESTED | `qbo_routes.py`, `qbo_client.py` | `test_qbo_live.py` state/encryption/session/revoke cases | Perform authorized real-company acceptance |
| Multiple company connections | IMPLEMENTED BUT UNTESTED | Connection model, status/realm checks | Wrong-realm/duplicate-realm test cases | Verify separate production consents |
| All-company continuous synchronization | NOT IMPLEMENTED | No coordinator/CDC/webhook job identified | None identified | Define refresh schedule, checkpoints and deletions |
| QBO Bank records | IMPLEMENTED BUT UNTESTED | `discover`, `map_bank` | Mapping/permissions/pagination cases | Verify actual Account IDs and currencies |
| Full COA/ledger-ID mapping | PARTIALLY IMPLEMENTED | Bank-only query, internal COA evidence, label preferences | Mapping/preview tests | Retrieve and validate required non-bank account IDs/types |
| Recorded transaction retrieval | IMPLEMENTED BUT UNTESTED | `fetch`, `bank_legs`, fetch model | Eight-entity sign, failure, snapshot tests | Check real entity coverage against QBO reports |
| Pending bank-feed retrieval | BLOCKED BY PLATFORM LIMITATION | No supported Accounting API path | No native queue acceptance evidence | Establish authorized alternative source |
| Native banking suggestions/actions | BLOCKED BY PLATFORM LIMITATION | No QBO Banking reader/executor | None identified | Keep separate from local suggestions |
| Direct-bank connector | NOT IMPLEMENTED | No active connector identified | None identified | Assess independent consent/provider |
| QBO Banking browser automation | NOT IMPLEMENTED | CDP scripts are application QA only | QA does not test QBO Banking | Obtain permission and feasibility evidence before any pilot |
| Raw intercompany matching | IMPLEMENTED BUT UNTESTED | Engine/load/review services | `test_engine.py`, `test_api.py`, raw-import tests | Revalidate representative operational datasets |
| Split/partial/fee/FX matching | NOT IMPLEMENTED | Exact opposite/known-currency gates | No general allocation engine | Preserve manual handling; design explicit allocations |
| Accounting-purpose mapping | PARTIALLY IMPLEMENTED | Preferences, `accountingEntry.js` | Accounting preview/settings tests | Purpose/direction/ledger IDs and server validation |
| Local review workflow | IMPLEMENTED BUT UNTESTED | `save_review`, periods/exceptions | Conflict/roles/period tests | Keep review distinct from posting authorization |
| QBO ledger write-back | NOT IMPLEMENTED | GET-only accounting client | No write acceptance tests | Durable posting/verification design first |
| Duplicate detection | PARTIALLY IMPLEMENTED | Raw identity flags, reservations, QBO leg hashes | Engine/review/normalizer tests | Add cross-source/run economic identity and posting idempotency |
| Audit and request logs | IMPLEMENTED BUT UNTESTED | Audit/logging/activity modules | Admin/API/QBO redaction tests | Retention, scale and external immutability |
| Dashboard and Excel reporting | IMPLEMENTED BUT UNTESTED | Dashboard/metrics/exports | Frontend metrics and API export tests | Correctly scoped matching metrics, not consolidated GL balances |
| Intercompany balance reconciliation | NOT IMPLEMENTED | No balance/settlement model | None identified | Opening/activity/closing balances and clearing exceptions |
| Production credential/deployment readiness | UNKNOWN | Configuration code only inspected | No live checks performed | Operator verification without revealing secrets |

Most API tests use isolated SQLite; real MySQL coverage is opt-in and must use a disposable `_test` database. `backend/tests/conftest.py` substitutes a scanner double. QBO tests substitute Intuit responses. This review did not run either test suite, migrations or browser scripts.

## 15. Technical Gaps

| Target step | Reusable implementation | Missing change / dependency | Risk and required validation |
|---|---|---|---|
| 1. Connect every company | OAuth/realm model, popup, confirmation | Complete production setup/consent and acceptance per realm | Wrong company/token; verify CompanyInfo/realm, refresh/revoke |
| 2. Retrieve pending banking | File parser/registry; no native API feed | Authorized bank export/direct-bank source or separately permitted assisted workflow | Lost/duplicated/corrected events; verify source IDs and original text |
| 3. Centralize pending rows | Customer/company context, tables, import/run storage | Unified provenance-aware ingestion and incremental source records | Booked vs pending confusion and access leakage; reconcile counts and scope |
| 4. Pair intercompany movements | Existing cents/date/reference engine | Source adapters, calibrated edge cases and optional allocation model | False matches/duplicate amounts; labelled datasets and reservations |
| 5. Suggest accounting treatment | Company-pair labels, preview | Typed per-realm ledger IDs, purpose/direction/currency policies | Balanced but wrong entries; accountant-approved scenarios |
| 6. Accountant approval | Versioned reviews, notes, exception gates | Distinct reviewed/approved-to-post states; second-approval enforcement | Stale approval after data/mapping changes; concurrency and role tests |
| 7. Post supported entries | Worker/transaction/audit infrastructure | Separate durable QBO write service with explicit approval | No distributed transaction across realms; partial success/timeouts/sandbox tests |
| 8. Prevent duplicate posting | Within-run identity/reservation, QBO leg hashes | Persistent economic-event/operation identity and read-before-write | Blind retries or later feed acceptance duplicates; timeout/retry tests |
| 9. Verify results | Existing accounting GET client | Posted entity IDs/SyncTokens/receipts and read-back comparison | API success not business correctness; compare account, date, amount, currency |
| 10. Reconcile balances | Exception framework and reporting UI | Due-to/from balance snapshots, settlement/period allocations | Timing/FX/opening differences; independent balance tie-outs |

Other notable gaps: no complete normalized QBO category comparison; last-four-based local uniqueness can conflict with real banks; QBO fetches are synchronous and bounded; large JSON snapshots and memory-side filtering need scale limits; root README contains older import instructions inconsistent with raw-only current endpoints. Historical plans/HTML must not override active code evidence.

## 16. Recommended Architecture

### Approach A — Official Accounting API plus structured bank imports

**Recommended near-term path.** Keep uploaded raw bank movements as unresolved-source evidence and QBO reads as existing-book evidence. Reuse current components; add a controlled bridge with explicit provenance rather than feeding booked snapshots as raw rows.

| Dimension | Assessment |
|---|---|
| Feasibility/reliability | Highest immediate fit; depends on complete, stable exports and live API acceptance |
| Pending access | Only what the authorized user exports; not direct native For review API access |
| Native Banking actions | Still completed in QBO by accountants; creating an entity is not native review |
| Security/maintenance | Familiar validation and supported API boundaries; protect retained exports/tokens |
| Duplicate risk | Requires raw-vs-booked identity checks and clear handoff before feed acceptance |

### Approach B — Permitted browser-assisted QBO Banking workflow

**Conditional feasibility, no implementation or permission established.** A future user-assisted workflow could inspect or assist the actual Banking screen only if the relevant terms/permissions and technical access are explicitly established. Existing CDP QA is not a reusable authenticated QBO business connector by itself.

| Dimension | Assessment |
|---|---|
| Feasibility/reliability | Requires authorized pilot; fragile to UI changes, localization, session expiry and timing |
| Pending access | May be visible to an authorized human session; automated extraction is unverified |
| Native Banking actions | Could only be assessed in a permitted supervised pilot; not guaranteed or implemented |
| Security/maintenance | Sensitive browser session; never bypass MFA/CAPTCHA or copy session credentials; high maintenance |
| Duplicate risk | Screen staleness, retries and submission ambiguity require stable evidence and human confirmation |

Do not select this approach merely because the Accounting API lacks a feature. Permission and a recoverable supervised design are dependencies, not assumptions.

### Approach C — Supported APIs + independently sourced bank data + approvals

**Recommended strategic direction if continuous unresolved-source visibility is essential.** Add an independently authorized bank-data source, use QBO API reads for book evidence and account identities, reuse matching/reviews, and introduce writes only after approval/idempotency are mature.

| Dimension | Assessment |
|---|---|
| Feasibility/reliability | Technically plausible; depends on bank coverage, consent, update/deletion semantics and cost |
| Pending access | Can provide independent posted/pending bank movements; these are not identical to QBO's For review queue/status |
| Native Banking actions | Not supplied by the bank provider or Accounting API; retain an accountant handoff |
| Security/maintenance | Additional consent, provider secrets, scope, monitoring and reconciliation obligations |
| Duplicate risk | Higher source-merging complexity; persistent economic IDs, provenance and booked checks are essential |

Proposed extension, not implemented:

```text
Authorized raw/export/direct-bank movements ─┐
                                           ├→ provenance + stable identity → existing engine
QBO recorded-book evidence + ledger IDs ────┘                 ↓
                                                   review / approval state
                                                            ↓
                                             durable per-realm posting operations
                                                            ↓
                                                API receipts + read-back
                                                            ↓
                                                balance reconciliation
```

Preserve the separate representations of unresolved bank movement, already-booked record, proposed pair, accountant review, posting authorization and confirmed accounting result. They must not share one ambiguous “matched/approved” flag.

## 17. Implementation Dependencies

No phase was implemented during this review.

| Priority / phase | Likely code areas | Dependencies | Acceptance gate |
|---|---|---|---|
| P0: Stabilize live read | QBO client/routes/UI, connection tests | Developer app, production consent, callback hosts and encryption-key backup | Real company/bank/date sample, correct signs/IDs/currency and report coverage |
| P0: Decide unresolved source | Import adapter or new bank provider service | User-approved source, permissions and operational export process | Original text/IDs, corrections/deletions, duplicate and coverage checks |
| P1: Resource isolation/ingestion | Permissions, registry, storage, migration, source models | Trusted membership definition and source identity policy | No customer leakage; idempotent repeat ingestion |
| P1: Unified evidence and matching | Engine adapters, matching/reference logic, result/UI types | Source separation and representative datasets | Duplicate/ambiguous/cross-stage regression and source traceability |
| P1: Mapping and approvals | Preferences, ledger-ID model, review service, preview UI | Accountant-approved accounting purposes and role policy | Typed reciprocal entries, period/currency checks and stale-approval rejection |
| P2: Write-back | New posting service/operation tables, worker, QBO transport | Explicit posting authorization and existing-book dedup checks | Sandbox retry/timeout/partial-success/reversal tests, then limited authorized production pilot |
| P3: Reconciliation/reporting | Balance snapshots, settlements, reporting services/UI | Reliable ledger IDs, posting receipts and period policy | Opening + movement = closing; reciprocal balances and explained exceptions |

Production rollout also needs migration-path tests, least-privilege DB users, verified backups/restore, retention/encryption procedures, secret rotation, proxy callback redaction, monitoring and appropriate synchronous/asynchronous workload limits.

## 18. Open Technical Questions

1. Is the immediate source of truth raw bank movements, the QBO For review queue, or records already saved in the books?
2. Which actual company/realm/bank/date range is authorized for the first live read? Has the developer app been production-enabled?
3. If native pending-feed access is essential, which authorized export/independent-bank option is acceptable? Is any separately permitted browser-assisted workflow available?
4. Do customer/company assignments need to enforce confidentiality, or is every signed-in role trusted across the workspace?
5. Which exact QBO ledger IDs/types represent loans, clearing, due-to/from, reimbursements and capital activity on each side? How does direction change the account?
6. How are source corrections/deletions, same-day repeated amounts, same-last-four banks, split transfers, fees, FX and reversals represented?
7. What distinct states define reviewed, second-approved, approved-to-post, posted, verified and reconciled?
8. When one company's write succeeds and the other fails, who approves retry versus reversal/compensation?
9. What constitutes duplicate economic activity across file imports, linked QBO entities, fetch snapshots and later Banking acceptance?
10. What are the required data retention, backup, deployment/TLS, scheduling, scale and financial close policies?

**Technical conclusion:** current code is a useful matching/review foundation plus read-only QBO integration plumbing. Pending-source access, typed accounting policy, posting safety and balance reconciliation remain separate engineering milestones. Preserve existing behaviour and verify each dependency before enabling financial automation.
