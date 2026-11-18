# Application audit and remaining work

Audit date: **18 November 2026**. Product: **AccuVelocity Bank Reconciliation**.

## Readiness decision

The file-import, matching and accountant-review workflow is suitable for a controlled Windows pilot after the updated backend is restarted and customer assignments are reviewed. This audit does **not** certify the application as bug-free or ready for an unrestricted public production launch.

If deployment requires automatic QBO pending-feed capture or posting entries to QBO, those features remain unavailable. Do not describe them as working integrations.

## Repairs and access changes in this audit

1. Added enforced customer access. Previously, company responsibilities were metadata, not application-wide customer authorization. Viewer and Reviewer accounts now default to no customer access until an administrator assigns it. Manager and Developer accounts have all-customer access.
2. Added server checks for direct IDs, runs, imports, exports, raw entries, QBO company access, notes and histories. Scoped registry/settings/log views no longer include other customers. Notification and mention visibility follows customer access.
3. Assignment changes revoke affected sessions. Queued work re-checks the requester's current customer access before processing. Existing pending-company and extension-token limits remain in force.
4. Restricted workspace-wide database figures to administrators; limited users retain the assumption-based planning estimate.
5. Removed a needless missing-logo PNG request: the build now detects the supplied logo and selects the existing fallback directly.
6. Improved server error diagnostics with error type and stack frame locations, without exception messages or local-variable contents. API responses are marked non-cacheable and include content-type protection.

See [Customer access](CUSTOMER_ACCESS.md) for administration steps.

## Verification performed

| Check | Result and limit |
|---|---|
| Backend regression suite | 134 passed, 1 opt-in MySQL test skipped at the full-suite checkpoint. Includes customer isolation, session revocation, queued-work revocation, imports, engine constraints, reviews, exports, notifications and pending bridge boundaries. |
| Frontend unit suite | 55 passed. |
| Production frontend build | Passed. Vite reports a bundle-size advisory; this is not a runtime failure. |
| Browser role/page audit | 60 page/role combinations checked: Manager 16, Viewer 15, Reviewer 12, Developer 17. No JavaScript exceptions or visible page API errors. Manager/Developer customer-assignment dialogs opened correctly. An unassigned account showed no customer data. |
| Actual malware scanner | A harmless generated CSV passed Microsoft Defender. API tests use an explicit isolated scanner double; production scanning was not disabled. |
| Python dependencies | `pip check` passed. This checks compatibility, not vulnerability advisories. |
| Frontend dependency audit | Offline npm audit reported zero findings in available advisory/cache data. A fresh online advisory scan remains a release task. |
| Existing workspace | Read-only check: 1 Developer user, 1 customer, 4 companies, 46 bank accounts, 0 matching runs following the requested reset. No operational data was cleared by this audit. |
| QBO configuration | Production environment selected; Client ID and Client Secret are missing. Live account fetching could not be verified. No live QBO requests or ledger writes were made. |
| Email | Configuration is present. No email was sent during this audit; production delivery still needs a controlled end-to-end check. |

Browser and regression data were isolated from the application database. Temporary audit services and browser data are removed after verification.

## Requested changes: status and remaining limits

| Area | Current status | Remaining work or limitation |
|---|---|---|
| React/QBO-style pages | Implemented: dashboard, import, QBO connection page, transfers, read-only register, transaction log, settings, notifications, guide and changelog | Accountant acceptance review on the final deployment screen sizes |
| Company/bank administration | Customer/company/bank CRUD and status controls, short names, company handlers, metadata, connections, numbered/collapsible cards | External bank/QBO connection metadata does not itself establish a connection |
| Users and roles | Viewer, Reviewer, Manager, Developer; password lifecycle, pause/archive/restore, role changes and customer assignments | Review actual user assignments before rollout; unassigned limited users intentionally have no customer data |
| Imports | Raw CSV/XLSX/XLS, selected bank, one file per bank per check, correct-bank warnings, limits, scan, row/size/date details, samples and saved-source reuse | The scanner adapter requires Windows Defender; another deployment platform needs a supported scanner adapter |
| Matching | Existing shared engine retained: amount/direction, date window, description bank references, ownership, ambiguity and reservation checks | Accounting accuracy still requires review; confidence scores are evidence, not a guarantee |
| Jupyter workflow | Existing `notebooks/Interbank_Intercompany_Workflow.ipynb` and notebook helpers remain available; application engine regressions pass | The notebook was not re-executed against a fresh real-data acceptance dataset during this audit |
| Suggestions | Eligible alternatives and comparison details available; no fabricated matches | Fewer alternatives appear when fewer pass the checks. Older runs must be rerun to obtain newly exposed alternatives |
| Transfers | Status tiles, 25-row pagination, unified filters, both dates, source/counterpart comparison, pinned/expanded panel, keyboard controls and notes | QBO posting buttons remain deliberately disabled |
| New / approval flags | Persistent first-open tracking and `AV_ done transfer` based on saved approval | Approval is internal to this tool; it is not a QBO posting confirmation |
| All transactions | Read-only, searchable/sortable/filterable register and details; uploaded and recorded-book sources identified | Different sources are not silently deduplicated as the same economic transaction |
| Transaction history | Upload/fetch, open-by-user, matching, review and notes, timestamps with seconds, separate bank-entry timelines | Events that were never recorded before these features cannot be reconstructed |
| Excel | Transaction workbook export remains supported, with source/counterpart evidence and review status | Log exports remain excluded as requested |
| Notes and mentions | Shared note control, keyboard mentions, persisted notes and private in-app notifications | New records must be saved before sending contextual mentions; mentions do not send email |
| Notifications | Bell, inbox, read/unread/archive, previous/next, HTML content and monthly visibility window | Verify real SMTP delivery and rendered HTML with the intended mail client; display retention is not a database-purge policy |
| Company periods/exceptions | Period permissions, 10-business-day override, reasons, bank-pair exceptions and approval gates | QBO closing dates are not synchronized. Posting-related preferences do not execute posting |
| Dashboard | Database-backed processing/approval metrics, static charts and hovers, bank/month views | Human-time figures are user benchmarks, not an employee stopwatch; storage per 1,000 is a planning model, not measured future growth |
| Branding/version | AccuVelocity name, logo paths, favicon, single version marker and user-facing changelog | Supply final logo and rebuild; do not rename a raster image to SVG |
| Reset/setup | Setup launcher and instructions; reset backs up operational data, clears transaction-related history and verifies empty tables | Backups and original source files are retained. Full production backup/restore needs its own tested procedure |
| Official QBO API | OAuth/read-only book-record implementation and setup guide exist | Supply the missing Intuit app credentials and validate with the actual account. Accounting API book entries are not pending bank-feed items; bank-rule provenance is not exposed |
| Chrome extension | Local JSON pending-import bridge exists and is tested | **No live QBO page capture**. No QBO host permission/content script/cookie access or private-endpoint interception is implemented |
| QBO posting/automation | Not implemented; disabled UI is explicit | Approve-and-post, automatic posting and execution of second-approval posting policies require a separate authorized implementation |
| Earlier DevTools eval/CSP warning | No app JavaScript exception reproduced in isolated role/page checks | If it remains on the user's browser, capture its exact source URL. Do not add `unsafe-eval` to hide an unidentified warning |

## Where the extension is

Folder: `C:\Customer\REAL\QBO\extensions\qbo-pending-sync`

In Chrome, open `chrome://extensions`, enable Developer mode, choose **Load unpacked**, and select that folder. It is named **AccuVelocity Pending Import**. Register its exact extension origin in `QBO_PENDING_EXTENSION_ORIGINS` and pair it from the application's pending-observation section. Full instructions: [QBO_PENDING_SYNC_SETUP.md](QBO_PENDING_SYNC_SETUP.md).

It currently transports a JSON file selected by the user to a paired local backend. It **does not bring pending transactions directly from an open QBO account**. Its host allowlist is local only (`127.0.0.1:8000` / `localhost:8000`); a remote-backend design would need a separate security review and implementation. Preserve these restrictions.

## Before broader deployment

1. Review accountant acceptance results using representative, newly imported statements and the intended customer assignments.
2. Deploy behind HTTPS with a trusted reverse proxy and correct forwarded-scheme handling, explicit frontend origins, protected secrets and least-privilege database access. The default launcher is local-only.
3. Confirm scanner health, service startup/restart, logs, backup restoration and operational retention on the target Windows host.
4. Run the opt-in integration suite against a **dedicated disposable MySQL database ending `_test`**, never the application database. The real database connection was checked, but destructive integration tests were not run against it.
5. Perform a fresh dependency advisory scan and a realistic multi-user/load test. Large statement/history queries have not been production-scale benchmarked.
6. Supply Intuit credentials and verify OAuth/fetching only if that feature is part of launch. Test SMTP delivery with an authorized recipient if notifications are part of launch.
7. Keep unsupported live pending capture and QBO posting clearly unavailable. Decide whether they are launch requirements before calling the full requested integration complete.
