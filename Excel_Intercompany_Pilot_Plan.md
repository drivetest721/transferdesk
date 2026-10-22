# Excel intercompany pilot — updated plan

Date: 14 October 2026

## Scope and decision

Use Augusta and NGASW as the first two companies. Work in Excel before extending the application. Include all supplied May–August 2026 data and supporting company details for those companies. Preserve original files. No QBO changes or auto-approval.

Raw CSV inventory, before deduplication:

| Company | May | June | July | August | Total | Distinct bank/card filenames |
|---|---:|---:|---:|---:|---:|---:|
| Augusta | 659 | 700 | 717 | 789 | 2,865 | 5 |
| NGASW | 1,062 | 1,097 | 1,024 | 968 | 4,151 | 12 |

Filename identities are not yet verified account counts. All raw CSV dates parsed. This is an inventory, not a completed data-quality assessment.

## Reference rules inspected

Reviewed sheet structures, guidance, and selected rule rows from all three XLSX workbooks in Rules. Two binary XLS rule-import files were identified but their contents have not yet been decoded.

- Augusta reference uses May–June development and a July test, with category-name ambiguity and manual-review warnings.
- NGASW references include bank-specific conditions, account-to-class mapping, and manual construction guidance.
- Some NGASW rules point to Due to/from JSB Subways LLC. Treat these as historical suggestions requiring counterpart verification, not approved intercompany rules.
- Existing workbook auto-confirm labels and accuracy claims have not been independently validated and do not authorize auto-approval in this pilot.

## Work sequence and outputs

1. **Inventory and coverage:** List every raw export, categorized export, ledger report, COA, vendor list, class image, statement, and rule reference. Record company, account, month, file type, intended role, and extraction status. Verify account ownership and statement coverage. Augusta has six statement PDFs per month; NGASW has nine in May–July and eight in August. Investigate the difference without assuming a missing account.
2. **Standardize and reconcile sources:**  Preserve source filename and row/page reference. Normalize dates, signed amounts, account identities, descriptions, payees, and recorded actions. Verify sign conventions using statements and ledger evidence. Keep raw, categorized, and statement observations linked to the same economic transaction rather than stacking them as separate payments. Review repeated exports and genuine identical payments separately.
3. **Separate transfer types:** Label same-company transfers, cross-company candidates, card settlements, and non-transfer transactions. Credit card data remains available as context; card payments do not automatically count as intercompany transfers.
4. **Develop candidate rules on May–June:** Use verified bank ownership, opposite directions, equal amounts/currency, and an initial configurable 0–3 calendar-day window. Add references, account hints, counterparty names, and uniqueness as evidence. Do not force one-to-one assignments when alternatives exist. Fees, splits, FX, reversals, unknown currency, or wider date gaps go to exceptions.
5. **Build an Excel review workbook:** Include Instructions, Source Inventory, Company & Account Registry, All Transactions, Existing Rule Reference, Proposed Intercompany Rules, Candidate Pairs, Review Decisions, Exceptions, and Reconciliation. Link candidates to both original sides and prior categorization. Show rule explanation, alternatives, purpose, proposed ledger accounts, reviewer decision, and notes. Keep source values and reviewer edits separate.
6. **Test on July:** Freeze proposed rules before examining July decisions. Use historical categorization as comparison evidence, with accountant review resolving disagreements. Report confirmed and rejected pairs, ambiguous candidates, unresolved counterparts, and precision among reviewed suggestions. State denominators and leave coverage unknown where no complete reviewed answer set exists.
7. **Final August holdout:** Freeze revised rules before testing August. Record performance and exceptions separately from July. Some supplied references already incorporate July and contain August commentary, so this is a chronological backtest rather than a fully blind experiment. Record which rules were informed by later data.
8. **Reconcile and hand over:** Account for every candidate and every reviewed decision. Check both companies' recorded treatment and available statement evidence. Do not claim intercompany balance reconciliation without opening balances and complete ledger activity. Document remaining source gaps and rules accepted by the accountant before resuming application development.

## Boundary of the two-company pilot

Do not assume Augusta and NGASW transact with one another simply because both have reference rules. First establish actual cross-company activity. Transfers involving Anderson or JSB remain visible as outside-pilot counterparts; use those companies' supplied records for targeted corroboration if needed, but keep full processing scoped to the selected two. If there are too few confirmed Augusta–NGASW pairs, document the evidence and recommend a better-connected pair rather than manufacturing matches.

## Completion criteria

- Every supplied file in scope is inventoried, with any unreadable or unused source explained.
- Account ownership, amount direction, duplicate handling, and month coverage are documented.
- Every suggested pair has traceable evidence and a review status; no transaction is confirmed in conflicting pairs.
- Unknown purpose, missing counterparts, and questionable prior categorization remain explicit exceptions.
- July and August results are separated from rule-development results.
- The Excel workbook and reviewed rules define the requirements for later software implementation.
