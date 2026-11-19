# Backend implementation plan

**Current update:** MySQL now stores application data, with company/account administration, authentication, pause gates and audit/request logs. The earlier SQLite-based implementation below is historical. See [ADMIN_AND_DATABASE.md](ADMIN_AND_DATABASE.md) for current behaviour and startup.

**Implemented:** the shared state-isolated engine, FastAPI routes, explicit upload batches, persistent SQLite jobs and review history, exclusive background worker/restart recovery, result validation, server-generated Excel, and React upload/run/review integration. See [README.md](README.md) for current startup and [backend/README.md](backend/README.md) for contracts. The notebook now calls the shared engine.

The sections below retain the original design brief. Their “proposed” wording records the plan; the implementation and tested limits are described in the linked READMEs. This is a local workspace, with no authentication or QBO posting. Reviews reserve counterparts within a run, not across independent runs.

The intended flow is **upload company files → validate → run the existing matching algorithm → review results in React → download Excel**. FastAPI provides the API; Uvicorn runs it. QBO posting remains outside this phase.

## 1. Extract the validated engine, rather than create another algorithm

The notebook already has a Python authoring source: `notebooks/workflow_cells.py`. Converting the notebook with a generic exporter alone would retain global configuration, display calls and execution side effects. It would not produce a reusable service.

Refactor the existing functions into import-safe Python modules. They must take configuration and data explicitly, return structured results, and avoid reading real files or running reconciliation at import time. The notebook should then call those same modules for its explained walkthrough. Keep one engine shared by notebook and API; do not maintain independent copies.

Proposed structure:

```text
backend/
  app/
    main.py                 # FastAPI app, CORS and routes
    schemas.py              # Validated request/result contracts
    services/
      imports.py            # Upload validation and per-job file storage
      jobs.py               # Job lifecycle and worker invocation
      reconciliation.py     # Call the shared matching engine
      reviews.py            # Persist decisions against stable transaction IDs
    engine/
      models.py             # Config, transactions, candidates and results
      loaders.py            # Raw/categorized/COA parsing and normalization
      references.py         # Description references, bank ownership and aliases
      matching.py           # Candidate generation and interbank/intercompany resolution
      scoring.py            # Evidence score and explanations
      validation.py         # Data checks and match invariants
      excel.py              # Canonical two-sheet export
    storage.py              # SQLite job/review metadata
  tests/
  requirements.txt
```

The engine's public entry point should be similar to `run_reconciliation(config, inputs) -> ReconciliationResult`. No Jupyter kernel should be started for an API request. Notebook display code and regression fixtures stay outside the request path.

## 2. Prove description matching before wiring the API

Capture the current output as a baseline and rerun existing screenshot regressions and synthetic tests before and after extraction. Compare source-level results and stable counterpart identities, not workbook row numbers or timestamps.

Required invariants for both Interbank and Intercompany:

- Match exact opposite signed amounts using integer cents, within an inclusive ±2 calendar days.
- Enforce bank references from both descriptions. An explicit reference must not be replaced with a different bank because its amount/date happens to fit.
- Establish bank ownership from COA or explicit verified account metadata. Preserve leading zeros, including JSB `0143` and `0215`.
- Resolve strong supported bank pairs without letting incorrect historical coding hide them; show coding conflicts separately.
- Prevent reuse of an accepted counterpart. Keep genuine competing candidates as suggestions, never confirmations based solely on a score.
- When an account is known but its counterpart entry is absent, return the company/account and leave unknown transaction fields empty.
- Keep categorized-only observations and inferred directions distinguishable from raw bank observations.

Retain the June 10 `5354 ↔ 5504`, `5354 ↔ 5471` and `5354 ↔ 5420` examples, August 25 generic-description cases and the June 2 JSB `0143` missing-entry case as explicit regressions. Missing data must remain visible rather than be manufactured to make a test match.

## 3. Accept a complete, explicit upload batch

React should ask for a focus company, related companies and files grouped by company and file role. Supported formats follow the existing loaders: CSV/XLSX/XLS where validated. Raw transactions are the main input; categorized exports and COA are optional supporting inputs that enable the corresponding evidence checks. If references are omitted, show reduced coverage and do not claim verified ownership/categorization support.

Each file needs company, role (`raw`, `categorized`, `coa`) and, where not unambiguously supplied by the file, bank account metadata. Preserve account numbers as text. Do not rely only on upload filenames or silently use the developer's `Accu_VBO` folder as a fallback.

Validate columns, date formats, amounts, account metadata, duplicate observations and source coverage before matching. Return actionable errors including filename, row and missing/invalid field. Show imported/rejected/duplicate counts and company/account/date coverage to the accountant. Do not silently discard rejected rows and declare a complete run.

Store files under generated job-owned paths; original filenames are display metadata, not filesystem paths. Set upload limits, accept only supported file types and retain provenance/file hashes. A job must use only its explicitly supplied inputs.

## 4. API and worker contract

Proposed routes:

| Route | Purpose |
| --- | --- |
| `GET /api/health` | Service readiness |
| `POST /api/imports` | Multipart files plus manifest; validate and stage a batch |
| `GET /api/imports/{id}` | Coverage, errors and import summary |
| `POST /api/runs` | Start reconciliation for a validated batch/configuration |
| `GET /api/runs/{id}` | Queued/running/completed/failed status and summary |
| `GET /api/runs/{id}/transactions` | Paginated source transactions with status/account/date/search filters |
| `GET /api/runs/{id}/transactions/{transaction_id}` | Both entries, candidates, provenance and evidence |
| `POST /api/runs/{id}/reviews` | Persist a candidate-specific review with conflict checking |
| `GET /api/runs/{id}/export.xlsx` | Download transactions or saved reviews as an Excel workbook |

Persist jobs/results/reviews in SQLite for the first local version. Run reconciliation in a bounded worker process with isolated job directories, not in an `async` route's event loop. A long-lived worker should claim queued jobs from persistent storage; reconcile interrupted jobs on restart. A detached task without persisted state is insufficient. Never share mutable notebook globals across jobs.

Responses need stable source and candidate IDs independent of Excel row numbers. Preserve repeated source observations distinctly. React may group them visually, but backend decisions must identify the actual observation/candidate. Return statuses explicitly (`matched`, `suggested`, `account_identified_missing_transaction`, `unresolved`) alongside evidence score, reason and coding-review fields.

Review persistence must not silently promote an algorithmic suggestion to an accepted match. Enforce counterpart conflicts and retain decision history. All Excel and on-screen results should use the same stored run results and decision records.

## 5. Connect React

Replace `src/data.json` with an API client after the engine and routes pass validation. Add file selection by company, validation feedback, run progress and API error/retry states. Preserve the familiar QBO-style transaction review interface.

Use server-generated `.xlsx` downloads for both transactions and review decisions. Keep exactly Interbank and Intercompany sheets, separate source/counterpart columns, evidence score/colour, mapping status, explanation, coding review and accountant decisions. Apply the same filters as the screen, retain every candidate row and preserve leading zeros. JSON is an internal API transport, not an accountant-facing export.

Configure the frontend API base URL through `VITE_API_BASE_URL`. Allow the actual local Vite origin explicitly in CORS. Keep all real-data artifacts local for this phase.

## 6. Proposed startup after implementation

These backend commands are the target setup; the backend package and requirements file do not exist yet:

```powershell
cd C:\Customer\REAL\QBO
./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
./.venv/Scripts/python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Use a second terminal for `cd frontend; npm run dev`. Uvicorn's `--reload` is for development only.

## Completion checks

1. The extracted engine matches the validated baseline and passes all description/account/amount/date/ambiguity regressions.
2. Imports report invalid rows, preserve leading-zero accounts and isolate separate jobs.
3. React can upload a batch, start a run, recover its status and display both transfer types without a manually rebuilt snapshot.
4. Reviews persist across browser/service restarts, target stable IDs and detect counterpart conflicts.
5. Downloaded Excel agrees with stored results and review decisions, opens successfully and includes no invented counterpart details.
6. No QBO write or automatic posting approval occurs.
