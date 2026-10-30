# Augusta / NGASW Excel pilot

## Agreed Excel format — two sheets, six columns

The current review file is `output/NGASW_Interbank_Intercompany.xlsx`, built by `two_sheet_review.py`. All future Excel review exports use exactly **Interbank** and **Intercompany**, both with **Date | Transaction | Account Number | Description | Amount | Mapped To**. No dashboards or hidden tabs. The notebook exporter also follows this layout.

Identify the counter-account/company from explicit description references first. Prefer mutually supported references over generic transfer text; a service charge is not a counterpart simply because its amount/date match. Show the identified account even when the counterpart row is missing or ambiguous. Real ties list the actual candidate dates and amounts. Transactions with insufficient ownership/classification evidence are recorded in the validation manifest and are not forced into either class. A reference-supported data match is not accountant approval.

## Corrected plain review — 29 October 2026

Use **`../NGASW_Transactions_Corrected.xlsx`** for the current transaction-format review. It preserves the original categorized-export fields and joins every NGASW raw row to its categorized evidence using company/account/date/signed amount/normalized description. Bank numbers in transfer descriptions are mandatory counterpart conditions on both sides; contradicting suggestions are removed, not presented as alternatives. Explicit historical transfer-account/countercompany contradictions are also rejected. Amount/date-only coincidences without transfer evidence are not displayed as mappings.

The workbook uses ordinary white headers, gridlines, filters and plain values: no dashboard, hidden tabs or formulas. Original files remain unchanged. **Removed Wrong Suggestions** audits the earlier description-account contradictions. All five examples from the user's screenshot are regression-tested. Build with `.venv\Scripts\python.exe excel_pilot\plain_corrected_review.py`; source hashes must still match the supplied raw and categorized files. The earlier workbooks below are retained for history and should not be used as validated mapping suggestions.

## Current workflow: NGASW first, all four companies

The completed review package is **`output/NGASW_Complete_Review.xlsx`**. Start at Summary, then NGASW Review. It contains all NGASW rows, both candidate stages, source links, account-reference checks, historical ledger/categorization evidence from all four companies, and coverage exceptions. Confirmation decisions remain Pending for the user's review. Statement balances are not declared reconciled.

Reproduce the complete package after building the staged workbook:

```cmd
.venv\Scripts\python.exe excel_pilot\complete_ngasw_review.py
.venv\Scripts\python.exe excel_pilot\check_complete_review.py
```

The independent check reconstructs all eligible pairs using SQLite and compares the exact transaction-ID sets. Read-only Excel tests additionally exercise stage ordering, rejection, elimination and reused-counterpart conflicts. Grouped columns and hidden tabs retain the detailed evidence without filling the main review view.

Open `output/NGASW_First_Interbank_Then_Intercompany.xlsx` for the current workflow. Start at **NGASW Review**, then **Step 1 Interbank**, then **Step 2 Intercompany**. Match exact opposite signed amounts within **±2 calendar days**. Every qualifying alternative remains a suggestion, including ties on the same date. No automatic approvals or deletions occur. Confirmed interbank pairs eliminate both NGASW legs from the unresolved queue; intercompany suggestions for those legs are marked eliminated. Reject all incorrect interbank options before confirming an intercompany match. Status formulas flag premature confirmation and reused transactions.

The other-company search covers Augusta, Anderson and JSB. Card and unverified account types stay in the review population but are excluded from bank-to-bank pairing. Four-company raw exports have uneven period/account coverage; see the Guide. This version reads the supplied raw CSVs directly and does not repeat PDF extraction. Earlier evidence workbooks remain available.

Rebuild with `.venv\Scripts\python.exe excel_pilot\ngasw_four_company.py`. Save reviewer edits in a separate working copy first. Validation counts are in `output/ngasw_first_validation.json`.

## Earlier two-company workflow

Build from the original local files, using Windows Command Prompt from the project root:

```cmd
.venv\Scripts\python.exe -m pip install -r excel_pilot\requirements.txt
.venv\Scripts\python.exe excel_pilot\build_pilot.py
.venv\Scripts\python.exe excel_pilot\transaction_mapping.py
```

Open `output/Augusta_NGASW_Transaction_Mapping.xlsx`. **Transaction Mapping** is the main working sheet; **Guide** explains it. Match individual transactions first, then review the proposed Intercompany / Interbank / Card payment relationship. Filter **Action** to **Review suggestion** to begin. Yellow cells are for the selected mapped transaction ID, decision, ledger treatment/purpose, and notes. Supporting evidence tabs are hidden and can be unhidden in Excel. The earlier workbook is retained as a source-backed reference. Original source files are not changed. All generated evidence stays local.

Suggestions require a unique best option on both sides, transfer/account-reference evidence, and no repeated-identity source rows. Both legs stay visible; count distinct suggested pair keys rather than rows. The mapping check detects invalid IDs, amounts that do not offset, date gaps, same-account mappings, reused counterpart approvals and conflicting reciprocal mappings. It does not refresh the static suggestion or relationship columns when a reviewer edits a mapping. All ownership, currency and purpose checks still apply.

Save a separate working copy before entering accountant decisions: rebuilding replaces the generated workbook. The workbook suggests relationships, not accounting entries, and cannot post to QBO. Historical reference rules are not adopted as verified decisions.

Source Inventory records extraction errors and pending visual checks. Statement Text is extracted reference text rather than a reconciled statement transaction table. Account ownership, currency, account aliases and transaction purpose must be verified before confirming candidates. Ledger linkage uses account/date/signed amount and can be non-unique; categorized linkage initially uses account/date only and is explicitly weaker.

The output JSON records build counts and serialization checks. Counts are before duplicate resolution. Candidate generation includes all equal-and-opposite payments within three calendar days across the selected companies, so ordinary payments can create false candidates. No accuracy or coverage claim is made without accountant labels.
