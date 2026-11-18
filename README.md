# AccuVelocity Bank Reconciliation

**Version 1.0.0** - all functionality implemented through 18 November 2026. See [Changelog and versioning policy](CHANGELOG.md).

**One-command setup and launch:** run `py setup.py` from this folder. See [Setup and user administration](SETUP.md) for database creation, first-user setup, normal startup, password recovery and account lifecycle controls.

For a business-readable explanation of every dashboard tile, file selection, saved counterpart sources, matching and new-company/bank onboarding, open **How this works** in the application sidebar, or read [How Transfer Desk works](APPLICATION_FLOW_EXPLAINED.md).

A React review interface backed by FastAPI and a shared Python matching engine. Upload raw transactions by registered company/bank, run matching, review both bank entries, and download Excel. Internal notebook/reference workflows also support categorized/COA evidence. No QBO posting occurs.

The transaction workspace was cleared for a fresh start on 18 November 2026 at the owner's request. Companies, banks, users and settings remain; uploaded files, matching results, reviews and old activity/notification history start empty. Original source files are unchanged. Upload your own bank files to begin; there is no automatic preload. Saved counterpart files become available only after new validated uploads. See [Real-data workflow and company-wise bank inventory](REAL_DATA_WORKFLOW.md) for the original source inventory and matching rules.

An optional **offline pending JSON bridge** is available under Import bank files. Its unpacked Chrome extension transports user-selected, authorized JSON to local pending-observation staging and the existing matcher. It does not collect live QBO data or post to QBO. See [Pending bridge installation, Windows CMD commands and security limits](QBO_PENDING_SYNC_SETUP.md).

## Customer access and readiness

See [Customer access](CUSTOMER_ACCESS.md) for assigning customers to Viewers and Reviewers. Managers and Developers have all-customer access. See [Application audit and remaining work](APPLICATION_READINESS_AUDIT.md) for verified checks, deployment limits and the extension location.

## Administration and database

The app now uses MySQL and Viewer, Reviewer, Manager and Developer sign-ins. Open the app and create your first Manager, then use **Settings > Companies & banks** to add/edit companies and their bank accounts or pause/resume them. Existing project records have been preserved in MySQL.

See [ADMIN_AND_DATABASE.md](ADMIN_AND_DATABASE.md) for all fields, pause behaviour, database tables, logging, access controls, migration and verification.

Detailed commands: [backend README](backend/README.md) and [frontend README](frontend/README.md). The configured MySQL server must be running.

## Start the backend (terminal 1)

```powershell
cd C:\Customer\REAL\QBO
./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
./.venv/Scripts/python.exe -m backend.manage migrate
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

If `.venv` does not exist, create it first with `py -m venv .venv`. Installing requirements is needed on first setup and after dependency changes. Uvicorn starts the single background worker automatically. Leave this terminal open.

## Start the frontend (terminal 2)

```powershell
cd C:\Customer\REAL\QBO\frontend
npm install
npm run dev -- --port 5173 --strictPort
```

Open **http://127.0.0.1:5173/**. Do not open `index.html` directly. Press **Ctrl+C** in each terminal to stop its service. Use Node 22.12+ (Node 24 is used here) and Python 3.11+ (3.13 is used here).

The frontend expects the backend at `http://127.0.0.1:8000`. To change it, copy `frontend/.env.example` to `frontend/.env.local`, edit `VITE_API_BASE_URL`, and restart Vite. If changing the frontend port/origin, set `QBO_FRONTEND_ORIGINS` before starting the backend. Defaults allow port 5173 on localhost and 127.0.0.1.

## Use the app

1. Sign in. In Settings, Companies & banks, add or resume companies and register their banks. Confirm ownership and currency where known.
2. Open Import bank files. The header company is the company to review. Select the bank that owns the file and add one raw CSV/XLSX/XLS per bank. A supplied Account column must agree with that selection.
3. To include related-company transactions, switch the header company and add that company's bank files. Existing queued files retain their original company/bank. Return to your review company before starting.
4. Click **Find transfers**. Upload, virus scan, format validation, worker matching and navigation to Transfers happen in one cycle. Optional **Upload & check files** lets you inspect validated row counts first. Invalid files stay on Import with correction messages.
5. Review Interbank and Intercompany results. A run containing only intercompany results opens that populated tab. Company-period permission and bank-pair exception checks still apply.
6. Open Review to compare Money out / Money in, all candidate suggestions, collapsible evidence and the proposed accounting entry. Save Mark reviewed, Keep for review or Reject candidate. Incompatible reviewed pairs and stale edits are blocked; no QBO entries are posted.
7. Download Excel for the filtered result view. The workbook contains Interbank and Intercompany sheets with source/counterpart fields, scores, explanations and saved reviews.

Unclassified transfer-related entries remain visible below the table. Missing counterparts are shown without invented transaction details. Ordinary non-transfer payments are not forced into transfer pairs.

See [MATCHING_CYCLE_VERIFICATION.md](MATCHING_CYCLE_VERIFICATION.md) for the completed cycle, regression checks and existing-data audit.

## Run checks

From the project root:

```powershell
./.venv/Scripts/python.exe -m pytest backend/tests -q
```

From `frontend`:

```powershell
npm test
npm run build
```

The build is written to `frontend/dist`; `npm run preview` serves it locally. The current application reads API results, not a bundled customer-data snapshot.

## Notebook

The notebook calls the same engine as the API; no Jupyter kernel is started for uploaded matching jobs. Install notebook dependencies and regenerate/execute it from the root:

```powershell
./.venv/Scripts/python.exe -m pip install -r notebooks/requirements.txt
./.venv/Scripts/python.exe notebooks/build_notebook.py
./.venv/Scripts/python.exe notebooks/finish_suggestions.py
```

Configure local source folders in `notebooks/workflow_cells.py`, then rebuild. This local notebook convenience does not supply fallback files to API jobs. The notebook creates the explained Excel review plus a manifest; the API requires explicit uploads.

## Storage and scope

MySQL database **qbo_transfer_desk** on the server configured in `backend/.env` (currently port **3306**) stores registry settings, original uploads, normalized observations, results, users, reviews and audit/request logs. Connection configuration is in ignored `backend/.env`. The pre-existing MySQL80 service is unchanged. Local working files and rotating operational logs live under `QBO_DATA_DIR` (default `backend/data/service/`).

This is a shared local workspace with Viewer, Reviewer, Manager and Developer roles. No QBO posting occurs. See [ADMIN_AND_DATABASE.md](ADMIN_AND_DATABASE.md) for database lifecycle, backups/migration notes and verified limits.
