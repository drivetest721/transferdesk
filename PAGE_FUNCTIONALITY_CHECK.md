# Page functionality check — 18 November 2026

The reported NGASW Activity request failed because the company filter called `.get()` on a list-valued audit record. Intercompany account settings legitimately save arrays. That record remains unchanged; the reader now handles object, list, scalar and nested records.

## Repairs

- Resolve company references from nested/list settings, source bank ownership, import manifests and matching runs instead of assuming every audit record is a company object.
- Respect the `before` timestamp sent by the frontend so paginated history uses a stable upper bound. Legacy ISO timestamps without an explicit timezone are interpreted as UTC.
- Ignore superseded Activity requests after quick company/filter changes and prevent old transfer-history requests from replacing a newly opened detail view.
- Preserve existing accounting records, source files, matching algorithms and review decisions. No schema migration was needed.

## Checks performed

| Area | Verification |
| --- | --- |
| Reported Activity failure | Reproduced the original exception against the existing MySQL data; the corrected NGASW endpoint returns 200. |
| Real-data page APIs | Preferences, policy, intercompany accounts, company periods, bank exceptions, bank activity, saved statements, runs, Activity, team, audit, notification rules/deliveries/inbox, QBO setup and pending status returned 200. Saved run details, transactions, reviews, unclassified entries and Excel also returned 200. |
| Manager pages | Dashboard, Import, Fetch from QBO, Transfers, Activity, all available Settings sections, Notifications and How this works rendered without browser exceptions or failed API requests. |
| Viewer pages | All accessible pages and read-only Settings loaded; source Import is excluded by role. |
| Reviewer pages | Import/review workflow and the Reviewer-visible profile, intercompany, matching and personal-notification settings loaded. |
| Developer pages | All accessible pages, including Developer request logs, loaded. |
| Controls | Available table selectors opened/closed; Activity details and refresh worked; permitted team/notification creation dialogs opened and cancelled; guide expand/collapse worked. |
| Import-to-review cycle | Actual scanner and worker in a disposable database: six bank files, matching, suggestions/ambiguity/missing cases, saved review, Excel, reload persistence and two replacements reusing four stored sources. Wrong-bank data stayed on Import with validation errors. |
| Regression suite | 104 backend tests passed with one opt-in MySQL test skipped at the full-suite checkpoint; three targeted Activity regressions passed after the legacy timestamp case was added. All 43 frontend tests and the production build passed. |

Browser role fixtures and mutation tests used a separate disposable SQLite database, not the customer database. No real QBO authorization, fetching, ledger changes or SMTP delivery was exercised. QBO live operations still require the existing authorized setup; the pending bridge remains fixture/import-only.

## Repeating browser checks

Use a fresh disposable API on 8001, frontend on 5174 and isolated Chrome debugging profile on 9223, following the repository's QA conventions. Never point these fixture scripts at the real application database.

```cmd
node frontend\matching-cycle-browser-check.cjs
node frontend\all-pages-browser-check.cjs
```

Optional role checks require separately seeded `pages-viewer`, `pages-reviewer` and `pages-developer` accounts in that same disposable database. The scripts contain a clearly synthetic QA-only password and fixed QA API port; they must not be used with production accounts.

```cmd
node frontend\all-pages-browser-check.cjs viewer
node frontend\all-pages-browser-check.cjs reviewer
node frontend\all-pages-browser-check.cjs developer
```

The application service already running on port 8000 was left running. Temporary QA services and the isolated Chrome profile were stopped after verification. Refresh the app after the fix; restart the backend if it is running without automatic reload.
