## Compact layout and popup actions (November 3, 2026)

Reduced workspace, card and table padding while keeping readable text sizes. Team create/edit/role/status, notification create/edit, audit change details, activity details and transfer review open in centered cards. Company/bank editing already uses popup cards; their requested collapsible information sections remain collapsible. Dropdowns retain custom floating menus and no page scrolling.

Managers can now assign all four roles, including Developer. This intentionally supersedes the older Developer-only assignment policy below. Role changes remain versioned and audited, revoke affected sessions, and cannot remove the final active Manager/Developer. Technical request logs still require the Developer role.

# Reference HTML information added

See [REFERENCE_UI_COMPARISON.md](REFERENCE_UI_COMPARISON.md) for the screen-by-screen comparison. Team now includes contact email, initials/name, job title, company responsibility assignments, future posting limits/currency, last sign-in and editable saved details. Personal email-alert preferences are available to every role in Notifications; Manager event rules remain in that same section. Company cards show an honest QBO connection summary. Migration 0005 backfills profile emails into the shared user email field and adds team metadata. Company assignments do not impose per-company access restrictions; posting/scheduled-alert preferences do not activate absent integrations.

# Current Settings layout

Settings and Administration have been merged into **Settings**. There is one navigation and one implementation for each section: My profile, Companies & banks, Intercompany accounts, Matching preferences, Team access, Notifications, Audit history and Developer-only Request logs. The matching/API permissions and stored records are unchanged. Older Administration links redirect to their Settings section. Verification passed 11 frontend tests, the production build, the full browser workflow with Manager/Viewer permissions, mobile layouts for all seven Manager sections, and 80 desktop/mobile scroll checks.

The QBO-inspired UI now uses consistent green-underlined tabs, SVG navigation icons, a dark navigation rail and white workspace, simpler headings, tighter spacing, and collapsed secondary column filters. Numbered company/bank cards and custom dropdown/calendar behaviour are retained. The notes below describe earlier implementation steps; this layout supersedes earlier references to a separate Administration page.

# Company administration and notifications

Start the backend and React frontend using [ADMIN_AND_DATABASE.md](ADMIN_AND_DATABASE.md). Apply the latest database migrations with `.venv/Scripts/python.exe -m backend.manage migrate` before starting the backend after an update.

## Customer and company context

The header always shows the selected customer and company. Selection is remembered in the browser. Customer changes scope the available companies, bank accounts and import choices. Switching companies loads its latest completed matching run, or clears the previous results if none exists. Administrators still share workspace-wide access; these selectors are not per-customer access permissions.

Open **Administration → Companies & accounts** to maintain customers, companies and bank accounts. Existing companies from an earlier database migration are placed under **Existing customer**; edit that customer to supply the real name. All major administration sections and individual bank cards can be collapsed.

## Company and bank details

Company records include name, legal name, short name/pseudoname, transaction aliases, company type, one-line description, manager, responsible accountant, contact email, country, reporting currency, QBO realm ID, and tools with recorded connection status. The permanent company code remains the matching identity; a short name only changes display labels.

Bank records include account name, short name, bank name, last four digits, optional full account number, currency, bank/card type, ownership verification, account holder, manager, purpose, branch, SWIFT/BIC, QBO account ID, opening/closing dates and notes. Fetching method can be manual import, bank feed or API. Connection status is recorded separately. These fields prepare the registry for integration; selecting a feed or recording a QBO ID does not establish an API connection.

Banks can be active, inactive or closed. Customers and companies can be active or inactive. Reasons and versions are recorded for status changes. Inactive parent records prevent use in new matching/imports while preserving historical results.

Full account numbers are encrypted using `QBO_BANK_DATA_KEY`, masked in ordinary API responses, and only revealed by an administrator using **Show**. Reveals are audited. Full numbers and encryption keys are excluded from audit payloads. Keep this key with protected backups: changing or losing it prevents decryption of previously saved numbers.

## Activity history

**Activity log** includes sign-ins, failed sign-ins, customer/company/bank changes, settings, matching operations, Excel downloads and individual transaction review decisions. Expand an entry to see recorded before/after details; transaction reviews show the selected counterpart and decision history. **Administration → Audit history** also exposes request references and audit details. Request logs separately record route, status and elapsed time. Passwords, session tokens and full bank numbers are deliberately excluded.

Application screens cannot edit or delete audit history. Database administrators can still modify the database: this is not an external tamper-proof archive. QBO transaction editing/posting is not implemented; those external actions cannot be audited until the integration exists.

## Notification rules and HTML email

Open **Administration → Notifications** or **Settings → Email alerts**. Create a rule with an event, optional customer/company scope, recipients, subject and condition. Supported conditions include an event occurring, missing counterpart count, suggestion row count, largest source transaction amount, or the absolute amount of a reviewed transaction. Numeric conditions support meeting/exceeding, exceeding, below, at/below, equals and differs. Amount thresholds use source units and do not convert currencies.

Sign-in events are workspace-wide: use all customers/all companies for those rules. The form clears the scope when choosing a sign-in event. Rules apply to new events after creation, not historical records. Preview renders sample HTML without sending an email.

Configure the SMTP fields in ignored `backend/.env`, then restart the backend. For STARTTLS use port 587, `SMTP_STARTTLS=true`, `SMTP_SSL=false`; use the settings supplied by your mail provider. No real email was sent during verification.

Events and queued emails are committed together in MySQL. Without SMTP host and sender, matching notifications wait in the queue. The backend worker sends one email per recipient, records sent/failed status, and retries failures up to five attempts with backoff. Pausing a rule holds its unsent emails. Resume allows delivery to continue; **Retry** resets a failed/waiting delivery. Sent emails cannot be manually retried. The delivery history includes HTML previews.

Delivery is at least once: if a process stops after the mail server accepted a message but before the database records success, recovery can resend it. A stable Message-ID helps mail systems identify duplicates. SMTP acceptance is not proof of inbox delivery. Personal scheduled digest preferences are stored but scheduled digest generation is not enabled; event-based notification rules are implemented.

## Verification

31 backend tests passed, including the dedicated MySQL integration test; four frontend tests and the production build passed. Browser checks on a separate MySQL test database verified customer/company/bank creation, pseudonames, visible selection, account-number reveal, collapsible sections, notification rule creation, HTML preview and expanded activity history. SMTP delivery was mocked; no external email was sent.

## Roles and navigation update

There are now four roles: Viewer, Reviewer, Manager and Developer. Existing Admin users become Managers and Accountants become Reviewers. See the permission matrix and initial Developer command in [backend/README.md](backend/README.md). Role changes are audited and revoke the affected user sessions. Team and Notifications now live only under Administration; Settings retains My profile, Intercompany accounts and Matching & posting. Legacy Settings links redirect to the canonical administration pages. Every data table now has search, sortable headings, relevant column filters and pagination. Verification: 37 backend tests including real MySQL, six frontend tests, production build and browser checks passed. Project-started services were stopped; start commands are in the frontend/backend READMEs.

## Custom controls and log exports

Native dropdowns were replaced with custom searchable menus throughout the app. Bank date fields use an in-app calendar; checkboxes are custom styled. Activity log Excel downloads and their API endpoint were removed. Financial transaction Excel exports remain available. Browser checks covered nested calendar dropdown search, keyboard selection, role/table filters, and the absence of native dropdown/date controls and log export buttons.

## UI consistency review

Bank cards are numbered 01, 02, etc. within the selected company and start collapsed; each card has its own expand control, with Expand all/Collapse all available for the list. The header retains the bank/account name, suffix and status. These numbers are display positions, not new account identifiers. Settings switches use a single accessible custom switch button. Tables show one contextual empty message and omit pagination when empty. Redundant outer scrolling wrappers were removed so table controls stay outside the horizontal viewport. Verified bank numbering and individual/bulk collapse, settings switches, empty transfers, the full admin workflow and 80 desktop/mobile scroll checks; 10 frontend tests and the production build passed.

## Company card layout

Companies are now full-width, numbered accordion cards rather than a side list beside a detail pane. Each company contains its information, tools and its bank-account cards. Opening a different company updates the selected-company header and bank scope; the previous company closes. The duplicate Related companies navigation list was removed. The currently selected customer/company remain visible in the header. Browser checks verified creating another company, switching cards, matching bank ownership/counts, collapsing/reopening cards and mobile layout.
