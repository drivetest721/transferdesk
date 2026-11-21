# Matching algorithm: implemented behaviour and remaining work

> Superseded by the [20 November matching implementation update](MATCHING_IMPLEMENTATION_UPDATE.md), including 99% reference matches, the revised review queues and balanced groups.

Reviewed 19 November 2026 against the repository architecture, the earlier pipeline audits and your latest requirements. This is the current matching policy; older audit documents describe earlier behaviour.

## 1. Intended result

Reduce the accountant's search work by comparing bank entries across the selected customer's registered companies. Identify the strongest eligible counterpart, show up to three alternatives, and explain each outcome. A proposed pair is not an accounting approval or a QuickBooks posting.

| Queue | Current rule |
|---|---|
| Ready to Post | Evidence score **above 90%**, unique mutually supported identity, and no blocking bank exception |
| Needs review | Evidence score **50% through 90%, inclusive**; or a stronger score whose identity or exception checks still require review |
| Manual review required | Candidate score **below 50%**, plus entries with no eligible counterpart |
| No match found | The no-counterpart status within the manual queue; keep the entry visible and explain what is missing |
| Approved / Posted | Separate existing accountant decisions / corroborated existing QBO records; a score never creates these states |

Scores describe rules satisfied, **not a measured probability or a guarantee of accounting accuracy**. Exactly 90% is Needs review, not Ready to Post.

The manual queue intentionally includes ordinary bank entries that may not be transfers, because you asked to keep every entry visible. It is not a claim that each one should be paired. The Ready summary also retains the existing behaviour of including saved approvals awaiting the posting workflow; the row itself is labelled Approved.

## 2. The complete file-to-result flow

1. Select the customer, company and registered bank. Validate one raw file per bank, file size/type, scan result, dates, descriptions and signed amounts. Supplied account information must agree with the selected bank.
2. Save the uploaded file and its raw entries. Build a fixed source snapshot using that upload and eligible saved bank files from the same customer. Matching does not cross customer boundaries.
3. Compare exact opposite amounts, within an inclusive two-calendar-day window, between different banks. Compare both same-company and other-company entries.
4. Give explicit bank references priority over account-free candidates. Reject contradictory references, incompatible known currencies, wrong directions and conflicting historical account evidence.
5. Rank eligible pairs by reference/accounting evidence, then closest date within that evidence level. Require a unique best candidate in both directions before identifying a pair. Reserve identified bank entries so they cannot be assigned to incompatible pairs.
6. Calculate the evidence score. Assign the review queue using the table above. Preserve supported counterpart details even when the queue requires review.
7. Show up to four eligible options: the primary recommendation and up to three alternatives. Ties remain ties; displayed order never establishes identity.
8. Keep all remaining raw focus-bank entries visible. Missing ownership/classification is never guessed. Accountants can exclude non-transfers explicitly.
9. After more bank files arrive, **run matching again**. Newly supplied evidence can resolve a previously unmatched entry. Earlier runs and reviews remain historical snapshots.

## 3. Bank-reference examples

**Example:** account 5354 pays $900 with `Transfer to xxx5504`. Account 5504 has a unique opposite $900 entry within two days, with no conflicting reference. Verified raw-bank evidence scores 95% on the same date, 93% one day apart, or 91% two days apart. The pair can be Ready to Post.

**Example:** the description names 5504 but the proposed bank is 5528. Reject that candidate even if its amount/date agree. Never substitute a convenient wrong bank.

**Example:** account 5504 contains two indistinguishable same-date $900 receipts. The account reference identifies a bank, not which bank entry is correct. Keep the options in review; do not claim certainty.

**Example:** no descriptions contain bank numbers, but both verified raw entries indicate a transfer, have exact opposite amounts on the same date and uniquely support each other. This can score 95%. A later date, missing ownership or ambiguous entries cannot use this rule.

**Example:** a generic Payment and Deposit happen to have opposite amounts. They are now compared and may be displayed as low-confidence manual suggestions. Amount/date coincidence alone does not establish that they are a transfer.

## 4. Audit findings and changes implemented

| Area | Finding before this review | Current implementation |
|---|---|---|
| Queue assignment | Mostly followed engine identity labels, independently of score bands | Consistent >90 / 50-90 / <50 categorization in Transfers and backend filters/exports |
| Explicit account on one side | A clear unique pair could be capped at 85% | Verified unique raw-reference pairs receive a date-sensitive 91-95% score |
| No-account exact transfers | Earlier special rule scored exactly 90% | Strong, unique exact-date transfer evidence scores 95% |
| Plain descriptions | Candidate generation required transfer wording or account evidence | All eligible opposite amount/date entries can be considered; weak evidence stays manual |
| Repeated amounts | Could produce many visible rows | Internal ambiguity checks keep the full candidate set; display is bounded to four options per source |
| Unknown classification | Previously omitted or shown outside Transfers | Entries remain visible; suggestions can be shown without forcing an interbank/intercompany label |
| Missing counterparts | Some raw entries were absent from Transfers | No match found remains visible within the manual queue |
| Conflicting banks/currencies | Must never become matches | Hard exclusions remain in place |
| Human workflow | Approval, exceptions and posting can be confused with matching | Human overrides remain separate; blocked exceptions do not become ready because of a score |
| Data retention | Upload count differs from transfer count | Raw register retains entries; pair grouping and count explanation distinguish bank entries from transfer rows |

The active application retains the existing React -> FastAPI -> database -> queued shared-Python-engine architecture. This review does not replace it with a new matching service.

## 5. What still needs implementation or validation

| Remaining item | Why it matters / suggested priority |
|---|---|
| Accountant-labelled validation set | **Next priority.** Review real accepted and rejected examples; measure false matches, missed matches, approval without changes and time saved. Passing software tests does not establish production accounting accuracy. |
| One-to-many / many-to-one transfers | A single bank payment may settle several receipts. Current matching is one bank entry to one bank entry. |
| Fees, net settlements and foreign exchange | Current rules require exact opposite amounts. Different currencies, exchange differences or bank fees require an explicit reconciliation model; do not relax amount matching globally. |
| Transaction identifiers | Reliable bank transfer IDs, check/reference numbers or QBO links could resolve repeated amount/date ties. Their extraction and validation need a separate evidence rule. |
| Duplicate four-digit bank suffixes | If two companies own banks with the same last four digits, that suffix alone cannot establish ownership. Full verified account identifiers or another independent bank identifier are needed; do not auto-resolve the collision. |
| Bulk non-transfer triage | Unrelated purchases/deposits may remain in the broad manual queue. Individual exclusion exists; controlled bulk exclusion and remembered, reviewable non-transfer rules would reduce repeated clicks. |
| Incremental statement coverage | The selected saved source is a bank-file snapshot, not an append-only merge of every historical file. Upload all required months together until overlapping/incremental statement merging is implemented and verified. |
| Automatic reassessment scheduling | New files are used when a new matching run is started. Continuous background rematching and review migration need explicit conflict/staleness handling. |
| Reviewer feedback across runs | Decisions are audited per run. A controlled learning/feedback layer must not silently carry a rejected or approved pair onto changed source data. |
| Real QBO posting | Ready to Post is a review category. Actual posting is not enabled; connection, period controls, duplicate prevention and posting verification remain separate integration work. |
| Live pending-bank capture | The extension remains subject to the original access restrictions. This matching review does not authorize or introduce live pending-feed scraping. |

## 6. How to assess whether workload is decreasing

Use distinct bank-entry / transfer counts consistently. Track: correctly identified pairs approved without change; suggestions corrected by a human; false ready recommendations; unmatched entries later resolved after missing files arrive; manual-review count; and accountant time per reviewed pair. Do not optimize only for a larger green count.

The immediate review should focus first on a small labelled batch containing clear bank references, generic descriptions, duplicate amounts, different-date postings and missing counterpart files. Retain all results and compare the actual selected bank entries, not just their scores.
