# Augusta / NGASW Excel pilot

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
