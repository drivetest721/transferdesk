# QBO Transfer Desk

A React review interface backed by FastAPI and a shared Python matching engine. Upload raw transactions by company, add categorized/COA evidence, run matching, review both bank entries, and download Excel. No QBO posting occurs.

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

1. Sign in. In **Settings > Companies & banks**, add or resume companies and register their accounts. Then open **Import bank files** and choose the company to review.
2. Choose the company and contents for each group of files: Raw transactions, Categorized transactions, or Chart of accounts. Select CSV/XLSX/XLS files. Each selected company needs raw inputs.
3. Choose an active registered bank account for each transaction file. Your manager manages account ownership and currency. Leading zeros are preserved, and no currency is assumed.
4. Click **Find transfers**. Files are checked and matching starts automatically when they are valid. Any file/row errors appear next to the upload. Invalid imports cannot be matched.
5. Review the results under **Interbank** and **Intercompany**. Use the status filters to focus on matches, suggestions or missing entries. Open **Imported files and account coverage** when you need coverage details. The run is stored and can be recovered after refreshing the browser.
6. Open **Review** to compare source/counterpart details and all qualifying suggestions. Record a note and choose Mark reviewed, Keep for review, or Reject candidate. Incompatible reviewed pairs and stale edits are blocked. Reviewing does not change the algorithm's original result or post anything.
7. Click **Download Excel** for the current filtered view, or **Download review Excel** from Review decisions. Both use Interbank and Intercompany sheets with separate source/counterpart columns, scores, colours, explanations, coding flags and review notes.

Transfers whose company/account classification is still unknown are retained in a separate section below the table. They are not forced into either Excel sheet. A known account with a missing bank entry is shown without inventing transaction details.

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
