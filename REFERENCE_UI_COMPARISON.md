# Reference HTML compared with the application

Reference: `Bank Transfer Desk QBO version.html`, Settings sections at lines 429–505 and sample Team/Company rendering at lines 935–941.

| Reference information | Current application |
| --- | --- |
| Person initials, name and email | Team table now shows initials, name, email, username and optional job title. Email is shared with My profile rather than stored as a conflicting second address. |
| Viewer, Reviewer and Manager roles | Available with the additional Developer role. Managers edit team roles; self-demotion, Developer management and stale changes retain their existing protections. |
| Companies for each person | Saved all-company or selected-company responsibility assignments, with searchable company selection across customers. These describe responsibilities; access remains workspace-wide according to role. |
| Can post up to / No limit / Cannot post | Saved future posting preference: none, unlimited, or a positive amount with explicit currency. Viewers cannot receive a posting allowance. QBO posting is not connected, so these preferences do not authorize or perform a live posting. |
| Team maintenance | Add local sign-ins, edit contact/responsibility/posting details, change roles and pause/resume. Actual last sign-in and status are displayed. Changes persist in MySQL with version checks and audits. |
| Invite someone | The reference only displayed a toast. The app creates real local accounts with initial passwords; emailed invitation/activation links are not implemented or falsely shown as delivered. |
| Company QBO connection, bank count and last sync | Each company card includes a connection summary, registered-bank count, recorded realm ID and data source. It accurately shows Not connected / Not synced while live QBO integration is absent. |
| Sync now / Sign in again / Connect another company | Live QBO OAuth/sync remains future work. The existing Add company / Add bank controls are functional registry operations. No fake sync success or sample timestamps are presented. |
| Xero and NetSuite placeholders | No live integrations are claimed. Additional tools can be recorded in each company's tools list. |
| Personal email alerts | Restored Morning summary, summary time/timezone, unresolved-transfer days, posting failures and approval preferences in the single Notifications section. Available to all roles for their own profile. These preferences save; scheduled/pending-posting alert generation is not active. |
| Actual event emails | Managers also have the implemented notification-rule editor and delivery queue in that same section. SMTP configuration governs delivery. |
| Profile fields | Name, canonical email, timezone, date format, role display and transfer landing filter. Role changes remain a manager action rather than allowing a person to promote themselves. |
| Intercompany account labels | Saved company-pair account labels remain under Intercompany accounts. |
| Matching/posting controls | Retained, including saved preferences and unavailable live-posting controls. The accepted real-data algorithm keeps opposite amounts, bank references and a two-day date window; the reference's same-day-only sample rule does not replace it. |

Migration `0005_team_details` adds contact/team metadata and backfills existing profile emails. It does not rewrite matching results or reviews. A team member's name/email can be edited without duplicating their identity or login. Old users default to all-company responsibility and no future posting allowance until edited.

Verification: 41 backend tests including the dedicated MySQL integration test, 11 frontend tests, production build, full browser workflow and mobile page checks passed. Browser checks created and edited a team member with contact email, selected company responsibilities and a USD 50,000 future posting limit, and saved personal alert preferences. No external invitations or live QBO postings were sent.
