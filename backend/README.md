# Transfer Desk backend

FastAPI/Uvicorn with MySQL, SQLAlchemy/Alembic migrations, persistent workers, administrator/accountant sign-in and audit logs. Follow the [root startup instructions](../README.md) and [administration/database guide](../ADMIN_AND_DATABASE.md).

The application database is `qbo_transfer_desk` on the isolated project MySQL port 3307. An ignored `backend/.env` holds its connection URL. SQLite is used only by isolated tests and the read-only legacy migration source. API runs store original upload bytes, normalized observations, matching candidates, complete results and versioned reviews in MySQL. Cached result files are not authoritative.

The shared matching engine remains in `app/engine/`. Company/account configuration comes from the registry. New uploads must select registered active accounts; pause checks run again when a job is queued/started. Historical results remain readable. See the detailed guide for the exact pause/version rules.

Uvicorn starts one worker. Both an OS lock and MySQL advisory lock prevent competing workers from recovering/claiming the same queue. Interrupted running jobs are requeued after recovery. Review changes lock the run record and enforce optimistic versions and counterpart reservations.

API schemas are at http://127.0.0.1:8000/docs. Core routes remain `/api/imports`, `/api/runs`, result/review/detail endpoints and `/api/runs/{id}/export.xlsx`. Auth uses `/api/auth/*`; registry reads use `/api/registry`; company/account/team administration and logs use `/api/admin/*`.

Run `./.venv/Scripts/python.exe -m pytest backend/tests -q` from the root. The real MySQL integration test is opt-in via a dedicated `QBO_TEST_DATABASE_URL` ending in `_test`. It must never target the application database.
