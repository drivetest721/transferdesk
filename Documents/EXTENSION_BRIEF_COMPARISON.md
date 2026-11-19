> Current passive-capture update: [Passive QBO response capture](PASSIVE_QBO_CAPTURE.md). User-armed DevTools response observation is now implemented behind a sandbox realm/bank configuration gate. It has not been tested against an actual sandbox session. Earlier mock-only scope below is historical.

> Updated browser milestone (19 November 2026): [Browser synchronization guide](EXTENSION_BROWSER_SYNC.md). Automatic local mock-page sync is now implemented; live QBO collection remains disabled. The fixture-only description below records the earlier milestone.

# Extension compared with the supplied brief

Reviewed against the complete `C:\Users\PLANET\Downloads\QBO_PENDING_SYNC_CODEX_BRIEF.md` on 18 November 2026, and against the actual extension, API and tests.

**The implemented extension follows the brief's immediate fixture/user-supplied JSON milestone. Live QBO capture was deliberately not implemented because that same brief explicitly prohibits it for this milestone.** The bridge is not a replacement for a future approved live collector.

| Brief requirement | Current implementation |
|---|---|
| Reuse the existing application and matcher | Pending staging adapts observations into the existing matching input/run/review pipeline. It does not run a second matching engine. |
| Manifest V3, minimal permissions | `extensions/qbo-pending-sync/manifest.json`: storage plus explicitly allowed local backend hosts; no QBO host permission or content script. |
| Popup, company/bank mapping, pairing, JSON picker and Sync button | Implemented in `popup.html`, `popup.mjs`, `config.mjs` and the application's Captured pending observations panel. |
| User-supplied transaction JSON and optional account metadata | `FixtureProvider` in `provider.mjs`; input size, shape, source ownership and secret-field validation. |
| Authenticated ingestion and status | `backend/app/pending_sync.py`; application/session-bound pairing, customer/company/bank authorization, bounded batches and status reporting. |
| Idempotency and accurate coverage | Observation identity/hashes, retry handling, changed observations and partial/unknown coverage. Same amounts with different identities remain distinct. |
| Pending observations kept separate from book records | Separate staging/provenance; a rule suggestion does not become a posted transaction. Pending runs do not silently mix with saved statements or QBO books. |
| Existing review controls and no QBO writes | Existing matching/review results; QBO write-back remains disabled. |
| Future provider interface, disabled live collector | Provider interface exists; only the fixture provider is enabled. No private `/ats/v1/` requests, network interception, QBO cookies/tokens or browser automation. |
| Instructions and tests | [Setup and pairing guide](QBO_PENDING_SYNC_SETUP.md), extension/provider unit tests, backend ingestion/isolation/idempotency/coverage tests and existing matching regression tests. |

The current backend allowlist is **localhost/127.0.0.1 on port 8000 only**. The brief mentioned possible explicitly allowed HTTPS LAN deployment; that optional LAN extension configuration is not implemented. It must not be enabled merely by accepting arbitrary backend URLs.

The supplied acceptance examples are tested with synthetic data. They are not evidence that transactions have been captured from a live QBO Banking page. Official Accounting API reads are a separate integration for **recorded book entries**, not pending feed rows.

To use the current bridge, load `C:\Customer\REAL\QBO\extensions\qbo-pending-sync` through Chrome's **Load unpacked**, register its exact extension origin, pair it with the local application, then select an authorized JSON file. See the setup guide for the detailed steps.
