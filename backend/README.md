# Transfer Desk backend

The guarded QBO accounting workflow is implemented through migration `0015_qbo_execution`: approved source entries, live ledger checks, explicit accounting previews, create/link/correct actions, durable request IDs, verified receipts, and partial-operation recovery. Writes default off; sandbox requires `QBO_WRITE_ENABLED=true`, and production additionally requires `QBO_PRODUCTION_WRITE_ENABLED=true`. Apply migrations and restart the backend before use. See [posting cycle readiness and deployment checks](../Documents/QBO_POSTING_CYCLE_AUDIT.md).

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
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8012
```

API: http://127.0.0.1:8012. Health check: http://127.0.0.1:8012/api/health. API documentation: http://127.0.0.1:8012/docs.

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

Bank relationships: GET /api/settings/intercompany-accounts returns every pair of registered companies under the same customer and merges stored account labels. GET /api/registry/bank-activity returns raw-input monthly averages using one latest completed snapshot per bank. GET/POST /api/settings/bank-exceptions and POST /api/settings/bank-exceptions/{code} manage directional bank-pair exceptions in versioned workspace preferences. Writes require Manager/Developer access; duplicate directional pairs and cross-customer pairs are rejected. Exception creation/edit/pause operations are audited, and server-assigned EXC codes remain stable. Current rules annotate transaction list/detail/export responses without rewriting stored engine results. Exception-hit approvals require an explanation note.

Viewer settings are read-only, including profile and alert preferences. Viewers may inspect companies, team access, notification rules/deliveries and audit history; encrypted bank-number reveal and Developer request logs remain restricted.

Company period controls: GET /api/settings/company-periods exposes company access status and permission expiry. POST /api/admin/companies/{id}/period-permission requires Manager/Developer, company expected_version and a reason (10-5,000 characters); revoke=true removes permission. Permission is valid only for the configured date window and expires after 10 Monday-Friday business days (no holiday calendar), calculated server-side. Enqueue, worker processing and review approval enforce the policy. Worker checks happen again after loading/filtering dates, before engine matching. Posting to QBO is not implemented.

Bank exception conditions: any, amount_above, amount_below, description_contains. Actions: warn, require_note, require_manager, block. Direction: one_way or both. Approval restrictions are enforced by the API; current exception codes/actions annotate candidate responses and exports. A warning alone does not downgrade the matching status.

Inbox: POST /api/notifications/{id}/read, /unread, /archive and /unarchive persist per-user state. GET /api/notifications?archived=true shows the archive. Recipient and current/previous Asia/Kolkata calendar-month checks apply to list, detail and state endpoints. Older notification data is not deleted. Migration 0008 adds archived_at to notification_reads.

Dashboard measurement: candidate responses include existingMapped when an existing QBO mapping is corroborated. Legacy snapshots can still be identified by their original Existing QBO match corroborated status; exception overlays preserve originalStatus. New reconciliation runs record summary.timing.processing_seconds using a monotonic clock around loading, evidence validation and matching. Upload, antivirus and queue wait are excluded. Older snapshots are not backfilled with inferred timings. Dashboard percentages and time estimates use transfer-related source-entry counts, exclude existing mappings from new work and credit savings only for unchanged new approvals.

Raw bank import contract: FileMetadata.role is raw only (default raw). ImportManifest rejects repeated bank_account_id values within a batch; registered bank ownership, activity and Bank type are enforced server-side. Public templates are GET /api/import-template.csv and /api/import-template.xlsx, with optional bank_account_id. Templates have Date, Account, Description, Amount and Currency columns and preserve four-digit source accounts.

Successful upload validation enriches each public file record with row_count, extension, first_date, last_date and validation_status alongside bytes and the security_scan receipt. Row counts are accepted non-empty raw transaction rows, excluding headers. The existing loader rejects Account-column values that disagree with selected bank metadata; description references are allowed to name counterpart banks. Existing internal notebook reference loaders and historical results remain readable.

## Live QuickBooks connection
ther
See [QBO_LIVE_CONNECTION_GUIDE.md](../QBO_LIVE_CONNECTION_GUIDE.md) for developer-app registration, production OAuth credentials, callback URLs, encrypted tokens, company confirmation, bank mapping and supported recorded-transaction reads. Apply migration `0009_qbo_connections` before using the QBO page. Pending Banking > For review items and bank-rule provenance are not exposed by the Accounting API. Reads are staged separately from raw matching; no QBO ledger writes are implemented.


## Capture and reset visibility update

Deploy the backend and frontend together, and run `python -m backend.manage migrate`
before restarting the backend. Migration `0017_pending_capture_index` adds and
backfills a UTC capture timestamp and an index for the latest capture per bank.
It preserves capture payloads. Status polling then reads one capture per bank
instead of parsing every historical batch.

The transaction register uses newer statement coverage for overlapping dates,
matching the matching-engine source policy. Distinct equal-value entries within
one source remain distinct. Pending entries follow the currently processed capture
instead of accumulating entries from every historical matching run.

An operational reset records a current-data cutoff in the same database transaction.
Runs retained for posting recovery remain readable by ID, but no longer repopulate
current dashboard, transfer, transaction, run-list, bank-activity or saved-statement
views. A reset performed before this update has no cutoff marker; deploying this
update alone does not retroactively reset production data. Review the existing
counts before taking any further reset action.


Reset reports distinguish `cleared`, `preserved_counts`, and `remaining_total`.
The legacy `verified_empty` field checks only removable records; its scope is
explicitly reported, and `verified_removable_empty` is the clearer equivalent.
A run listed in `preserved_posting_runs` and its supporting records can therefore
remain nonzero in `remaining_total`. The `current_data_reset_at` marker hides
those records from current lists while retaining posting recovery. Open browser
pages check the lightweight `/api/data-state` marker and clear stale results when
it changes; a browser refresh is needed when upgrading an already-open old page.


## Fresh VPS start with no old transaction history

After deploying the updated code, stop `transferdesk.service`, then preview with
`.venv/bin/python backend/reset_test_data.py --fresh-start`. Apply with
`.venv/bin/python backend/reset_test_data.py --fresh-start --apply`, and start the
service again. This mode deliberately creates no backup. It deletes all local
transaction, review, import, matching, notification-delivery, audit/request-log
and QBO-posting history, including posting receipts and duplicate-prevention
records. It also removes the service data directory's `imports`, `runs`,
`reset-backups` and `migration-validation` directories and clears application/worker
logs. Existing QuickBooks accounting entries are not undone. No external path or
company/bank configuration file is removed. Login access, customers, company/bank
configuration, mappings and connections remain. Existing automatic-matching
settings are enabled. Executing or uncertain postings must be resolved first.

Reload the updated extension in Chrome and refresh the QBO tab. After Start capture,
complete captures request automatic matching according to the saved company setting;
partial captures wait. Unchanged queued/running/completed captures are not restarted.
A server reset invalidates the extension's recent-capture cache. This is matching,
not automatic accounting approval or QBO posting. Future captures are saved normally;
  the fresh start is a one-time reset. Reset ends existing extension capture sessions;
  pair the extension again and select Start capture before collecting new rows.
  MySQL allocated space may remain reusable after
deletion, and new requests generate new logs after the service starts.
