# AccuVelocity Pending Sync

Existing Manifest V3 extension: user-armed **passive DevTools response capture** for one configured sandbox bank, automatic local mock-page sync, and user-selected JSON import.

The passive observer reads responses QBO already received while Inspect is open. It never issues/replays QBO requests, collects credentials, clicks QBO controls or writes accounting records. Sandbox collection is off by default until exact realm/bank routing is configured; actual sandbox response compatibility is not yet verified.

- [Passive capture setup, limits and tests](../../Documents/PASSIVE_QBO_CAPTURE.md)
- [Mock browser setup and architecture](../../Documents/EXTENSION_BROWSER_SYNC.md)

Reload this folder through Chrome Developer mode / Load unpacked, then reopen Inspect. No new Node deployment service or matching engine is required.
