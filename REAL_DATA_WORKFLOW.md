# Real-data import and matching workflow

Updated: 17 November 2026. This implementation uses MySQL and uploaded CSV/Excel data. No live QBO connection is required.

**Fresh-start update ? 18 November 2026:** the owner requested clearing all transaction data and history. Active imports, bank observations, runs, candidates, reviews, notification history and audit/request history were cleared after a local backup. Companies, banks, users, settings and original source files were preserved. The inventory and historical bootstrap figures below describe the supplied source dataset, not transactions currently loaded in the application. New uploads are required before Dashboard or Transfers has results. No startup code reloads this dataset automatically.

## Historical setup and implemented capabilities

- Removed the production dashboard demo mode. Synthetic chart fixtures live only in the test-fixtures directory and are not imported by the application.
- Removed nine database imports identified by exact synthetic fixture contents, including their test results/reviews. Original audit history and real imports were preserved.
- Reconciled bank ownership and names against the four supplied charts of accounts. Added three missing banks without replacing existing bank IDs or user-entered details.
- Stored the original 83 raw CSVs and four COA files as database blobs in a reference archive, with hashes and security-scan results. The archive includes 1,037 COA rows.
- Loaded 69 eligible raw bank CSVs into 37 bank snapshots, containing 16,656 bank rows. Fourteen credit-card/non-bank files are archived but excluded from bank-transfer matching.
- Completed and saved a separate matching result for Anderson, Augusta, JSB and NGASW.
- Saved all six company-pair Due To/From mappings using the explicit, unique COA names. Existing user mappings are preserved.
- Dashboard time benchmarks are now saved to the user profile in MySQL, with version checks and audit history. They no longer depend on browser storage.

## The normal user workflow

1. Select the customer and review company in the header.
2. Open Import bank files, choose the correct source bank and add one raw CSV/XLSX/XLS file. An Account column, when present, must agree with that bank. Description references usually identify the counterpart bank.
3. Review file type and size immediately. Maximum 30 MB per file and 150 MB per upload. Uploading performs a real antivirus scan and validates dates, amounts, ownership and transaction rows.
4. Select Find transfers. The current uploaded bank files take priority. The run reuses the latest eligible saved file for every other active bank in the same customer, including related companies.
5. The run freezes its complete source list in the database before queuing. Later uploads cannot change the inputs or results of that run. The worker restores missing local input copies from the stored database blobs.
6. Matching checks interbank and intercompany candidates, using exactly opposite amounts, dates within two calendar days, bank ownership, account references and competing candidates. Conflicting references are not ignored. Uncertain candidates remain suggestions, not accepted matches.
7. Transfers opens with source and counterpart details. Company, transfer type, account, month, search and status filters operate on the selected saved result.
8. Reviewer decisions, chosen counterparts, notes and version history are stored in MySQL. The dashboard loads the selected company result and its saved reviews. An engine match is not a human approval.
9. Download the two-sheet Interbank/Intercompany Excel workbook when needed. This flow does not post transactions to QuickBooks.

## Important snapshot rules

- A new file replaces that bank snapshot for subsequent runs; it is not appended to previous files. Include all required months for that bank in one file. This avoids combining overlapping statements and double-counting transactions.
- Different banks can have different coverage periods. The saved-files section shows row counts and dates. A counterpart outside available coverage remains missing or uncertain.
- Only validated, scanned, registered raw bank files are reusable. Paused companies/banks, different customers, legacy imports and files whose company/bank configuration version changed are excluded. Re-upload against current settings after a configuration change.
- Existing run inputs, results and review history are retained. Reviews are tied to their original run; a later run does not inherit approvals silently.
- Posting-period access checks still apply. A closed or disallowed period requires the existing manager override procedure.
- Currency, full bank numbers, bank institutions and feed connections are not invented when the sources do not supply them.
- A COA entry with only three masked digits, such as x225, cannot safely become a four-digit bank identity. It remains in the source archive for clarification.

## Company-wise bank inventory

| Company | Bank accounts | With raw files | Without raw files |
| --- | ---: | ---: | --- |
| Anderson | 7 | 7 | None |
| Augusta | 6 | 4 | 2388, 2403 |
| JSB | 16 | 16 | None |
| NGASW | 11 | 10 | 1593 |

| Company | Account suffix | COA bank account name | Raw rows in saved snapshot |
| --- | --- | --- | ---: |
| Anderson | 2496 | Bank Accounts:United Community - PAYROLL (2496) | 58 |
| Anderson | 4390 | Bank Accounts:SouthState - General (4390) | 167 |
| Anderson | 4411 | Bank Accounts:SouthState - 1239 (4411) | 174 |
| Anderson | 4426 | Bank Accounts:SouthState - 2127 (4426) | 559 |
| Anderson | 4432 | Bank Accounts:SouthState - 20461 (4432) | 533 |
| Anderson | 4447 | Bank Accounts:SouthState - 41804 (4447) | 183 |
| Anderson | 8208 | Bank Accounts:SouthState - 65131 (8208) | 141 |
| Augusta | 2388 | Bank Accounts:STORE 5358 (2388) - 1 | No file supplied |
| Augusta | 2391 | Bank Accounts:STORE 3824 (2391) - 1 | 637 |
| Augusta | 2394 | Bank Accounts:STORE 12922 (2394) - 1 | 515 |
| Augusta | 2397 | Bank Accounts:STORE 15848 (2397) - 1 | 522 |
| Augusta | 2400 | Bank Accounts:GENERAL (2400) - 1 | 658 |
| Augusta | 2403 | Bank Accounts:STORE 57589 (2403) - 1 | No file supplied |
| JSB | 0077 | Subway 11738 - (0077) | 601 |
| JSB | 0128 | Subway 13142 - (0128) | 638 |
| JSB | 0134 | Subway 13979 - (0134) | 655 |
| JSB | 0143 | Subway 15047 - (0143) | 551 |
| JSB | 0155 | Subway 15835 - (0155) | 608 |
| JSB | 0170 | Subway 18094 - (0170) | 594 |
| JSB | 0188 | Subway 18414 - (0188) | 641 |
| JSB | 0212 | Subway 19266 - (0212) | 669 |
| JSB | 0215 | Subway 34894 - (0215) | 400 |
| JSB | 0218 | Subway 46640 - (0218) | 509 |
| JSB | 0224 | Subway 55497 - (0224) | 611 |
| JSB | 0239 | Subway 73329 - (0239) | 533 |
| JSB | 0857 | Subway 42440 (0857) | 598 |
| JSB | 2685 | UCBI General - (2685) | 110 |
| JSB | 2735 | UCBI Payroll - (2735) | 108 |
| JSB | 5847 | General Account - (5847) | 816 |
| NGASW | 1593 | Bank Accounts:LLC-1 (1593) - 1 | No file supplied |
| NGASW | 4239 | Bank Accounts:Bank Accounts 4239 | 24 |
| NGASW | 4281 | Bank Accounts:NGA PAYROLL (4281) | 63 |
| NGASW | 5354 | Bank Accounts:SMALL BUSINESS CHECKING (5354) - 5 | 632 |
| NGASW | 5384 | Bank Accounts:SMALL BUSINESS CHECKING (5384) - 7776 | 691 |
| NGASW | 5420 | Bank Accounts:SMALL BUSINESS CHECKING (5420) - 14228 | 568 |
| NGASW | 5444 | Bank Accounts:SMALL BUSINESS CHECKING (5444) - 26701 | 18 |
| NGASW | 5471 | Bank Accounts:SMALL BUSINESS CHECKING (5471) - 32394 | 665 |
| NGASW | 5504 | Bank Accounts:SMALL BUSINESS CHECKING (5504) - 45884 | 545 |
| NGASW | 5528 | Bank Accounts:SMALL BUSINESS CHECKING (5528) - 55498 | 653 |
| NGASW | 5543 | Bank Accounts:NGASW GENERAL (5543) - 62383 | 8 |

## Intercompany ledger mappings

These are source COA account names for entry previews, not QBO API account IDs. They do not authorize posting.

| Company | Account | Other company | Account |
| --- | --- | --- | --- |
| Anderson | Due To/From Augusta | Augusta | Due To/From Anderson |
| Anderson | Due to/from JSB Subways LLC | JSB | Due to/from Anderson SW LLC |
| Anderson | Due to/from NGASW LLC | NGASW | Due to/from Anderson LLC |
| Augusta | Due To/From JSB Subways LLC | JSB | Due To/From Augusta |
| Augusta | Due To/From NGA SW LLC | NGASW | Due to/from Augusta SW LLC |
| JSB | Due to/from NGASW LLC | NGASW | Due to/from JSB Subways LLC |

## Storage

| Record | Database location |
| --- | --- |
| Customer, company and bank ownership/configuration | customers, companies, bank_accounts |
| Source manifests, validation counts, date coverage and provenance | imports.data |
| Original file bytes and hashes | uploaded_files |
| Frozen run source selection and matching configuration | runs.config._source_snapshot |
| Normalized bank observations | transaction_observations |
| Candidate relationships and evidence | match_candidates and runs.result_data |
| Decisions, selected counterpart and history | reviews and review_history |
| Intercompany account names and matching settings | workspace_preferences |
| User profile and time benchmarks | user_preferences |
| Business activity and request records | audit_events and request_logs |

Local staged files and result JSON files are working copies. Database blobs/results are authoritative for the new workflow. Browser storage retains only navigation/context/run pointers, not accounting decisions or transaction data.

## Setup and repeatability

Start backend from the repository root:

```powershell
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Start frontend in another terminal:

```powershell
cd frontend
npm run dev -- --port 5173 --strictPort
```

The historical bootstrap is not part of normal startup. Do not run it to verify the fresh empty workspace: --apply would deliberately preload the original dataset again. To inspect the original source inventory without writing:

```powershell
.venv\Scripts\python.exe -m backend.bootstrap_real_data
```

Stop the backend worker before reapplying the bootstrap; it takes the same database lock to prevent concurrent processing. To reapply source reconciliation and import a changed dataset:

```powershell
.venv\Scripts\python.exe -m backend.bootstrap_real_data --apply
```

It preserves existing company/account IDs, custom details and user mappings. Reapplying the unchanged bank dataset does not create duplicate statement batches or matching runs. It never resets MySQL, calls QBO or sends notification email.

## Verification

- Backend/API regression suite: 92 passed, one optional MySQL test skipped, including saved-source restoration, frozen queue inputs, bank replacement, customer isolation, paused-bank exclusions and persisted benchmark validation.
- Frontend production build and 40 unit tests.
- Browser cycle with actual scanner and worker on an isolated database: six uploads, matching, review, Excel download, reload, real dashboard and two-file replacement reusing four saved banks.
- Read-only checks against production MySQL for all four companies: company context, Interbank/Intercompany lists, account/month filters, saved-source inventory and Excel generation.

Counts in Transfers represent source bank entries and candidate options. They must not be added across company runs to claim unique transfer pairs. No uncertain candidate has been marked as reviewed merely to improve dashboard counts.
