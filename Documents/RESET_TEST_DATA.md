# Reset transaction data during testing

Run these commands from the repository folder. Stop the backend first with **Ctrl+C**, so imports, reviews and notifications cannot write while the reset runs.

Preview the records that will be cleared:

```powershell
.\.venv\Scripts\python.exe -m backend.reset_test_data
```

Back up and clear them:

```powershell
.\.venv\Scripts\python.exe -m backend.reset_test_data --apply
```

The script reads the same database settings from `backend/.env` as the application. It clears uploaded statement records, transactions, matching runs, results, reviews, transaction/audit/request history, delivered notifications and captured/fetched transaction batches. It refuses to proceed while matching is queued or running.

It keeps customers, companies, banks, users, sign-ins, settings, notification rules, bank relationships, exceptions and connection configuration. Source Excel/CSV files elsewhere in the repository are kept. Local file caches and diagnostic log files on disk are kept; they are not reused once their database records are cleared.

A private backup containing the cleared records, original uploaded file bytes and saved results is written under `backend/data/service/reset-backups/` (or your configured data directory). Do not share or commit it. The reset uses one database transaction; a failed delete rolls back the changes. A backup is an archive, not an automatic restore command.

The command also returns `verified_empty`: every cleared table must show **0**, including activity/audit events, request logs, review history, notes and related notifications. If verification fails, deletion rolls back. Allocated database space may remain unchanged after a successful reset because MySQL retains empty space for reuse; it does not mean deleted logs still exist. Dashboard requests and sign-ins create fresh logs after the app restarts.

Start the backend again using your normal README commands and refresh the browser. Empty dashboards and transfer tables are expected until you import statements and run matching again. New actions will create new log entries.
