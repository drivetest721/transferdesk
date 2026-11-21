# Matching changes implemented on 20 November 2026

This is the current policy. The earlier investigation documents describe the behaviour before these fixes. Existing saved runs remain historical snapshots; start a new matching run to use the new rules.

## 1. Matching and review queues

| Evidence / action | Score | Outcome |
|---|---:|---|
| Recognized bank reference, exact opposite amount, dates within two days, verified banks and unique mutual counterpart | 99% | Ready to Post |
| No bank reference, but raw entries on verified banks both show transfer evidence and uniquely select each other within two days | At least 95% | Ready to Post |
| Fully balanced repeated-transfer group meeting the checks below | 99% | Ready to Post as a group |
| Compatible bank-reference or two-sided transfer candidates whose individual identities remain uncertain | 85%, 83% or 81%, depending on date gap | Needs review — stronger suggestions |
| Exact opposite amount/date-window support and transfer evidence on one verified bank only | At least 75%, with remaining safety caps applied | Needs review — stronger suggestions |
| Weak evidence, unverified ownership/direction, uncertain repeated exports, or ordinary equal-amount payments | Below 75% when the evidence does not reach that band | Needs review — limited evidence |
| No eligible counterpart | 0% | No counterpart found, included in limited-evidence filtering |
| Accountant chooses Hold for review or Check again later | Independent of engine score | Held for review |
| Accountant approves | Independent saved decision | Approved |

Exactly 95% is Ready to Post when identity checks pass. Exactly 75% enters stronger suggestions. The ranges do not overlap. Bank exceptions can keep a high-scoring result in Needs review or block approval. Scores describe satisfied rules, not measured accuracy percentages. No score posts to QuickBooks.

The dashboard now separates stronger suggestions, limited evidence and accountant-held entries. It no longer calls all uncertain algorithm results manual work. Approved entries have their own queue and are no longer counted again in Ready to Post.

## 2. Clear bank references

Recognized descriptions now include `xxx5504`, `xxxx5504`, `****5504`, `Account ending in 5504` and `Account #5504` in account-related contexts. Arbitrary invoice numbers are not treated as bank accounts.

References still constrain the candidate bank. A description naming 5504 cannot select 5471. Opposite signs, exact cents and the inclusive two-calendar-day window remain mandatory. A missing counterpart remains missing rather than receiving invented details.

Company ownership is checked for the actual bank/company identity. A matching account suffix in another company no longer automatically disqualifies an otherwise uniquely resolved pair.

## 3. Repeated transactions and grouped reconciliation

Equal date, amount and description within one file no longer establish duplicate imports. Each physical row retains its own identity and provenance. Equal-looking identities occurring in distinct overlapping exports remain uncertain; this change does not automatically treat repeated exports as fresh money movements.

The group reconciler handles complete components with:

1. Raw entries on verified bank accounts, with no unresolved overlapping-export identity.
2. Same-day dates and equal individual amounts.
3. Equal numbers of withdrawals and receipts and a zero net total.
4. One company on each side; these may be the same company for interbank movements.
5. Compatible known currencies.
6. Complete mutual-best candidate membership across both sides, with recognized account-reference evidence on every possible edge.
7. No bank entry already reserved by an identified individual pair.
8. At most 200 member entries, keeping the group bounded and inspectable.

The engine does not arbitrarily assign receipt 1 to withdrawal 1. It stores a group reference and all member entries. The review panel lists those entries, including their company, bank, date, amount and description. Group approval and hold apply atomically to the focus-company members of that saved run, with per-member history and approval flags for both bank sides.

Every possible bank-pair exception in the group is checked. Company date restrictions apply to all member companies and dates. A conflicting or stale review rolls back the whole group action. An accountant cannot approve another suggested pair using a reserved group member.

Excel downloads include a **Group members** sheet when needed. Group rows do not populate a fictitious individual counterpart account or amount. The shared notebook export uses the same representation for groups.

Group support is deliberately limited to these complete repeated-transfer cases. It does not perform arbitrary sum searches for split transfers, net-of-fee amounts or foreign-exchange conversions.

## 4. Bank-file coverage

The current upload takes priority. Earlier validated, clean-scanned files for active banks within the same customer can provide additional dates.

- A newer statement replaces older rows within its recorded first-to-last date coverage.
- Older dates outside that coverage remain available, including earlier months from the same bank.
- Overlapping dates are excluded from the older file during loading, so they are not counted twice.
- The queued run freezes the file selection and date exclusions. Subsequent uploads do not change that run.
- Saved counterparts can survive harmless company/bank metadata edits when the actual registered company/account identity is unchanged. Current ownership/currency metadata and active-account checks still apply.
- Paused banks and other customers are excluded.
- Browser pending observations remain on their own ingestion path; statement files and pending captures are not silently combined.

This is a date-coverage replacement policy, not an append-every-upload policy. If a newer file is an incomplete extract for a previously covered date interval, older rows inside that interval are still superseded. Users should supply complete bank exports for the intended interval.

## 5. Verification using the supplied files

The read-only audit loaded all 83 raw files and four charts of accounts from `Accu_VBO/VBO/Raw Data from QBO`. The following run deliberately excluded the 94 categorized files, verifying that matching does not require those static reference files at runtime.

| Company | Raw bank entries | Engine-matched entries | Stronger suggestions | Limited-evidence candidates | No counterpart |
|---|---:|---:|---:|---:|---:|
| NGASW | 3,867 | 505 | 211 | 49 | 3,102 |
| Augusta | 2,332 | 182 | 77 | 17 | 2,056 |
| Anderson | 1,815 | 111 | 28 | 11 | 1,665 |
| JSB | 8,642 | 969 | 334 | 105 | 7,234 |
| Total | 16,656 | 1,767 | 650 | 182 | 14,057 |

These are source-bank-entry counts, before reciprocal pair grouping and human decisions. A transfer can contribute both bank sides. “No counterpart” includes ordinary purchases, sales and other non-transfer bank entries retained in the register; it is not a claim that all such rows should become transfers. The audit uses all supplied months, so its totals need not equal an application run with a narrower source snapshot.

The actual May 18 case is identified as one balanced group of six JSB withdrawals and six NGASW receipts totaling **$1,200 per side**. Both company views identify the same group membership. It is identified from the raw entries without relying on accountant coding to invent receipt identities.

Evidence and repeatable checks:

```powershell
# Raw-only matching, with supplied COA ownership metadata; no application DB access
.venv\Scripts\python.exe -m backend.audit_reference_data --raw-only

# Compare with accountant-categorized evidence as well
.venv\Scripts\python.exe -m backend.audit_reference_data

# Isolated backend tests
.venv\Scripts\python.exe -m pytest backend/tests -q

# Frontend tests and production build
cd frontend
npm test
npm run build
```

Counts, group members, source rows and examples are stored in `Documents/analysis/reference_data_audit_raw_only.json`. The pre-fix evidence remains in `reference_data_audit_baseline.json`. These local analysis files contain supplied financial descriptions and are not application seed data.

## 6. Applying the changes to your application

1. Restart the backend and its worker through the normal project startup commands so both load the revised engine.
2. Refresh the frontend, or rebuild it if serving a production build.
3. Start matching again with the required bank statements. Existing saved runs and reviews are not silently rescored or rewritten.
4. Review the new result under Transfers. Open a balanced group to inspect its complete membership before approving it.

No database migration is required: group metadata is persisted in the existing result/candidate records, and decisions/history use the existing review tables. The implementation and its tests do not clear or seed your application database.
