> Current policy update (19 November 2026): see [Matching algorithm audit](MATCHING_ALGORITHM_AUDIT.md). The score bands, plain-description candidate search and manual-review queue have changed since this historical audit.

# Raw files to Transfers: completed matching cycle

## User workflow

1. Select the customer/company in the header and open **Import bank files**.
2. Select the actual bank that owns a file, then add its raw CSV/Excel export. The registered bank selection controls the source account; a filename does not override it. An Account column, when supplied, must agree with that bank.
3. Add one file per bank. Combine required months into that bank's file. To include intercompany counterparts, switch the header company, add its bank files, then return to the company whose transactions you want to review.
4. Select **Find transfers**. It uploads, scans, validates, queues matching and opens **Transfers**. **Upload & check files** remains available if you want to inspect validated row counts before starting.
5. Invalid files remain on Import with correction messages; matching does not start. Company-period and exception controls continue to apply on the server.
6. Transfers opens a populated Interbank or Intercompany tab. It shows identified pairs, suggestions, missing counterpart transactions and a separate section for transfer-related rows whose company/account classification is unresolved.
7. Review both Money out / Money in entries, inspect the collapsible evidence and proposed accounting entry, and save a review/hold/rejection. Reviews remain after reload and appear in transaction history.
8. Download the Excel review workbook with Interbank and Intercompany sheets. This cycle performs no QBO posting.

Ordinary non-transfer transactions are not automatically turned into transfer matches. Related-company files must actually be supplied to find their bank entries; identifying a company/bank in a description does not supply a missing transaction.

## Algorithm corrections

- Previously, candidate eligibility required transfer wording on both descriptions. That could hide a real receiving entry saying only **Deposit**, even when the other entry named the correct bank. Candidates now admit transfer evidence from either side while retaining exact opposite cents, the two-calendar-day window, bank-reference consistency and currency checks.
- A plain source entry is retained when the counterpart supplies qualifying transfer evidence. Two ordinary transactions with no transfer evidence are not paired just because their amounts oppose.
- One-sided evidence is shown as a **suggestion**, not promoted through weaker acceptance checks. Reciprocal references, ownership verification, unique candidate identity and existing corroboration rules still control strong identification.
- Ambiguous/repeated source records, unknown ownership, missing coverage and unsupported fee/split/FX cases require review. Scores remain supporting evidence, not guarantees of accuracy.

## Application wiring corrections

- **Find transfers** now completes the upload/check/run handoff in one action.
- Starting a new run clears the prior run/result metadata so stale results are not displayed as the new output.
- Generation checks prevent a delayed run-creation response from overwriting a later company selection/run.
- Intercompany-only runs automatically open Intercompany instead of leaving the user looking at an empty Interbank tab. Users can still inspect either tab manually.
- Retry can use the validated import after a failed queue request or reload the original import for a failed run.

## Automated and browser verification

`backend/tests/test_import_matching_cycle.py` exercises four companies, selected-bank metadata, six files, same-company transfers, ±2-day intercompany matches, a plain Deposit counterpart, competing candidates, missing input, an out-of-window counterpart, ordinary payments, review persistence and Excel export. Deliberately misleading filenames prove that registered bank selection takes precedence. A wrong Account column prevents the run.

`backend/tests/test_engine.py` adds regression cases for one-sided descriptions, a plain focus-side entry and low-evidence suggestions without bank references.

`frontend/matching-cycle-browser-check.cjs` uses a disposable authenticated backend with its actual worker and upload scanner. It verifies the complete UI upload-to-Transfers cycle, reviews, Excel downloads and reload persistence; an intercompany-only run selects the correct tab; a wrong-bank file remains on Import with validation errors. The production database and original user files are not modified by this browser check.

The broader backend test suite also checks currency/reference conflicts, stale versions, reservation conflicts, periods, exceptions and other existing features. See the execution results reported with this change for pass counts.

## Existing-data dry run

A separate raw-only audit used the existing four-company input folders. Bank selection metadata was derived from the supplied chart-of-accounts bank records for this audit; this does not change the production registry. Multiple source exports were combined into one temporary file per company/bank. No categorized transaction inputs were supplied and no currency was assumed.

| Measurement | Result |
|---|---:|
| Source raw CSV files inspected for inclusion | 83 |
| Card/nonbank or bank identity not verified against supplied COA; excluded | 14 |
| Combined company/bank input files | 37 |
| Raw bank rows processed across included companies | 16,656 |
| NGASW focus rows | 3,867 |
| Classified transfer source entries | 625 |
| Expanded candidate/result rows | 1,692 |
| Strongly identified result rows | 144 |
| Suggested result rows | 1,546 |
| Known-account / missing-counterpart result rows | 2 |
| Additional transfer-related rows needing company/account classification | 118 |
| QBO posting approvals | 0 |

Candidate/result rows are not distinct economic transfers: one source can have multiple candidate rows and an interbank transfer has two bank legs. These numbers are an engine execution/coverage check, not accountant-approved matches or measured accounting accuracy. Temporary merged financial CSV copies were removed after the audit; the original inputs were retained.

## Limits that remain intentional

- Correct bank selection is essential; source ownership and currency still require trustworthy registry metadata.
- Ambiguous pairs stay suggestions. Missing bank files are not fabricated.
- Partial payments, one-to-many allocation, bank-fee differences and FX conversion need separate workflows.
- Live QBO recorded-book reads remain separate from raw matching. Pending QBO For review access and QBO posting are not part of this cycle.
