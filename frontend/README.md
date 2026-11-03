# React frontend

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
npm run dev -- --port 5173 --strictPort
```

Open **http://127.0.0.1:5173/**. Keep the terminal open. Press **Ctrl+C** to stop Vite. `--strictPort` reports a busy port instead of silently changing it.

The API defaults to `http://127.0.0.1:8000`. To change it, copy `.env.example` to `.env.local`, set `VITE_API_BASE_URL`, and restart Vite. If changing the frontend origin, update backend `QBO_FRONTEND_ORIGINS` too. Do not open `index.html` directly.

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
