# How Transfer Desk Works

Read-only explanation of the current implementation. Example figures are illustrative, not live company results. The same content is in the application sidebar under **How this works**.

## 1. Start with Dashboard: whose data am I seeing?

The customer and company in the header set the review context. Dashboard loads one completed matching run for that company. By default it selects the latest completed run; the Matching run selector lets you inspect an earlier completed snapshot. Runs are not added together.

The Transaction month filter uses the source bank transaction date, not the upload date or approval date. It updates transaction KPIs and charts together. With no completed run, the page shows an empty state. If a newer run failed or is still processing, the previous completed snapshot remains visible with a notice.

A run is a saved package of input files, configuration, results and reviews. The latest completed run may come from statement files or the separate pending-JSON bridge. Dashboard does not combine both source types into one economic ledger.

Total transactions currently counts distinct transfer-related SOURCE entries in that run, plus transfer entries needing classification. Ordinary bank purchases/payments that are outside the transfer review are excluded. This is not the total number of rows in all uploaded bank files, and it is not a lifetime total.

**Example: a file contains 1,000 bank rows. If 120 appear in the transfer review or classification list, the dashboard total is 120. A source entry with three counterpart suggestions still counts once. An interbank transfer can contribute two source entries when both bank legs are in the focus company; one movement is therefore not always one dashboard transaction.**

## 2. Every transaction tile: calculation and meaning

Each eligible source ID is counted once. The main percentage beside each count is count ÷ Total transactions × 100, rounded to one decimal where needed. The denominator is the selected company/run/month total, including already-mapped entries.

Already-mapped evidence takes precedence. Other entries are assigned to exactly one of: approved unchanged, approved with human input, approval details unavailable, engine match to check, or manual work. Processed by this tool is a covering total, so do not add that tile to the other tiles.

| Tile | How the current application counts it | What it does not establish |
| --- | --- | --- |
| Total transactions | Distinct transfer-related source IDs, including unclassified transfer entries. | All raw bank rows or unique transfer pairs. |
| Already mapped | Entries with explicit corroborated existing-QBO-match evidence. | A bank reference, an ADD suggestion or a generic engine match is not enough. |
| Processed by this tool | Total transactions minus Already mapped. Includes matches, suggestions and unresolved work examined. | It does not mean every entry was successfully matched. |
| Engine matches to check | New work with engine status matched, not yet reviewed, and no outstanding coding/review hold. | It is not human approval or a QBO posting. |
| Approved without changes | A saved Reviewed decision accepts the engine-identified counterpart, with no saved prior rejection or different counterpart selection. | Writing a note alone does not make it a changed match. |
| Approved with human input | A Reviewed decision selects a suggestion, a different counterpart, or follows a saved rejection/different counterpart. | Human review time is not directly measured. |
| Manual work required | New work not reviewed and not ready as an unflagged engine match: uncertain suggestions, missing counterparts, classification, coding conflicts, held/rejected candidates. | These entries have not necessarily been completed manually. |
| Approval details unavailable | Shown only for reviewed entries whose saved candidate/counterpart provenance cannot establish unchanged versus changed. | The application does not guess which approval type occurred. |

**Illustrative arithmetic only: total 100 = already mapped 20 + processed 80. The 80 can contain approved unchanged 30 + approved with input 10 + engine matches to check 25 + manual work 15. The first percentages are 20%, 80%, 30%, 10%, 25% and 15% respectively. They are overlapping summary tiles, so all tile percentages are not expected to sum to 100.**

## 3. Time tiles: assumptions, measured runtime and savings

Manual matching / transaction is your saved seconds-per-entry benchmark. It is not a stopwatch of an accountant. Its 100% label is the baseline. Review benchmark is also your estimate and is saved to your database user profile.

Tool average per new-work entry = measured whole-run processing seconds ÷ whole-run Processed by this tool. Tool + review / transaction = that average + your review benchmark. Its percentage compares assisted time with your manual benchmark.

Estimated savings = approved-unchanged count × (manual seconds − review seconds) − tool average × selected new-work count. Savings percentage divides that result by approved-unchanged count × manual seconds. Only unchanged approvals receive savings credit; allocated tool time for all selected new work is deducted.

Loading, evidence checks and matching are timed. Upload, antivirus, queue wait and actual human review time are excluded. With missing runtime, missing benchmarks or no unchanged approvals, savings are unavailable. A negative estimate appears as Estimated extra time. Month filtering allocates whole-run average time; it does not independently measure that month.

**Illustrative example: 80 processed entries, 8 seconds runtime, 30 unchanged approvals, 120 seconds manual and 20 seconds review. Tool average = 0.1 second; assisted time = 20.1 seconds (16.8% of manual time). Savings = 30 × 100 − 80 × 0.1 = 2,992 seconds, about 49 minutes 52 seconds, or 83.1% of the manual baseline for those 30 approvals.**

## 4. What each chart counts

Hover or keyboard-focus chart bars to see detailed counts and their stated percentage denominator. Bars are currently static; clicking does not open drill-down. The bank chart counts transfer-review entries, while the monthly average on a Settings bank card uses all raw bank observations in its latest completed snapshot. Those totals can differ.

| Chart | Counted data | How to read it |
| --- | --- | --- |
| Monthly activity by bank | The same distinct source entries used for transaction KPIs, grouped by source account and transaction month. | Each bank/month bar stacks existing mappings, approval categories, engine checks and manual cases. Hatched areas distinguish existing mappings and manual work. |
| Interbank and intercompany matching | New work only, excluding already mapped, split by transfer kind and engine matched / suggested / missing. | Needs classification may appear separately. Human approval does not rewrite the original engine outcome. |
| Matching with bank-account references | New work split by whether the description has a supported masked/ending-in four-digit reference pattern. | This is a text-pattern split, not proof that ownership or a counterpart was verified. It is not every possible account-number format. |

**Example: bank 5354 can have 1,000 raw entries across four calendar months in Settings (average 250), while its transfer-review bar shows only 120 eligible entries across those months. An empty month inside the Settings date range still contributes to its calendar-month divisor; partial months are not adjusted.**

## 5. Three source types kept separate

Current raw-file uploads do not accept categorized exports, COA files or PDF statements. Those older/reference materials helped establish the initial registry and evidence; they are not automatically parsed whenever you add a new company. Existing-source corroboration requires actual evidence; raw-only imports can legitimately show zero Already mapped.

| Source | How it enters | What matching uses |
| --- | --- | --- |
| Raw bank files | You select a registered company/bank and upload CSV, XLSX or XLS. | Current upload plus eligible saved raw files from that customer. |
| Captured pending observations | Chrome extension sends normalized fields from JSON files you explicitly select. Live capture is disabled. | Latest supplied pending capture per eligible bank, through a separate pending-only run. |
| Recorded QBO book entries | The existing read-only OAuth Accounting API integration, if configured and authorized. | Saved separately as recorded-book snapshots. They are not automatically inserted as pending/raw movements. |

**Example: a pending row marked ADD, Rule or ReadyToGo is still a pending observation. It does not become Already mapped or Approved without changes because of those labels.**

## 6. Receiving a file: from selection to a saved matching run

1. A Manager registers the customer, company and bank in Settings. Choose the source company in the header and the source bank in Import bank files.
2. Add one raw file per bank in the check. Different banks can be added by switching header companies within the same customer. Added files retain their original company/bank association; the final header company becomes the focus company and must have a raw file in this upload.
3. The page shows filename, extension and size. Maximum 30 MB per file and 150 MB per upload. An actual antivirus scan runs before parsing. Unsupported, oversized or failed-scan files are rejected.
4. Validation checks required dates, descriptions and nonzero signed amounts, and an Account column when supplied. That column must identify the selected source bank. The bank number in a narrative usually identifies the other bank.
5. A validated import stores original bytes, hashes, source bank/company IDs, configuration versions, row count and date coverage in MySQL. Invalid imports show errors and cannot start matching.
6. Find transfers uploads/scans/validates if needed, selects eligible saved counterpart files, freezes the complete input set, and queues a run. The worker loads it through the existing matcher, saves results and opens Transfers.
7. The fixed snapshot preserves what was used. A later upload does not change an earlier run. Missing local working files can be restored from database blobs.

**Example: choose NGASW / 5354, then upload Date, Description, Amount rows. -900 is money out; +900 is money in. If an Account column says 5504, validation rejects it. Without an Account column, the selected bank is authoritative: the application cannot independently prove the source bank merely from a filename or narrative.**

## 7. If I upload ONE file, what is it matched against?

One file per bank does not mean one file in the entire matching run. Your upload takes priority for its selected bank. The backend adds the most recently uploaded ELIGIBLE saved file for every other active Bank account in the same customer, including other companies.

Eligible means validated raw data with a clean scan, registered ownership context, active customer/company/bank, and matching company/bank configuration versions. Legacy, invalid, paused and mismatched-version sources are not silently reused. This selection is by saved import time, not by newest transaction date.

The Saved bank files available for matching section lists reusable banks, row counts, sizes and date coverage. A saved file is not automatically refreshed from QBO and raw CSV sources have no automatic 24-hour freshness cutoff. Check coverage before trusting completeness.

A new file replaces that bank snapshot for future runs; it is not appended to older months. Other banks keep their eligible saved snapshots. Older files and results remain historical database records. No saved counterpart means no invented counterpart.

| File in this run | Why it is selected | What it can support |
| --- | --- | --- |
| New NGASW / 5354 file | You uploaded it now. | Source entries for the selected company. |
| Saved NGASW / 5504 file | Latest eligible saved snapshot for another bank in NGASW. | Possible interbank counterpart. |
| Saved JSB / 0143 file | Latest eligible saved snapshot for a bank in another company under the same customer. | Possible intercompany counterpart. |
| No saved Augusta bank file | No usable counterpart observations exist for that bank. | Ownership may be known, but an actual transaction cannot be populated. |

**Example: you upload September-only data for 5354, replacing its saved May–August snapshot in the next run. May–August is not carried forward automatically. Upload a combined May–September file if you want all five months checked. If the saved counterpart file stops in August, September transfers can remain missing until that bank is updated.**

## 8. What “mapping” means: three different decisions

Local bank IDs and company ownership matter. Last-four account numbers are not globally unique across companies. QBO bank ID 567 in one realm is a different identity from 567 in another realm. Account labels in the entry preview are not validated QBO posting account IDs.

| Mapping | Who/what establishes it | What it does |
| --- | --- | --- |
| Source bank ownership | Manager registers a bank under the correct company; pending bridge adds an explicit realm + QBO bank ID binding. | Tells the system where an imported observation belongs. |
| Transaction counterpart | Existing engine checks amounts, dates, account references, ownership and competing options. Accountant reviews the proposal. | Links a specific withdrawal to a specific receipt, or leaves suggestions/missing status. |
| Intercompany accounting labels | Settings → Intercompany accounts stores the account names for each company pair. | Builds the proposed accounting-entry preview; it is not itself proof of a bank transfer or a live QBO posting. |

**Example: the source belongs to NGASW bank 5354, its description names 0143, and the registry says 0143 belongs to JSB. This identifies a possible intercompany destination. The actual +900 JSB row must still be present and satisfy matching checks; ownership alone cannot manufacture that receipt.**

## 9. How an actual transaction match is proposed

1. Normalize signed amounts to integer cents. Look for an exactly opposite amount: a -900 withdrawal needs a +900 receipt.
2. Require the two transaction dates to be within two calendar days, inclusive. Known conflicting currencies reject a pair; missing currency remains an uncertainty, and no FX conversion is performed.
3. Build interbank candidates between different bank accounts in the focus company and intercompany candidates with another company. The engine constructs interbank candidates first, but this does not mean all interbank items have already been human-approved or eliminated.
4. Check supported bank references and transfer-direction wording. If a description identifies 5504, do not select 5471 merely because its date/amount look right. Reciprocal references are stronger evidence than an amount-only coincidence.
5. Require transfer/reference evidence. Two ordinary unrelated payments are not forced into transfers. Without a bank reference, qualifying transfer wording can create suggestions, but does not guarantee a confirmed identity.
6. Rank evidence and competing candidates. A uniquely supported pair still needs the strict ownership, duplicate, date, amount and reference checks to receive engine matched status. An account suffix alone, or a score above 85, is not the acceptance rule.
7. Keep equal-looking rows with different identities. Several possible +900 receipts, repeated rows, one-sided references or conflicting evidence can remain suggestions. If ownership cannot determine interbank versus intercompany, retain the entry under needs classification.

**Example: NGASW 5354 has -900 on 10 June saying transfer to xxx5504. NGASW 5504 has +900 on 11 June saying transfer from xxx5354: possible interbank pair. JSB 0143 has a different +900 on the same date: the explicit 5504 reference prevents substituting 0143. If two valid 5504 receipts compete, show the alternatives instead of promising certainty.**

## 10. Transfers, human review and Excel

Transfers shows the focus company source entry, counterpart details or candidate options, evidence, score and status. Company selection loads that company’s latest completed run. Transfer type, source account, transaction month, search and status filters narrow the current result; they do not rerun the matcher.

Matched means a supported bank-pair identity. Suggested means a candidate needs judgment. Missing means an actual compatible counterpart is unavailable; identifying an account from text does not fill in a nonexistent transaction.

Mark reviewed saves the selected candidate, note, actor, time and record version. Keep for review and Reject candidate save their own decisions. Period checks, bank-pair exceptions, reserved counterparts and stale-edit checks can block acceptance.

Review history belongs to a run. A new statement matching run does not silently inherit old approvals. Uploading for company A does not automatically recompute company B’s dashboard; run with B as focus to update its own results.

The score colors are above 85 green, below 50 red, and 50–85 yellow. A score is supporting evidence, not a measured accuracy probability. Highlight settings affect emphasis, not hard amount/date/reference requirements.

The accounting-entry table is a preview. Review and Excel export save/show application decisions; neither posts to QBO. Excel exports Interbank and Intercompany sheets with separate source/counterpart fields. Unclassified entries remain visible in the app and are not forced into either sheet.

**Example: an accountant accepts a suggested receipt after inspecting both bank records. That source can become Approved with human input on the selected run’s dashboard. The original engine outcome chart can still count it as Suggested, because accountant approval and algorithm outcome are different measurements.**

## 11. A NEW bank arrives under an existing company

1. A Manager opens Settings → Companies & banks and adds the bank under the correct company. Supply the real last four digits, bank/account name, status and known currency/ownership information; do not invent missing information.
2. Confirm the account is active and ownership is correct. It now appears in that company’s source-bank selector. The application does not automatically register a bank merely because its number appears in an uploaded description.
3. Select that bank and upload its one combined raw file. Supply the required months in that file. Existing eligible bank files in the same customer become the comparison set for a new file-based run.
4. If an older source bank’s description names this new bank but no actual counterpart file was previously available, the new run can now find candidates. Earlier saved results do not rewrite themselves.
5. For the JSON bridge, a Manager must additionally map this company realm + QBO bank ID to the local bank. An OAuth accounting-bank mapping is not automatically reused as pending-source authorization.

**Example: add NGASW / 7777, then upload its +900 receipt referencing 5354. If the saved 5354 file includes the compatible -900 row, a new NGASW run can compare them. If 5354’s saved file lacks that date, upload an updated 5354 file too.**

## 12. A NEW company arrives with its files

1. A Manager adds the company under the correct existing customer, or creates a separate customer if it belongs to a different group. Matching does not cross customer boundaries.
2. Register its bank accounts first, verify ownership and activate the ones in use. Uploading an unknown company/bank file does not automatically create trusted master data.
3. Company-pair relationships appear automatically in Intercompany accounts for companies in the same customer. Fill or verify the actual Due To/From account labels. New relationships do not automatically obtain correct accounting labels from a raw file.
4. Choose the new company as focus, select each source bank and add its raw file. The new run compares against eligible saved banks across that same customer. The new company must contribute at least one file to that upload.
5. Run existing companies again when you want their own dashboards/results to include the new counterpart coverage. Their historical snapshots remain unchanged.
6. Set company period dates if required. A closed/not-started period, or transaction dates outside its configured range, needs an existing Manager permission with a reason before matching/review; permissions last ten business days on the application’s Monday–Friday basis.

**Example: River LLC joins customer VBO with bank 7777. Once registered and uploaded, River can be compared with saved NGASW, JSB, Augusta and Anderson banks in VBO. A River company under a different customer is excluded. A new pair card does not mean River’s Due To/From accounts or transfers are already verified.**

## 13. Chrome JSON bridge: a separate complete flow

1. A Manager explicitly maps the local bank to its authorized company realm and QBO bank account ID. Pair the extension from the signed-in app using a one-use five-minute code; paired access lasts up to 30 minutes and is session/company scoped.
2. In the extension, select the mapped company/bank and an authorized JSON file. Optional account metadata must identify that exact account. The extension reads the chosen file only; it makes no QBO calls or hidden page/network capture.
3. The local API accepts normalized fields, source IDs, capture time and file digest. It limits requests to 1 MB / 2,000 rows and rejects mismatched banks/realms, malformed data and unrelated/secret fields.
4. Store a pending observation by realm + QBO bank ID + source pending ID. Repeating a batch does not insert it again. Changed observations retain batch/audit history; different IDs with equal amounts remain separate.
5. Coverage is declared complete only when declared total equals actual distinct supplied rows, starts at offset zero and has no further-page/gap indication. Missing import means Unknown / Not synced. A supplied zero total counts as zero only with valid complete coverage.
6. Find transfers from pending imports uses the latest reported capture for each eligible, authorized bank in the focus customer, excludes captures older than 24 hours and feeds the existing matcher. It does not combine those rows with saved CSV statements or recorded-book fetches.
7. Historical observations are retained, but unseen rows from an older capture do not automatically enter the newest capture’s matching set. A complete zero capture does not mark old rows posted/deleted. Semantically unchanged pending inputs reuse a saved queued/completed matching run.
8. Capture time is supplied by the file or defaults to local import time. It is not verified bank-feed freshness. Rule suggestions, ADD/MATCH/TRANSFER labels and ReadyToGo are observations, not executed QBO actions. Live capture and QBO write-back remain disabled.

**Example: declared 559, supplied 300 = incomplete, not a full 559-row snapshot. A later three-row capture is not merged into a fabricated complete set. QBO bank ID 567 in realm A and 567 in realm B remain distinct, even though the numbers match.**

## 14. What is saved, and where history comes from

Local files used while processing are working copies; the database preserves new-workflow inputs and results. Browser storage keeps navigation/run pointers rather than transaction decisions. Starting a new run preserves earlier records; it is not a deletion or a posting.

| Information | Stored in MySQL | What to expect |
| --- | --- | --- |
| Customers, companies, banks | Registry tables | Active/paused state, ownership, details and configuration versions. |
| Raw file sources | imports and uploaded_files | Original bytes, hashes, validation results and date coverage. |
| Matching snapshot and results | runs, transaction_observations, match_candidates | Frozen source list, configuration, normalized rows, candidate evidence and runtime. |
| Human decisions | reviews and review_history | Selected counterpart, note, actor, timestamp and version for that run. |
| Settings and benchmarks | workspace_preferences and user_preferences | Intercompany labels, policy, exceptions, permissions and saved time assumptions. |
| Pending bridge | pending mapping/token/batch/observation tables | Separate realm/bank identities, credential hashes, supplied coverage and observation history. |
| Recorded QBO books | qbo_connections, qbo_bank_links, qbo_fetches | Separate authorized accounting-book snapshots; not a pending feed. |
| Activity and diagnostics | audit_events and request_logs | Business events and request outcomes; not exported as accountant transaction Excel. |

**Example: a saved run can still be read after a page refresh. Replacing a bank file changes the comparison set for a future run, while its earlier file bytes, result and human review remain historical records.**

## 15. Settings, roles, exceptions and notification history

Navigation and controls depend on role. The existing file/bookkeeping workflow retains its workspace-role access model; company assignments are not universal company-isolation controls. The pending bridge adds explicit assigned-company and paired-token scope enforcement for pending observations and their runs.

| Area | What it controls | Practical effect |
| --- | --- | --- |
| My profile | Display details, date order, timezone and personal preferences. | Changes presentation; it does not alter stored transaction dates or amounts. |
| Companies & banks | Customer/company hierarchy, bank ownership, names, managers, statuses, periods and connection details. | Pause prevents new use. New banks must be registered before uploading. Saved configuration versions protect run inputs. |
| Team access | Viewer, Reviewer, Manager and Developer roles, assignments and saved allowances. | Viewer reads; Reviewer imports/runs/reviews; Manager manages workspace configuration; Developer also has technical logs. Future posting allowances do not enable QBO posting. |
| Intercompany accounts | Automatically listed same-customer company pairs and saved account labels. | Accountant-approved names feed previews. Registering a company does not verify its account labels. |
| Bank-pair exceptions | A coded condition between selected banks: all transfers, amount limits or description text. | Actions can require a note, require Manager review, block approval or warn. A block cannot be accepted while that rule is active. |
| Matching preferences | Evidence highlighting and saved transfer/journal, second-approval and related policy preferences. | Examples explain intent. Fixed amount/date/reference checks remain. Saved posting preferences do not execute QBO writes. |
| Notification rules | Event/condition, recipients and HTML email configuration. | A preview shows a template. Actual delivery needs the configured email service and worker; a preview is not proof an email was sent. |
| Bell and Notifications | Read/unread state, archive and previous/next reader navigation. | Portal shows this month and last month on the Asia/Kolkata calendar. Older stored notices are hidden rather than deleted. |
| Transaction log and Audit history | Recorded business actions, reviewers, notes, times and before/after changes. | Use a transaction history to understand a decision; use audit history for configuration changes. History cannot be edited in the reader. |
| Developer logs | Technical request outcomes for Developer access. | Troubleshooting information, not an accountant transaction export. |

**Example: a 5354 → 5504 exception can require a Manager with a reason, while a different bank pair only shows a warning. A green matching score does not override an active block or closed-period restriction.**

## 16. How the confidence score is calculated

The existing scoring function adds evidence points after the amount, date and reference compatibility checks pass. A conflicting account reference, non-opposite amount or date gap above two days fails the checks. The displayed score is not a measured probability.

After adding points, the lowest applicable cap limits the result. Incomplete ownership caps it at 75; no account reference or historical target caps it at 49; competing counterparts cap it at 60; repeated source rows cap it at 49; a categorized-only counterpart caps it at 75; inferred direction caps it at 60; missing currency caps it at 95. Without reciprocal references or the supported corroborating accounting evidence, the cap is 85.

Acceptance is a separate strict bank-identity decision, not score ≥ highlight percentage. Ownership and unique bank identity, absence of duplicated source rows, opposite amounts, the date window and reciprocal/corroborating evidence matter. A yellow candidate can still have engine matched status; green does not replace human review or authorize posting.

| Evidence | Points | Current condition |
| --- | --- | --- |
| Exactly opposite amount | 25 | Amount/date/reference checks must pass before scoring. |
| Date proximity | 15 / 12 / 10 | Same day / one day apart / two days apart. |
| Bank ownership | 10 or 5 | Both sides verified with unique suffix ownership / incomplete ownership. Caps still apply. |
| Account-reference evidence | 30 / 20 / 15 / 0 | Reciprocal references / one-sided reference / supported historical target without references / none. These alternatives are not added together. |
| Categorized evidence | 5 per side | Only when that source actually has categorized evidence; raw-only imports normally do not. |
| Transfer evidence on both descriptions | 5 | Both descriptions satisfy the supported transfer-evidence rules. |
| Uniquely resolved candidate | 5 | The engine resolves a unique supported counterpart. |

**Illustrative raw-only pair: opposite amounts 25 + same date 15 + verified ownership 10 + reciprocal references 30 + transfer evidence on both sides 5 + unique candidate 5 = 90. With a two-day gap, date points become 10, giving 85 (yellow), even if strict identity checks still establish the pair. Neither score is a promise of 90% or 85% real-world accuracy.**

## 17. Current limits to consider before requesting changes

The Total transactions label covers transfer-review entries, not every imported bank row. A separate All imported bank rows KPI would require a different definition; it should not be silently substituted.

File-based matching currently replaces one bank snapshot rather than incrementally merging months. Raw sources have no automatic age expiry. A visible source-by-source confirmation step or freshness policy could be a future choice.

Dashboard is one selected company/run/month snapshot, not a cumulative all-company accounting report. Both interbank bank legs can count; adding company dashboards does not produce unique transfer counts.

Raw uploads do not prove that entries have already been posted in QBO. Existing recorded-match evidence can be absent. A live QBO book fetch is not automatically reconciled with the pending/raw source set.

Amount/date/account evidence does not resolve every repeated transfer, fee, split payment or FX movement. Missing/ambiguous items need actual evidence and human review; no 100% accuracy guarantee is implied.

Registering a company creates possible relationships, not automatic Due To/From account choices. Changing company/bank settings can make previously validated files ineligible until re-uploaded against current settings.

Manual time and review time remain assumptions. Estimated time savings are not measured staff productivity. Algorithm matching, human review and QBO posting are separate states.

Use this page to identify the exact behavior you want changed. The explanations describe the current implementation; reading this guide does not change settings, source files, matching rules or accounting records.

**Example change request: “Keep May–August bank history and append September, with explicit overlap handling” is a different requirement from today’s “replace the bank snapshot.” Both the retention rules and dashboard denominator would need to be decided before implementation.**
