> Current policy update (19 November 2026): see [Matching algorithm audit](MATCHING_ALGORITHM_AUDIT.md). The score bands, plain-description candidate search and manual-review queue have changed since this historical audit.

# Matching pipeline audit

This audit responds to repeated valid description-based matches being blank in Excel.

## Defects established and corrected

1. The active notebook source defined `simple_transfer_tables` twice and `export_workbook` twice. Later definitions shadowed earlier functions. The active code now has one `build_candidate_review`, one `build_review_tables` and one `export_workbook`; duplicate definitions fail the build.
2. The resolver required bank numbers in both raw descriptions. It discarded one-sided-reference transfers even when both categorized records corroborated account, transaction date and amount. Corroborated existing records now provide a separate identity path.
3. The presentation layer gated populated counterpart fields on a score threshold. Identity acceptance is now independent of score; a synthetic 1% score cannot erase an independently corroborated identity.
4. Intercompany alias spelling, such as `NGA SW LLC` versus `NGASW`, was inconsistent. Configured aliases are normalized, and both named-party accounting records are checked for company, date, signed direction and amount.
5. Historical coding conflicts and bank-pair identity were mixed. A valid reciprocal raw pair remains identified; coding disagreement appears separately in Coding Review.
6. Old data caches and alternative legacy exporters could produce inconsistent files. The active pipeline reads current raw/categorized/COA files, fingerprints them, generates the notebook from one source and verifies identical executable AST before running. Older scripts and workbooks are historical artifacts, not dependencies of the active pipeline.

## Active path

`notebooks/workflow_cells.py` → `notebooks/build_notebook.py` → `notebooks/Interbank_Intercompany_Workflow.ipynb` → `notebooks/execute_notebook.py` → a new timestamped run directory.

Inputs are current raw exports and separately configured categorized/COA sources. Categorized observations are not stacked into existing raw account/months. Old workbook content is used only for optional source-hash drift comparison.

Matching proceeds through opposite signed amount, inclusive date window, description account constraints on both sides, ownership and historical evidence. Recorded account/date/amount corroboration may distinguish repeated amounts; arbitrary same-day preference cannot. Mutual unique matches are reserved iteratively, so a transaction cannot be used by incompatible accepted pairs.

`bank_identity_support` decides the identity evidence. Confidence, spreadsheet colours, historical coding and posting approval are separate concerns. Supported categorized-only counterpart records are labelled and score-capped; insufficient evidence remains unresolved.

## Verification

- Notebook build rejects duplicate active function names.
- Execution checks the notebook code and canonical source have identical AST and code hash.
- The complete current input/reference file hashes are rechecked.
- SQLite independently reconstructs amount/date/reference candidates, with the stated shared historical-eligibility predicate.
- Synthetic tests exercise final output fields for one-sided references, score independence, recorded-date tie resolution, no-reference existing records, wrong accounts, ambiguity, repeated rows, historical miscoding and intercompany aliases.
- Every accepted exported bank pair is checked for opposite amounts, date-window compliance, reference consistency and one-to-one partner reuse.
- Every focus description-reference row receives a final outcome audit, including unavailable ownership and missing counterpart entries.

Machine-readable results: `excel_pilot/output/whole_pipeline_audit.json`. The latest user review workbook is `excel_pilot/output/NGASW_Audited_Review.xlsx`. No check creates QBO transactions or posting approvals; evidence scores are not a guarantee of perfect accuracy.
# Shared-engine migration update — 30 October 2026

The active matching source is now `backend/app/engine/`; `notebooks/workflow_cells.py` is the explanatory driver. Both notebook and FastAPI call the same state-isolated engine. The extraction preserved all 1,716 baseline workbook rows exactly. See [IMPLEMENTATION_CHECKS.md](IMPLEMENTATION_CHECKS.md) for current verification and [README.md](README.md) for startup. Earlier audit notes below describe the pre-backend structure and are retained as history.

