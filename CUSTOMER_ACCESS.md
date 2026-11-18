# Customer access

In **Settings → Team access**, a Manager or Developer can add a team member or choose **Edit details**. Under **Customer access**, select the customers available to a Viewer or Reviewer, then save.

| Role | Customer access | Can assign access? |
|---|---|---|
| Viewer | Assigned customers and their companies only; business data is read only | No |
| Reviewer | Assigned customers and their companies only; existing review/import permissions apply | No |
| Manager | All customers automatically | Yes |
| Developer | All customers automatically, plus technical request logs | Yes |

There is no separate Admin role. Manager and Developer are the administrative roles. Company responsibilities remain a separate setting; they do not grant access to an unassigned customer. The pending bridge can further restrict its company/token scope, but cannot expand customer access.

A Viewer or Reviewer with no selected customers may sign in to manage their permitted personal settings, but sees **No customers assigned** and no customer data. Existing limited-role users without explicit assignments default to no customer access. Managers and Developers retain access to all customers, including newly added ones.

Assignments are stored in the existing MySQL user record, in `team_details.customer_ids`. Only administrative user endpoints can change them. Changes are version checked and audited. Changing a limited user's assignments revokes their sessions; they must sign in again. A queued matching job re-checks its requesting user's current status and customer permissions before processing.

Checks apply on the server to registry lists, saved statements, imports, runs, matching results, Excel exports, raw transactions, QBO company routes, notes, notifications and history. Knowing another customer's URL or record ID does not grant access. Unassigned records are omitted from lists; direct access is rejected. Regular users receive no workspace-wide database usage totals. Notifications tied to a customer become inaccessible when that access is removed.

Customer access does not grant new role permissions: a Viewer still cannot upload or approve, and a Reviewer still cannot change roles or customer assignments. It does not enable QuickBooks posting or live pending-feed capture.

After updating application code, restart the backend and refresh the frontend. No new database column or migration is needed for these assignments.
