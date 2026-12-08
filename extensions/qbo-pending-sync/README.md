# AccuVelocity Pending Sync

Manifest V3 extension: user-armed capture of QBO pending (For review) rows for the companies and banks configured in `backend/customers.json`, plus the local mock-page sync used in tests. **DevTools is not needed.**

`qbo-hook.js` runs in the QBO page and copies the allowlisted For review responses the page itself fetches; `qbo-capture.js` forwards them to the background worker only after **Start capture**. It never issues/replays QBO requests, collects credentials, clicks QBO controls or writes accounting records. Sandbox collection is off by default until exact realm/bank routing is configured; actual sandbox response compatibility is not yet verified.

- [Passive capture setup, limits and tests](../../Documents/PASSIVE_QBO_CAPTURE.md)
- [Mock browser setup and architecture](../../Documents/EXTENSION_BROWSER_SYNC.md)

Reload this folder through Chrome Developer mode / Load unpacked, then refresh (F5) any QBO tab that was already open. No new Node deployment service or matching engine is required.


Complete, user-armed captures automatically request matching when the company's
Automatic transaction processing setting is enabled (the default). Partial captures
wait for completeness. Already queued/running/completed captures are reused.
Server resets invalidate the extension's recent-capture cache. Matching does not
approve transfers, post accounting entries, or perform Add/Match actions in QBO.
Reload the extension after updating these scripts.
