# QBO Intercompany Pilot — Sprint 1

Read-only FastAPI prototype. It does NOT connect to QBO, log into a bank, categorize transactions, or post accounting entries.

## Windows Command Prompt

```cmd
cd C:\QBO_Intercompany
py -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8050
```

Open http://127.0.0.1:8050/docs

## Initial setup in Swagger /docs
1. POST /companies: `{"code":"A","name":"Company A"}` and `{"code":"B","name":"Company B"}`.
2. POST /banks: `{"company_code":"A","code":"A_CHASE","bank_name":"Chase","nickname":"Operating","masked_number":"****1234","currency":"USD"}` and `{"company_code":"B","code":"B_WELLS","bank_name":"Wells Fargo","nickname":"Operating","masked_number":"****5678","currency":"USD"}`.
3. Register remaining bank accounts with distinct bank codes.
4. POST /mappings: `{"from_company_code":"A","to_company_code":"B","due_from_account":"Due from B","due_to_account":"Due to A"}`. Ledger names are placeholders until accountant verification.
5. POST /imports/csv: upload sample_transactions.csv.
6. GET /transactions to inspect imported data.

## CSV contract
Required: company_code, bank_code, transaction_date (YYYY-MM-DD), amount (negative=withdrawal, positive=deposit), description, currency.
Optional: source_id (stable ID strongly recommended), bank_reference.

Imports are atomic on validation errors. Existing source fingerprints are skipped. For rows without stable IDs, identical date/amount/description/reference combinations in one bank are conservatively treated as duplicates and skipped. Review these before production; identical real-world transactions can exist.

## Important limits
- Development only; no authentication on the API. Keep bound to 127.0.0.1 and do not expose to a LAN or Internet.
- No bank-feed API access or QBO posting.
- SQLite for single-machine pilot; PostgreSQL recommended before multi-user deployment.
- Currency is stored but no FX handling or cross-currency matching is implemented.
- Append-only audit events in the application; production requires DB permissions, backups and retention controls.
- CSV source files may contain sensitive banking information: use masked account numbers, limit access, and avoid placing production data in source control.
