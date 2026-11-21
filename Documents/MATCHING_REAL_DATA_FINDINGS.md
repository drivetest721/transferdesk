# What the supplied raw and categorized transactions show

> This is the pre-fix data investigation. The resulting changes are documented in [Matching implementation update](MATCHING_IMPLEMENTATION_UPDATE.md).

Reviewed 20 November 2026. Source: `Accu_VBO/VBO/Raw Data from QBO`.

## 1. Conclusion

Your data supports prioritizing the bank account named in the description. Multiple equal amounts within two days do not automatically mean the best counterpart is ambiguous. The existing engine can rank these, and most reference-bearing rows have one best eligible candidate.

There is also a real repeated-payment case that the current engine handles too conservatively: six separate receipts look identical in the export. They should be investigated as a balanced group of separate transactions, not assumed to be repeated imports simply because their date, amount and description agree.

No production matching rules or database records were changed during this analysis.

## 2. Scope and method

- Read 83 raw CSV files, 94 categorized CSV files and four company charts of accounts.
- Companies: NGASW, Augusta, Anderson and JSB.
- Loaded 16,656 raw bank rows across the four companies. Card/unknown-account rows are outside that bank-row total.
- NGASW, Augusta and JSB bank rows cover May–August 2026; Anderson extends through October 9.
- Compared raw rows to categorized evidence by company, account, date, signed amount and normalized description using the current engine.
- Loaded all supplied raw months together for this investigation; this differs from the application's latest-file-per-bank snapshot policy.
- Disabled categorized-only supplemental counterparts so the candidate analysis requires an actual supplied raw counterpart row.
- Candidate eligibility and ranking use the current engine, not an independently established ground truth. “One best” below does not imply the engine accepted the identity or that an accountant's action is proven correct.
- No database connection, QBO connection, import, approval or posting occurs in the audit script.

## 3. Explicit-reference results

| Company | Raw bank rows | Rows with recognized account references | One best eligible candidate | Tied best candidates | No eligible counterpart |
|---|---:|---:|---:|---:|---:|
| NGASW | 3,867 | 192 | 188 | 0 | 4 |
| Augusta | 2,332 | 92 | 65 | 0 | 27 |
| Anderson | 1,815 | 56 | 20 | 0 | 36 |
| JSB | 8,642 | 269 | 247 | 6 | 16 |
| Total | 16,656 | 609 | 520 | 6 | 83 |

Of the 609 recognized-reference rows, 520 (85.4%) have one best candidate under the current rules; six (1.0%) have tied best candidates; 83 (13.6%) have no eligible candidate. These counts describe source bank entries, not distinct transfers: both bank sides can appear in the totals.

NGASW has 15 reference-bearing rows with multiple eligible candidates, but none has an equal best rank/date in this analysis. Ranking is therefore important: displaying several eligible rows is not a reason to withhold a clear primary recommendation.

The absent candidates are absent after current date, amount, account, currency and evidence checks. This does not independently prove that the underlying transfer never happened.

## 4. Your June 10 $900 example

Source: NGASW account 5354, June 10, +$900.00.

Description: `Funds Transfer Internet Transfer from SMALL BUSINESS CHECKING xxx5504`.

The supplied raw data contains:

| Counterpart bank | Date | Amount | Description evidence |
|---|---|---:|---|
| NGASW 5504 | June 10 | -$900.00 | Names destination 5354 |
| NGASW 5504 | June 11 | -$900.00 | Also names destination 5354 |

The accountant's source coding names account 5504 and June 10. The opposite June 10 row names 5354 in its coding. The June 10 pair is the supported best candidate; the June 11 candidate should be a lower-ranked alternative, not a reason to make the source ambiguous.

Evidence locations, using physical CSV row numbers including the header:

- Source: NGASW raw `1_UPLOAD_May_June_July_RUN1/SMALL_BUSINESS_CHECKING_5354_5.csv`, row 217.
- June 10 counterpart: same run folder, `SMALL_BUSINESS_CHECKING_5504_45884.csv`, row 202.
- June 11 alternative: that counterpart file, row 206.

This supports your intended 99% explicit-reference policy once the actual counterpart identity is resolved. The 99% label would be a policy score, not an independently measured error rate.

## 5. The six same-day $200 receipts: the key engine limitation

On May 18, 2026:

- JSB accounts **0077, 0128, 0134, 0143, 0215 and 0218** each have a **-$200.00** withdrawal.
- Each withdrawal explicitly names destination account **5354**.
- NGASW account **5354** has six separate **+$200.00** rows whose descriptions are simply `Funds Transfer`.
- The receipts are physical rows **81, 82, 83, 84, 87 and 89** in NGASW's May–July 5354 raw file.
- Their categorized records say `Due to/from JSB Subways LLC`.
- The outgoing categorized records say `Due to/from NGASW LLC`.
- Both sides total **$1,200.00** across six entries.

The current loader assigns `duplicate_count = 6` to those receipts because it compares company, bank, date, amount and description. Those fields alone do not establish that the export contains duplicate observations. Six legitimate transfers can share them.

The identity gate then rejects automatic identification, and scoring caps repeated identities at 49%. That sends useful intercompany evidence into the manual bucket.

The categorized data confirms company-level accounting treatment for this group, but it does not expose a unique row-to-row link between each generic receipt and each JSB bank. Choosing a receipt by CSV order would invent that precision.

### Recommended handling

1. Preserve all six receipts as separate observations.
2. Detect that six referenced withdrawals and six receipts balance in amount, count, date and company treatment.
3. Check the whole eligible candidate component for additional competing entries and verify source coverage before declaring it reconciled.
4. Support a **group reconciliation** with an explicit group ID, six source members and six destination members.
5. Show a group as ready only after its membership, coverage, conservation of count/amount and non-reuse checks pass.
6. Do not invent individual receipt-to-withdrawal identities when the export does not contain that information.

This would require an extension to the current one-pair result/review model and corresponding approval checks. It has not been implemented by this investigation, and these six entries have not been approved or marked ready.

## 6. Categorized records contain conflicting evidence too

Two examples from June 10:

| NGASW 5354 source | Description names | Raw counterpart available | Accountant's source coding names |
|---|---|---|---|
| +$950.00, row 219 | 5471 | 5471, June 10, -$950.00, reciprocal reference to 5354 | 5384, June 9 |
| +$900.00, row 221 | 5420 | 5420, June 10, -$900.00, reciprocal reference to 5354 | 5504, June 11 |

This is a confirmed disagreement between the supplied exports, not proof of the final corrected bookkeeping. The raw descriptions support 5471 and 5420 respectively. Historical coding should not override those references to select a different bank. Retain the conflict as a separate accounting-correction explanation.

This also explains why testing solely against historical categorization can be misleading: the benchmark itself contains contradictions.

## 7. What should change in the implementation

| Priority | Change | Reason |
|---|---|---|
| 1 | Distinguish separate equal-looking transactions from repeated observations using source transaction IDs when available and export overlap/provenance otherwise | Date/amount/description is not a reliable duplicate key |
| 2 | Keep the best explicit-reference candidate primary, with lower-ranked alternatives separate | Several eligible candidates can still have one clearly supported best candidate |
| 3 | Add group reconciliation for balanced repeated movements | The May 18 example is real evidence that pair-only identity leaves useful matches unresolved |
| 4 | Separate bank-movement identification from historical coding conflicts | The supplied coding can disagree with the raw bank references |
| 5 | Preserve relevant month coverage across reusable source snapshots | All-month offline results cannot be reproduced if the app only selects a later partial file |
| 6 | Apply the agreed review bands and keep human holds separate | Confidence and an accountant's Hold action represent different things |

An account reference plus a real compatible counterpart is strong evidence. Remaining restrictions should explain a specific unresolved issue rather than lowering every repeated-amount transaction indiscriminately.

## 8. Reproduce and inspect

Run from the repository root using the project's Python environment:

```powershell
.venv\Scripts\python.exe -m backend.audit_reference_data
```

- Script: `backend/audit_reference_data.py`.
- Machine-readable counts, candidate examples, file paths, physical row numbers and associated categorized actions: `Documents/analysis/reference_data_audit.json`.
- The script writes analysis evidence only. Engine working files use a disposable temporary directory. It does not alter the supplied source files or application data.
- The output includes financial descriptions from the supplied reference data and should be handled with the same access restrictions as those source files.
