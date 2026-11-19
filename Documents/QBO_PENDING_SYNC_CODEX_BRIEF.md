# Codex implementation brief: QBO Pending Sync Bridge

## Mission

Extend the **existing** multi-company intercompany-matching application with a read-only, user-initiated Chrome extension and a secure local ingestion interface. The immediate milestone is: **a user clicks “Sync Pending Transactions,” sample or otherwise expressly authorized transaction observations arrive in the existing application, and the existing matching algorithm can use them**. Do not create a second matching engine or rebuild the application.

## Business context

- An accountant uses a single QBO login to switch among approximately four or five separately identified QBO companies (each company/realm has its own accounting data and bank accounts).
- Bank feeds appear under **Bank Transactions → Pending / For review**. A QBO rule suggestion is not a posted accounting entry.
- The existing repository already has OAuth connections for accounting-book records, bank imports, review/audit controls, and an intercompany matching engine. Inspect the repository to verify how each currently works.
- The current blocker is acquiring **pending feed rows**, not building a new matching algorithm.
- Deployment preference: Windows, local machine or LAN, Python backend; no new Node.js runtime requirement for deployment. A Chrome Manifest V3 extension naturally uses browser JavaScript.
- Do not request direct bank credentials or establish separate bank aggregators.

## Non-negotiable scope and access boundaries

1. **No QBO writes:** no Post, Match, Add, Exclude, rule changes, journal entries, or ledger modifications. Do not automate these buttons.
2. **No live internal-endpoint collection in this milestone.** The browser's observed `/ats/v1/.../banking/getTransactions` and `getInitialData` responses are **undocumented internal web interfaces, not approved public APIs**. Do not replay their requests, intercept private network responses, extract QBO cookies/tokens/CSRF/API keys, or bypass access controls. Live collection adapters must remain disabled until the owner obtains clear authorization and the collection mechanism is reviewed. A login or DevTools visibility alone is not proof of such permission.
3. Implement a working end-to-end **fixture / user-supplied JSON import bridge** now. Provide an interface for a future approved capture adapter, but do not silently activate it.
4. Never log secrets or raw authentication headers. The prior copied-fetch example contained credential material; do not embed it anywhere.
5. No destructive database migrations or breaking changes. Preserve existing workflows and uncommitted user edits.
6. No external SaaS transfer of financial data. Store locally; use authenticated localhost/LAN connections.
7. Treat user-provided test JSON and CSV as untrusted input; validate and constrain size, content and company access.

## Repository investigation before implementation

Read `AGENTS.md`, then inspect `PROJECT_UNDERSTANDING.md`, `PROJECT_TECHNICAL_DEEP_DIVE.md`, `QBO_LIVE_CONNECTION_GUIDE.md` if present. Review actual source, not just documentation. Determine:

- Python backend entry point, current authentication/session controls, allowed origins and API conventions.
- QBO company/realm model, bank-account mapping and OAuth integration. Never repurpose OAuth accounting records as pending feeds.
- Bank import tables, source provenance, duplicate protection, audit/run history, and existing review/period locks.
- Matcher input contract, entry point, transaction sign conventions, and whether it expects file-based runs or normalized rows.
- Existing frontend patterns for company/bank switching, import status and matching review.
- Current test tools. Note that app-QA browser scripts are not necessarily production QBO collectors.

Produce a short implementation plan listing exact repository files to modify. Reuse existing models/services wherever possible.

## Target design

```mermaid
flowchart TD
  A["Chrome extension: user action"] --> B["Authorized fixture / user-supplied observations"]
  B --> C["Authenticated local sync API"]
  C --> D["Pending observation staging"]
  D --> E["Existing matching engine"]
  E --> F["Existing review dashboard"]
```

The Chrome extension is a **transport and user-interface component**, not an accounting decision-maker. No QBO network requests are necessary for fixture mode.

## Deliverables to implement

### A. Chrome Manifest V3 extension

- Minimal permission set. Limit host access to the explicitly configured local application; any future QBO host permission requires separate review and must not activate capture.
- Popup with: backend URL (validated allowlist), connection check, signed-in application user, company/realm selector from authorized backend mappings, bank-account selector, JSON fixture picker, **Sync Pending Transactions** button, result summary and errors.
- An explicit label: **Fixture/import mode — live QBO capture disabled**.
- Import a user-selected response JSON file matching the supplied `getTransactions` response shape; allow optional separate account metadata JSON matching `getInitialData` shape. Never treat selecting a JSON fixture as live QBO sync.
- Send only normalized banking data plus provenance to the backend; do not send browser cookies or authentication headers from QBO.
- Validate user-entered endpoint; prefer localhost, with HTTPS and explicit hostname allowlisting for LAN. Use a secure application-issued login/session or short-lived pairing mechanism, not hardcoded tokens.
- Include Windows Chrome “Load unpacked” instructions and extension screenshots or concise manual verification guidance.

### B. Backend ingestion endpoint

Add an endpoint following existing API conventions, conceptually `POST /api/qbo/pending-observations/import`, and a read-only status endpoint. Do not overwrite an existing route of the same name.

The import endpoint must:

- Authenticate the application user and authorize access to the specified realm and bank.
- Reject missing/mismatched realm mappings, unknown bank accounts unless explicitly mapped by an authorized manager, malformed data and oversized requests.
- Accept a batch ID, capture time, capture method (`USER_SUPPLIED_QBO_JSON`), company realm, account ID, declared total, observed item count, and rows.
- Preserve original identifiers and raw fields needed for audit, but never include secrets; do not store unrelated browser metadata.
- Be idempotent for repeat imports of the same source observation and safe under concurrent imports.
- Return counts for inserted, unchanged, updated, rejected and ambiguous records, plus `complete=false/true` with reason.
- Fail closed on incomplete data: `totalTransactionsCount=559` with only 300 supplied items must **not** be called a complete snapshot. Never mark unseen rows as posted, deleted or excluded.

### C. Normalized pending observation model

Preserve a strong boundary between:

1. **Pending bank-feed observations** (external/user-supplied UI information), and
2. **QBO accounting-book transactions** (official Accounting API entities).

Candidate fields:

| Field | Notes |
|---|---|
| `realm_id`, `qbo_bank_account_id` | Composite company/bank ownership; never use bank ID alone |
| `source_pending_id`, `olb_txn_id`, `olb_account_id` | Internal observed identifiers; uniqueness and stability unverified |
| `txn_date`, `amount`, `currency`, `orig_description`, `display_description` | Retain precise date/time provenance and signed amount |
| `accept_type`, `transfer_flag`, `credit_card_payment` | Observations, not posting instructions |
| `category_id`, `rule_id`, `rule_name`, `category_source`, `suggestion_confidence` | Suggested classification only |
| `txn_post_status`, `assessment_status`, `linked_txns` | Preserve review rationale without assuming QBO book status |
| `capture_method`, `captured_at`, `batch_id`, `source_file_digest` | Audit and provenance |
| `observation_hash`, `first_seen_at`, `last_seen_at` | Idempotency and change history |

Prefer extension of existing schema rather than a parallel duplicate ledger. Store original fixture shape for troubleshooting only if safe, scoped and necessary.

### D. Matching-engine adapter

- Use the existing matcher unchanged when possible. Convert normalized pending rows to its current raw-transaction input contract.
- Preserve transaction signs, currency, dates, descriptions, company and account ownership.
- Only compare matching candidates where sufficient data exists; no false high-confidence matches across missing banks/realms.
- Never treat `acceptType=ADD`, `categorySource=Rule`, or `suggestionConfidence=ReadyToGo` as confirmation of posting.
- If the user reimports the same fixture, do not create new economic events or duplicate review candidates.
- Never auto-delete exact duplicate amounts/descriptions: two same-day, same-amount transfers can be real distinct movements.
- Expose match results through existing review controls. Keep **QBO write-back disabled**.

### E. Minimal UI updates

- Add or extend an existing Import/Sync panel. Clearly label **Captured pending observations** versus **Recorded QBO book entries**.
- Show company, bank, source, as-of timestamp, observed/declared rows, capture coverage, import error count, and match-run link.
- Support filters for `ADD`, `MATCH`, `TRANSFER` only when actually observed; do not fabricate counts.
- Never show zero pending merely because the import is missing or incomplete: display **Unknown / Not synced**.

## Fixture data and validation

Use only anonymized/dummy transaction examples already supplied by the project owner or self-created synthetic fixtures. Illustrative examples:

- Pending `9448:ofx`, bank account `567`, +0.96 USD, `ADD`, rule recommendation, `NEEDS_REVIEW`.
- Pending `9449:ofx`, same bank/date/description, +44.33 USD. It must remain distinct from `9448:ofx`.
- Pending `9450:ofx`, bank `567`, -320.69 USD, `Purchase`, vendor/rule suggestion, `NEEDS_REVIEW`.
- Another account `564` reports `numTxnToReview=434`; never mix it with bank `567`.
- A declared `559` total but three supplied items is **partial**.
- Two synthetic bank rows in different realms with opposite $15,000 should produce a proposed intercompany candidate, **not** a posted ledger entry.

Tests must cover:

1. Malformed JSON, missing/incorrect realm, forbidden bank account, oversized payload.
2. Duplicate batch retry and same observation ID with changed category/status.
3. Same-day same-description different IDs; different realms sharing the same account ID.
4. Partial capture, pagination gaps, absent capture, stale capture, and `totalTransactionsCount=0` only when a complete valid source reports zero.
5. `ADD` with rule suggestion + `NEEDS_REVIEW` remains pending.
6. Distinct book-entry and pending-feed identities; no posting or QBO API mutation.
7. Matcher input interoperability, cross-company example, and ambiguous matches.
8. Authenticated-only import; role and company isolation; no leakage of QBO/browser secrets.
9. Legacy CSV and existing QBO bookkeeping functions remain operational.

## Acceptance criteria

- On Windows Chrome, a user loads the extension and connects it to the existing locally hosted application.
- The user selects a saved dummy QBO response JSON and a company/bank; one click imports the observations.
- The backend reports accurate inserted/unchanged/updated counts; repeated clicks do not duplicate staged economic rows.
- The existing application can launch its current matching flow on imported observations.
- Incomplete snapshots are visibly marked incomplete.
- No live QBO browser requests are made, no hidden requests to `/ats/v1/`, and no QBO accounting changes occur.
- Tests pass; documentation includes exact Windows CMD startup and installation instructions, plus known limitations.

## Future live collector (design only, disabled)

Define a small `PendingObservationProvider` interface with `get_company_accounts()` and `collect_pending(account, user_context)` or equivalent appropriate to the existing codebase. Implement only `FixtureProvider` now. Document the authorization and technical review required before any QBO UI/response collector is created. Do not implement network interception, cookies, undocumented API replay, or browser automation in this iteration.

## Execution instructions for Codex

1. Inspect the existing repo and user modifications; do not start a new application.
2. State a short file-by-file plan, then implement the approved fixture-to-matcher MVP.
3. Add schema changes only if safe and necessary; if migration safety is uncertain, stop and explain.
4. Run relevant unit/integration/frontend checks in a test database; do not contact production QBO.
5. Provide installation instructions for Windows CMD, including the Chrome unpacked-extension folder.
6. Deliver concise changelog, test results, known limitations and next steps. Explicitly state that **live QBO capture is not enabled** and **QBO write-back is not implemented**.

## Stop conditions

If the repository is unavailable, request it. If the existing ingestion/matcher contract is unclear, inspect and ask rather than inventing replacements. If requested live capture would require use of undocumented QBO endpoints or interception of authenticated QBO network data, pause that portion for explicit authorization and continue only with the offline fixture bridge.
