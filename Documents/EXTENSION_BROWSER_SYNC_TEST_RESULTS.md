# Browser synchronization verification

Executed 19 November 2026 against the actual unpacked extension in the installed test Chromium, an isolated SQLite application and fictional observations. A temporary extension copy changed localhost port 8000 to 8003 for QA; the shipped allowlist remains port 8000. No accountant QBO session or production database was used.

## Executed browser checks

1. Banking-page load automatically imported two rows and queued matching.
2. Refresh coalesced duplicate capture with zero inserts.
3. Changed suggestion updated one observation.
4. Pagination remained PARTIAL, not SYNCED.
5. Company switch kept the same bank ID isolated by realm.
6. Bank switch selected the exact mapped bank.
7. Popup Sync Now retried the failed batch successfully.
8. Existing backend worker produced intercompany matching results.

The test retained exactly **6** distinct pending observations and processed **6** queued matching runs. The worker produced intercompany matching results; no QBO book records were created.

## Coverage and limits

- Provider/controller tests also cover duplicate IDs, equal amounts with distinct IDs, missing rows, worker-recreation retries, arbitrary-host rejection and the disabled future live provider.
- Backend tests cover mock-mode opt-in, safe structured metadata, unchanged/updated rows, cross-company isolation and excluding partial snapshots from automatic matching.
- Standard Chrome manual installation follows Developer mode / Load unpacked. The automated browser run used test Chromium because standard Chrome does not support the same command-line extension-loading path.
- Real QBO capture, real source identifier stability, real QBO company/bank DOM detection and an actual HTTPS LAN deployment are **not verified** by these tests. Live collection remains disabled.

See [setup and architecture](EXTENSION_BROWSER_SYNC.md) and the executable suites `frontend/src/browserSync.test.js`, `frontend/src/pendingProvider.test.js`, and `backend/tests/test_pending_sync.py`.

Final verification: the full backend suite passed 173 tests with one optional skip. The updated focused pending-sync suite passed 13 tests; the frontend/extension suite passed 70 tests and the React production build passed. Later focused checks include separation of mock captures from user-supplied JSON and metadata-only retry reconstruction.
