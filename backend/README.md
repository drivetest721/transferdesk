# Transfer Desk backend

Run these PowerShell commands from the project root. Python 3.11+ and a running MySQL server are required; this machine uses Python 3.13 and MySQL80 on port 3306.

## First setup

If the virtual environment does not exist:

```powershell
cd C:\Customer\REAL\QBO
py -m venv .venv
```

Install dependencies:

```powershell
cd C:\Customer\REAL\QBO
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

If `backend/.env` is missing, copy `backend/.env.example` to it. Keep an existing `.env`: it contains your private database, encryption and email configuration. Set `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`. The current database name is `qbo_transfer_desk`. When `MYSQL_USER` is filled, these fields take priority over `QBO_DATABASE_URL`.

The configured MySQL server must be running before starting the backend. If needed, start MySQL80 from Windows Services. The optional `backend.local_mysql` helper controls only the older isolated instance on port 3307; it is not required for the current port 3306 configuration.

## Run the backend

Use terminal 1:

```powershell
cd C:\Customer\REAL\QBO
.\.venv\Scripts\python.exe -m backend.manage migrate
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

API: http://127.0.0.1:8000. Health check: http://127.0.0.1:8000/api/health. API documentation: http://127.0.0.1:8000/docs.

Uvicorn starts and stops its matching/email worker automatically. Leave the terminal open. Press **Ctrl+C** to stop the backend and its worker. Run migrations after pulling schema changes; they preserve existing records and convert legacy roles.

## Roles

| Role | Access |
| --- | --- |
| Viewer | Read transfers and activity, inspect counterparts, download Excel, edit own profile. |
| Reviewer | Viewer access plus import files, run matching and save transfer reviews. |
| Manager | Reviewer access plus customer/company/bank administration, team, workspace settings, notifications and audit history. |
| Developer | Manager access plus technical request logs and managing Developer access. |

Existing Admin users migrate to Manager; Accountants migrate to Reviewer. Roles are enforced by API middleware and endpoint checks. Team role changes are versioned, audited and revoke the affected user's sessions. You cannot change your own role or remove the final active manager/developer. QBO posting/undo is not implemented for any role.

A Manager can create Viewer, Reviewer and Manager users. Only a Developer can assign or modify Developer access. To create the initial Developer locally, run the following from another terminal; credentials are prompted privately:

```powershell
cd C:\Customer\REAL\QBO
.\.venv\Scripts\python.exe -m backend.manage create-developer
```

## Data and emails

MySQL stores original uploads, matching observations/results, users, reviews, settings and audit history. The shared matching algorithm is in `backend/app/engine/`; Uvicorn does not start Jupyter. Full bank numbers require the protected `QBO_BANK_DATA_KEY`; preserve that key with backups. SMTP settings in `.env` enable event-triggered HTML emails. Without SMTP, notifications remain queued.

See [ADMIN_CHANGES.md](../ADMIN_CHANGES.md) and [ADMIN_AND_DATABASE.md](../ADMIN_AND_DATABASE.md) for details. Selectors scope work within a shared workspace; they are not per-customer user access grants.

## Verification

```powershell
cd C:\Customer\REAL\QBO
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Real MySQL integration testing requires an explicit disposable `QBO_TEST_DATABASE_URL` whose database name ends in `_test`. That test resets its schema; never use the application database.
