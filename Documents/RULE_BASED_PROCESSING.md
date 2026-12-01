# Received transactions and rule-based processing

Captured pending transactions are partitioned into **Rules applied** and **Without rules**. Total received equals the sum of those two counts. A rule ID, rule name, or explicit rule category source identifies rule evidence; ADD/MATCH recommendations and categories alone do not. Rule evidence does not establish that accounting is posted.

On Fetch from QBO, **Process transactions** starts a manual run with the available recent observations. A Manager can enable or disable **Automatically process complete captures for this company**. The setting is versioned, audited and stored per company; it defaults to enabled to preserve automatic processing. Reload the Chrome extension after updating its code. Automatic requests honor the server setting and process complete captures only; manual processing can include partial captures.

Rule-applied rows remain stored and visible, but cannot be either leg of an interbank/intercompany candidate or balanced group. Their transfer reviews are blocked. All-rule captures still produce a completed result with honest source totals. Removing rule evidence in a newer capture makes that observation eligible for a new processing run, subject to existing posting reservations and other safeguards.

Dashboard replaces the former Already recorded in QuickBooks tile with Rules applied and adds Without rules. In the current view, the three received-count tiles use the latest capture per mapped bank and refresh every ten seconds, including before processing. Date filters use full-capture daily counts, rather than the first 100 preview rows. Historical matching-run selections use saved result counts. Other result tiles and charts use completed matching snapshots, as labelled. Existing recorded-book checks and posting safeguards remain separate.

Old completed results are not rewritten. Process the captured transactions again to produce a result using the rule-bypass policy. No database migration is required for this change.
