# React frontend

The guarded QBO accounting workflow is implemented through migration `0015_qbo_execution`: approved source entries, live ledger checks, explicit accounting previews, create/link/correct actions, durable request IDs, verified receipts, and partial-operation recovery. Writes default off; sandbox requires `QBO_WRITE_ENABLED=true`, and production additionally requires `QBO_PRODUCTION_WRITE_ENABLED=true`. Apply migrations and restart the backend before use. See [posting cycle readiness and deployment checks](../Documents/QBO_POSTING_CYCLE_AUDIT.md).

React 19 + Vite. Requires Node 22.12+; this machine uses Node 24. Start the backend using [backend/README.md](../backend/README.md), then open a second PowerShell terminal.

## First setup

```powershell
cd C:\Customer\REAL\QBO\frontend
npm install
```

## Run the frontend

Use terminal 2:

```powershell
cd C:\Customer\REAL\QBO\frontend
npm run dev -- --port 5185 --strictPort
```

Open **http://127.0.0.1:5185/**. Keep the terminal open. Press **Ctrl+C** to stop Vite. `--strictPort` reports a busy port instead of silently changing it.

The frontend sends API requests to its own origin; Vite proxies `/api` to `http://127.0.0.1:8012` on the server. To change it, copy `.env.example` to `.env.local`, set `VITE_API_BASE_URL`, and restart Vite. If changing the frontend origin, update backend `QBO_FRONTEND_ORIGINS` too. Do not open `index.html` directly.

## Pages and one Settings area

- **Transfers:** interbank/intercompany results, counterpart inspection and transaction Excel downloads.
- **Activity log:** operational history and per-transfer changes; no log exports.
- **Settings:** one workspace with My profile, Companies & banks, Intercompany accounts, Matching preferences, Team access, Notifications, Audit history and Developer-only Request logs. Role permissions determine which sections appear. There is no separate Administration page or second settings navigation.
- **Import bank files:** file selection and validation for Reviewer, Manager and Developer.

Canonical settings URLs use `#settings/SECTION`. Old `#admin/*` links redirect into Settings. The old `#setup/companies` link still opens intercompany account labels, while `#settings/companies` opens company/bank management. These destinations remain distinct configurations within one Settings area.

The UI keeps a QBO-inspired dark sidebar, white workspace, green primary actions, underlined section tabs, readable tables and custom controls. Extra column filters on Transfers/Activity are collapsed by default. Companies and banks remain numbered collapsible cards. Customer/company selection stays visible in the header.

Viewer is read only for financial data. Reviewer can import/run/review. Manager manages the workspace. Developer also has technical diagnostics. Backend permission checks remain enforced independently of visible navigation. See the backend README for the role matrix and Developer setup command.

Tables provide search, sortable headings, relevant column filters and pagination. Audit, request, activity and delivery lists load all API pages before local filtering; large deployments should move these controls to server-side queries. Empty tables show a single contextual message and no pager.

## Check or build

```powershell
cd C:\Customer\REAL\QBO\frontend
npm test
npm run build
```

The production bundle is written to `dist`. `npm run preview -- --port 4173 --strictPort` previews it; keep the backend running and allow that origin in backend configuration first.

`admin-details-browser-check.cjs` is opt-in browser QA against a disposable MySQL test API on 8001, Vite on 5174 and an isolated Chrome debugging session on 9223. It creates test records; never point its companion test server at the application database.

## Custom controls and exports

Dropdowns use the shared custom combobox (search for longer lists, keyboard selection, outside-click/Escape dismissal). Bank dates use an in-app calendar; checkboxes and number fields follow app styling. Menus work inside account dialogs without clipping. Activity/audit/request logs have no Excel export. Transaction review workbooks remain downloadable.

## Dropdown scroll regression checks

Dropdowns and calendars load their own styles. Option navigation changes only the menu viewport scroll position, and focus restoration uses `preventScroll`; opening or closing a control must not move the page or its enclosing table/dialog.

`npm test` includes the popup geometry and scroll-isolation regression tests. For browser checks, run Vite on port 5174 and an isolated Chrome debugging session on 9223, then run `node controls-browser-check.cjs` from `frontend`. It opens the development-only `qa/controls.html` fixture, without any backend or customer data, and checks desktop/mobile positioning, long option lists, nested scrolling, calendars/dialogs and accidental form submissions. Screenshots and results go to ignored `backend/data/control-regression/`.

## Reference HTML details

Team access now shows initials/name, email, username, job title, role, assigned company responsibilities, future posting limit/currency, status and last sign-in. Edit details saves to MySQL; local account creation is distinct from emailed invitations. Notifications includes saved personal email preferences for all roles plus Manager event rules. Company cards include recorded QBO ID, bank count and honest connection/sync status. See [REFERENCE_UI_COMPARISON.md](../REFERENCE_UI_COMPARISON.md) for implemented fields and integration limits.

Settings sections follow this order: My profile, Companies & banks, Team access, Intercompany accounts, Matching preferences, Notifications, Audit history, then Developer-only Request logs. Role-hidden sections are omitted without changing that order. Clicking Settings opens the first section available to the signed-in role.

Team creation, role/status changes, notification forms, audit changes and activity details open in centered popup cards. Managers can assign all four roles. Workspace padding is compact while preserving readable text.

Wide layouts use three columns for company/bank metadata and page settings, two on medium screens and one on small screens. Role guidance is visible above the team table in four labelled color-coded cards. Page guidance is placed before the relevant controls, including import requirements, matching/posting limits, alerts and history notes.

Customer details now share one compact summary row (identity, status, contact, email and actions). Team email/username and customer/company names are shown once when their values are identical. Matching and email-alert toggles use two columns on desktop and one on mobile; the approval amount stays with these settings.


Notification inbox: the header bell opens `#notifications`. Alerts whose recipient matches the signed-in user's email appear there even if SMTP delivery is pending or failed. Read receipts are persisted per user; the bell refreshes every 30 seconds and on window focus. A Manager can create event rules under Settings > Notifications. Rules addressed only to other email addresses do not appear in your inbox. MySQL migration `0006_notification_reads` adds read receipts.

Email configuration accepts either the `SMTP_HOST/SMTP_PORT/SMTP_USER/SMTP_PASSWORD/SMTP_FROM/SMTP_STARTTLS/SMTP_SSL` group or the `MAIL_SERVER/MAIL_PORT/MAIL_USERNAME/MAIL_PASSWORD/MAIL_FROM/MAIL_TLS/MAIL_SSL` group. A populated SMTP_HOST selects the SMTP group; otherwise MAIL_SERVER selects the MAIL group. Restart the backend after changing .env settings. Connection/authentication verification does not send mail. Times display in AM/PM, including the custom summary-time picker; internal schedule values remain HH:MM.


Context help uses custom tooltips (no native browser title popups). Every shared table header includes an independent ?i? control with a column-specific explanation; selecting it does not sort the table. Buttons, switches, inputs and dropdown triggers show purpose hints on hover or keyboard focus. Company/bank detail labels also include info controls. Tap/click an info control to keep help open; Escape, an outside tap or scrolling dismisses it. Tooltips remain within the viewport and render inside popup dialogs when needed.

Tooltips now prefer the space above controls. Dropdown triggers and tabs use separate circular info buttons instead of hover hints on the control itself. Tables with more than ten visible rows scroll internally with sticky headers; filtering and pagination remain outside the scrolling rows. Info buttons use a pointer cursor.

Browser tabs use the Transfer Desk icon from public/favicon.svg. Entry fields place info controls beside the field name, including company/bank forms and the customer/company header selectors. Header tooltips prefer below; other tooltips prefer above and flip to the available space. Table cells and collapsed section headings align text vertically.

The header is the single company selector for imports, transfer review and activity history. New uploads use the selected header company; queued files retain their original company when switching companies. Switch back to the company to review before selecting Find transfers. Changing the customer clears the pending import queue. Notification rule targets and team responsibility assignments are record fields rather than page filters.


Upload safety: Browse and drag/drop share checks for CSV/XLSX/XLS, nonempty files, 30 MB per file, 150 MB across the queued batch, and 200 files maximum. Rejected selections leave existing queued files intact and show a custom dismissible warning toast. The backend enforces file and batch limits independently, checks XLSX expanded size (200 MB), and requires a completed Microsoft Defender custom scan before parsing or storing file content. Missing/failed/timed-out scanners block the upload. No browser-side malware scan is claimed. Clean scan metadata is saved with each imported file and included in the audit event. Rejected temporary files are removed. The current scanner adapter requires Windows and access to MpCmdRun.exe; no disabled-scanning production option is provided. Unit tests inject a scanner double; a harmless CSV was also checked with the installed scanner.


Dashboard (`#dashboard`) opens with fictional demo data. Use real data loads a selected completed company snapshot, with one transaction-month filter. Totals count unique transfer-related source entries (classified plus unclassified), not all ordinary bank payments or unique economic transfer pairs. Both bank legs can count. Every count KPI shows its percentage of the selected total.

The dashboard reconciles Total = Already mapped + Processed by this tool. Already mapped requires an engine-corroborated existing QBO mapping and is excluded from new work and savings credits. Processed means examined for new matching, including manual cases; it does not mean successfully matched. New work splits into approved unchanged, approved with human input, engine matches awaiting checks, manual work required, and a separate legacy provenance bucket when needed. Approved historical mappings are not counted again as new approvals.

The full-width Monthly activity by bank chart uses stacked columns with status colours and hatching for existing/manual entries. It replaces the duplicated bank-by-month table. The Accountant verification donut has been removed. All charts are static with detailed pointer/keyboard hovers. Drill-down handlers and the previous modal are retained in comments, with no active chart navigation.

Time KPIs use an editable manual-matching benchmark and a review benchmark, stored in this browser. Demo defaults (120/20 seconds and an 8.4-second runtime) are fictional. New backend runs record loading/evidence/matching elapsed time; old runs without timing remain Not recorded. The conservative average divides the whole runtime by new-work entries, including shared checks. Savings = approved unchanged x (manual - review benchmark) minus tool time allocated to the selected new work. Existing mappings, changed approvals and unresolved work receive no savings credit. This is an estimate, not measured staff activity. Negative results show estimated extra time.

Keyboard access: Tab / Shift+Tab moves between controls; Enter / Space activates buttons and collapsible cards. Dropdowns support arrows, Home / End and Escape. Ctrl+Alt+1 through 6 opens Dashboard, Import, Transfers, Activity, Settings and Notifications. Ctrl+Alt+K opens the on-screen shortcut guide. Page-navigation shortcuts pause while a dialog is open. The skip link moves focus to page content.

Add/Edit customers, companies, banks, team members and notification rules support optional description notes (5,000 characters, enough for 50+ words). Notes are persisted and included in audit records. Company and bank cards have distinct generated accent colours; customer cards use a purple accent. Run the backend migration command after pulling these changes to add customer and notification note storage.

Company responsibilities now include In-house manager, Out-of-house manager and Customer-side handler. Existing Company manager values appear as In-house manager without losing the original stored value.

Bank monthly averages use raw observations from the latest completed snapshot containing that bank. The count is divided by the calendar months between the first and last observation (including intervening empty months and partial endpoint months). The bank card shows the count, month range and basis. Reruns are not added together; banks without imported raw data show Not available.

Viewers can inspect every Settings section except Developer request logs. All configuration writes, including their own profile and alert preferences, are blocked in both the UI and API. Bank-number reveal remains restricted to Managers.

Intercompany relationships are generated automatically for all distinct company pairs within a customer, retaining saved Due from/to labels when companies are added. Bank-pair exceptions sit below this card. Managers choose a sending bank and receiving bank, give the restriction a name and optional notes, and receive a permanent EXC code. The tree groups rules by sending company and bank, then receiving bank. Reverse transfers require a separate rule. Active exceptions are evaluated against current transaction views and Excel exports; matching candidates are flagged with their code and engine matches become suggestions. Approval requires a review note. Pausing an exception removes the current flag without changing stored engine snapshots or audit history.

Company periods: Edit company now accepts inclusive Start posting date and End posting date. Both dates are required together; both blank leaves matching unrestricted until configured. The current company date is evaluated in Asia/Kolkata. Matching is blocked before the period begins or after it ends, and transactions outside the date range are blocked before engine matching and on review approval. A Manager/Developer can grant, renew or revoke a permission with a reason. Permissions expire after 10 Monday-Friday business days at the grant time; holidays are not excluded. Dates, Manager identity, reason and expiry are audited. Changing the date window invalidates its existing permission. Reviewer instructions appear before importing and inside transaction review. These controls apply to matching and review now; QBO posting is still not connected.

Matching preferences include worked examples for the amount/date/account checks and every toggle. The below-score arrow explains manual checking without claiming that a highlight threshold approves or rejects engine matches.

The header bell opens a compact recent-notification panel, with View all notifications opening the inbox. Received notifications and delivery previews have previous/next arrows. The inbox supports read/unread, archive/restore and folder filters. Only the current and previous Asia/Kolkata calendar month appear in the portal; older records are preserved in storage. Read/archive state is per user. Run backend migrations to add notification archive storage.

Company and bank cards receive distinct generated accent colours. Action groups are right-aligned; header utilities and popup close controls retain their standard positions. Exception rules now support every-transfer, amount-above/below and description-text conditions, in one or both directions. Actions are warning only, require explanation, require Manager approval, or block approval. Multiple conditions can belong to one bank pair; triggered codes and actions appear in reviews.

Current action placement is right aligned. Explanatory Example sentences are rendered bold in guidance, toggles, tooltips and dashboard methodology; input placeholders remain plain text.

Import Bank Files accepts raw transactions only. Choose the source bank before browsing or dropping one CSV/XLSX/XLS file. One file per bank is allowed in each check; combine that bank's months into one file first. The header remains the company selector; changing it allows adding related-company files without changing the ownership of files already queued.

Upload & check files performs server-side virus and format validation and leaves the file list visible. Validated files show extension, MB/bytes, transaction-row count, date range and scan status. Find transfers uses that validated batch; adding/removing files or changing the focus company requires checking again. The Account column, when present, must match the selected source bank. Numbers inside descriptions may be counterpart accounts and are not used to identify file ownership.

Sample CSV and Excel template downloads use the selected bank's last four digits and recorded currency. The Excel template has one raw-data sheet, preserves leading zeroes and can be uploaded after replacing the example rows. Required columns are Date, Description and signed Amount; Account and Currency are recommended for verification.

All application SmartTable views now show Sr no. Numbers follow the current filtered/sorted order and continue across pages. Expandable detail rows span the additional column. This is a view position, not a transaction ID or an extra CSV input field.

## Fetch from QBO

The `#qbo` page uses live backend connection status. There is no demo authorization or fictional transaction generator. Follow [QBO_LIVE_CONNECTION_GUIDE.md](../QBO_LIVE_CONNECTION_GUIDE.md) to configure the Intuit app first. Keep frontend API and callback hostnames consistent, and sign in again after the OAuth session-cookie update.

### LAN launcher

From the repository root, run `py setup.py` for first-time preparation, or `py setup.py --start` after setup. The launcher starts the backend on port **8012** and Vite on port **5185**, listening on all interfaces by default. It prints the detected LAN frontend URLs. Open `http://<server-LAN-IP>:5185` from another computer on the same network. Allow inbound TCP ports 5185 and 8012 on the server?s Private firewall profile if needed. Use `--local` to restrict both services to this computer. Ctrl+C stops the services started by the launcher.

For separate terminals, run `uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8012` from the root, and `npm run dev -- --port 5185 --strictPort` from `frontend`. Leave `VITE_API_BASE_URL` unset to use the frontend?s API proxy; a localhost override will not work for remote browsers. Run setup again when the server LAN address changes to refresh allowed frontend origins.
