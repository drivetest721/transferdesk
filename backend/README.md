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

Existing Admin users migrate to Manager; Accountants migrate to Reviewer. Roles are enforced by API middleware and endpoint checks. Team role changes are versioned, audited and revoke the affected user's sessions. Managers can assign and change all four roles, including Developer and their own role; removing the final active manager/developer is blocked. Changing your own role requires signing in again. QBO posting/undo is not implemented for any role.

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

## Team information

Migration `0005_team_details` adds canonical user email and team metadata, preserving existing profile emails. Team contact details, company responsibility assignments and future posting preferences are versioned and audited. My profile and Team use the same email value. Assignments are responsibilities, not per-company security boundaries; existing role-based workspace access is unchanged. No QBO posting is enabled by saving a limit. See [REFERENCE_UI_COMPARISON.md](../REFERENCE_UI_COMPARISON.md).


Notification inbox: the header bell opens `#notifications`. Alerts whose recipient matches the signed-in user's email appear there even if SMTP delivery is pending or failed. Read receipts are persisted per user; the bell refreshes every 30 seconds and on window focus. A Manager can create event rules under Settings > Notifications. Rules addressed only to other email addresses do not appear in your inbox. MySQL migration `0006_notification_reads` adds read receipts.

Email configuration accepts either the `SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASSWORD/SMTP_FROM/SMTP_STARTTLS/SMTP_SSL` group or the `MAIL_SERVER/MAIL_PORT/MAIL_USERNAME/MAIL_PASSWORD/MAIL_FROM/MAIL_TLS/MAIL_SSL` group. A populated SMTP_HOST selects the SMTP group; otherwise MAIL_SERVER selects the MAIL group. Restart the backend after changing .env settings. Connection/authentication verification does not send mail. Times display in AM/PM, including the custom summary-time picker; internal schedule values remain HH:MM.


Upload safety: Browse and drag/drop share checks for CSV/XLSX/XLS, nonempty files, 30 MB per file, 150 MB across the queued batch, and 200 files maximum. Rejected selections leave existing queued files intact and show a custom dismissible warning toast. The backend enforces file and batch limits independently, checks XLSX expanded size (200 MB), and requires a completed Microsoft Defender custom scan before parsing or storing file content. Missing/failed/timed-out scanners block the upload. No browser-side malware scan is claimed. Clean scan metadata is saved with each imported file and included in the audit event. Rejected temporary files are removed. The current scanner adapter requires Windows and access to MpCmdRun.exe; no disabled-scanning production option is provided. Unit tests inject a scanner double; a harmless CSV was also checked with the installed scanner.
