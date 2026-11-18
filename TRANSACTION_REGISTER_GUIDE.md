# Transaction register and activity

**All transactions** is a read-only register available from navigation or **Ctrl + Alt + 7**. It includes ordinary bank entries as well as transfers, before matching starts. Search, sort and filter the table. Open a row with a click or Enter to view its details; no amounts, accounts or descriptions can be edited there. Recorded QuickBooks book entries are identified separately from uploaded statements.

**New** means nobody has opened that source entry yet. Opening it clears the tag for the workspace and records who opened it and when. Viewing a transfer opens both displayed bank entries. Refreshes and matching reruns do not restore a cleared tag. A data reset removes the tracking along with the transactions.

**AV_ done transfer** means the transfer has been approved in this application. Both bank entries receive the flag. It does not mean the application posted anything to QuickBooks. Entries already recorded in QuickBooks are labelled separately. Returning an approval to review removes its approval flag after the saved state is refreshed.

**Transaction log** records uploaded entries, recorded-book fetches, opening by a user, matching outcomes, review decisions and transfer notes. Each bank entry has its own timeline. A paired review appears in both timelines; opening only one raw entry appears only in that entry's timeline. Times include seconds. Earlier history that predates these features cannot be reconstructed if it was never recorded.

At the bottom of **Dashboard**, **Workspace storage** shows allocated database storage across all customers and companies. Deletion may leave empty space available for reuse. Activity/history and request record counts are shown separately. The planning budget is **20.51 MB per 1,000 transfers**, even with no transactions: two bank entries, one match result, six activity records and one review/note per transfer, plus a 50% allowance for indexes and growth. This is an assumption-based estimate, not measured usage. Larger files, repeated runs and longer histories increase the requirement. Filesystem caches and backups are outside the database size and planning budget.

The AccuVelocity mark is shared by the sign-in screen, navigation and browser icon. Replace `frontend/public/favicon.svg` to use your final logo. The browser title is **AccuVelocity Bank Reconciliation**.
