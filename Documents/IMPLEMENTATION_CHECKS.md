# Administration update

Company/account administration, MySQL storage, sign-in and audit logs are now implemented. See [ADMIN_AND_DATABASE.md](ADMIN_AND_DATABASE.md) for current tests and migration details. Earlier backend checks below are retained as history.

# Backend implementation checks — 30 October 2026

The API and notebook now share `backend/app/engine/`. The React app consumes API runs and server-generated Excel rather than bundled customer-data results.

| Check | Result |
| --- | --- |
| Pre-extraction baseline | All 1,716 workbook rows retained the same source/counterpart values, scores, statuses, explanations and coding flags |
| Real-data upload | All 181 raw/reference files validated; 18,387 raw observations |
| Running worker/API | Uploaded batch completed; paginated results and Excel endpoint returned successfully |
| Shared notebook | All 7 code cells executed top-to-bottom; saved executed notebook and HTML preview |
| Source/result audit | 181 source hashes verified; all 1,716 candidate rows checked, including 516 accepted bank-pair rows and 1,193 suggestion rows |
| Backend tests | 16 passed: matching, validation, XLSX input, persistence, restart recovery, conflicts, currency metadata and Excel output |
| Frontend tests/build | 4 display-helper tests passed; Vite production build passed |
| Actual browser flow | Two-company file upload → validation → worker run → counterpart review → saved decision after refresh → Excel download passed |
| Downloaded workbook | Reopened successfully; leading-zero account and saved note preserved |
| Browser presentation | Desktop transaction table, missing-entry inspector and mobile import screen inspected; no uncaught runtime errors in the completed browser flow |
| QBO posting | None |

The missing JSB `0143` entry remains an account-identification result with no invented counterpart transaction. Historical coding conflicts remain separate from bank identity. Unclassifiable transfers remain visible below the table rather than being forced into a transfer type.

Detailed artifacts are local, ignored files under `backend/data/` and `excel_pilot/output/`, including screenshots, Excel downloads, baseline comparison and source/result audit. Customer data is not embedded in the production frontend bundle.

This is a local workspace implementation. It has no authentication or QBO integration. Reviewed-pair reservations are enforced within a run. Multi-user hosting, cross-run accounting approvals and posting remain outside this phase.
