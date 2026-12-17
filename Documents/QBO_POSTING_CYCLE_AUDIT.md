# QBO posting cycle audit and operator runbook

Checked 21 November 2026 against the implementation and `QBO_TRANSFER_WRITEBACK_DESIGN.md`.

The supported accounting cycle is implemented. Live sandbox acceptance remains unverified: automated accounting tests replace Intuit HTTP responses, and the browser fixture uses an isolated mocked API. This is not a production certification or proof that deployed credentials can reach QBO. No real QBO ledger entry was created during implementation.

## Cycle coverage

| Step | Implemented behavior |
| --- | --- |
| Setup and import | Customer/company/bank ownership, raw statement validation, immutable observations, optional stable bank reference and statement register. |
| Match and approve | Real source membership, pair/group matching, saved AV_ descriptions, approval versions and source provenance checks. Categorized-only evidence cannot authorize a new write. |
| Connect and map | OAuth, encrypted refresh tokens, explicit environment/realm binding and local-to-QBO bank mapping. Unfinished operations preserve their original bindings through reconnection. |
| Check current books | Paginated Transfer, JournalEntry, Purchase and Deposit reads. Failed, inconsistent or capped reads block execution. Any equal bank effect within two days of the statement/effective dates is a possible duplicate. Similar transfers up to ten days away also stop posting until a Manager confirms they are different; a Manager must confirm absence and identity. |
| Prepare accounting | Explicit create/link/correct choice per company, dates, references, verified Due account IDs, exact bank effects and before/after correction fields. Saved revisions and confirmation hashes prevent executing an edited preview. |
| Create | Same-company Transfer or policy-selected JournalEntry; intercompany balanced JournalEntry per realm. Group journals preserve actual member bank lines. |
| Link | Explicitly identify an existing entry and verify its account effects, date and currency. A link is reported as existing accounting, never as a new app posting. |
| Correct | Supported Transfer fields or explicit account/AV_ description changes on JournalEntry and account-based Purchase/Deposit lines. Current SyncToken required; unrelated fields retained. |
| Authorize | Active Manager/Developer, Team posting permission and currency/amount allowance, independent approver when configured, current local period and QBO close date. |
| Execute | Server environment guard, fixed official host, durable request ID and immutable payload, per-realm lease and persisted attempts before transmission. No automatic redirect or blind new-request retry. |
| Verify | Persist returned ID, independently re-read QBO, check exact requested accounting content, then save a verified receipt. HTTP success alone cannot mark Posted. |
| Recover | Preserve confirmed company sides. Retry only unconfirmed operations; unknown requests reuse their original request ID. Saved returned IDs can be verified read-only. Manager resolution by an exact existing ID is audited; uncertain prior ownership is recorded as a link. |
| Prevent repeats | Stable reference identities scoped to environment/realm/bank; aliases for revised exports; confirmed/reserved sources excluded from new matching. Equal amounts/dates alone never deduplicate legitimate transactions. |
| Present result | Drawer receipts, paired transfers, source-based dashboard counts, register, Excel and activity distinguish approved, posted, existing and partial/uncertain outcomes. Human accounting edits do not receive unchanged-approval savings credit. |
| Bank-feed matching | Remains a separate action inside QBO. Accounting posting does not accept or match downloaded For review items. |

## Deliberate supported boundaries

New writes require verified home-currency accounting and same-currency bank legs. Cross-currency treatment needs a separate accounting design. Existing tax-bearing or linked/reconciled corrections, unsupported item lines, ambiguous ledger candidates, and missing stable source identity are blocked. The UI requires a reason and explicit identity/unreconciled attestations where appropriate. Two QBO realms cannot be committed atomically; partial success is retained for recovery and never compensated by automatic deletion.

## Operator setup and first sandbox acceptance

1. Apply migrations through `0015_qbo_execution` and restart the backend. This additive migration creates stable identities, aliases, receipts and execution leases. It was applied to the local `qbo_transfer_desk` database with all 31 pre-existing application-table row counts preserved.
2. Supply the Intuit application credentials and exact registered OAuth redirect URI in private backend configuration. Connect the intended sandbox company and confirm its realm and bank mappings. Do not switch a pending operation into a different realm.
3. Configure Manager posting allowance, independent approval policy, open local period and verified Due to / Due from account IDs where applicable. Review QBO's home currency and close date.
4. Set `QBO_WRITE_ENABLED=true` only for the intended sandbox acceptance. Production additionally requires `QBO_PRODUCTION_WRITE_ENABLED=true`. Both flags default false; implementation did not enable private deployment configuration.
5. Import a small sandbox transfer with stable bank references, match and approve it, check QBO books, choose create/link/correct, prepare the exact preview, then explicitly confirm execution.
6. Independently inspect the resulting entry in QBO, its saved receipt, dashboard/register/Excel status, and refresh/retry behavior. Repeat with existing-entry linking, a supported correction, and partial intercompany recovery before production activation.
7. Match downloaded bank-feed items inside QBO separately. Never interpret a verified ledger receipt as proof of bank-feed matching.

## Verification evidence

Final verification includes 95 passing frontend tests, a successful Vite production build, and passing isolated browser checks at desktop/mobile widths with write-guard and Viewer cases. The build retains its bundle-size advisory. The complete backend rerun passed: **266 passed, 1 skipped** in 205.67 seconds. The skipped case requires an explicitly configured disposable MySQL database; the suite retains a FastAPI/Starlette test-client deprecation warning.

The operational database is at migration `0015_qbo_execution`; its posting intents, operations and receipts remain empty. Effective sandbox and production write guards were both confirmed false. Backend execution tests exercise the real guarded write transport against deterministic HTTP doubles, including lost responses, wrong readback, stale SyncToken, roles/allowances, closed books, concurrency, revised exports, grouped bank lines, intercompany partial recovery, and realm-safe reconnection.

The isolated React browser check runs the actual posting component and nested confirmation dialogs at desktop and mobile widths, with all API traffic intercepted. It checks editable-preview invalidation, one write after explicit confirmation, receipt display, duplicate-free refresh, disabled write guards and Viewer restrictions. Run `node frontend/posting-browser-check.cjs`; local ignored artifacts are in `backend/data/posting-browser-regression/`.

The migration test that requires a disposable external MySQL URL is opt-in; the normal suite must not be pointed at the operational database. Local migration preservation was checked separately as described above.
