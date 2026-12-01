# Full cycle: capture → matching → posting (setup and test runbook)

The cycle: the Chrome extension passively reads the QBO **For review** responses your browser already receives, per company and per bank → the backend stores them as pending observations → the matching engine finds transfers → an accountant reviews and approves → approved transfers are posted to QBO and verified.

Nothing in the code names a specific customer, company, realm or bank. Everything comes from **`backend/customers.json`** (private, git-ignored).

## 1. Customer configuration (`backend/customers.json`)

Copy `backend/customers.example.json` to `backend/customers.json` and fill in:

```json
{
  "customers": {
    "Test": {
      "pending_capture": true,
      "companies": {
        "REAL":  {"realm_id": "9341458737061221", "banks": [{"last_four": "4432", "qbo_account_id": "35"}]},
        "REAL2": {"realm_id": "9341458768594076", "banks": [{"last_four": "1111", "qbo_account_id": "99"}]}
      }
    }
  }
}
```

| Field | Meaning | Where to find it |
| --- | --- | --- |
| customer key | Customer name (or ID) from the Customers page | Settings → Customers |
| `pending_capture` | Allow passive capture for this customer's companies | Your choice |
| `intuit` (optional) | `client_id`, `client_secret`, `environment` of this customer's own Intuit app. Customer-specific credentials live in this private file. Omit to use the workspace app in `backend/.env` | developer.intuit.com |
| company key | Company **code** from the registry | Settings → Companies |
| `realm_id` | QBO Company ID | URL after switching company: `https://qbo.intuit.com/app/switchCompany?companyId=...` |
| `last_four` | 4-digit suffix of the local bank account | Settings → Bank accounts |
| `qbo_account_id` | QBO account Id of that bank | `qboAccountId` in For review rows, or the account in Chart of Accounts |

Customers, companies and banks must already exist in the app. Unlimited customers, companies per customer and banks per company are supported. The same QBO account ID in different companies is kept separate.

Apply it:

```cmd
cd /d C:\Customer\REAL\QBO
.venv\Scripts\python.exe -m backend.manage check-config    &:: report only, writes nothing
.venv\Scripts\python.exe -m backend.manage sync-config     &:: apply
```

Restarting the backend also applies the file. Sync writes the capture mapping and the posting bank link for every bank, audits each change, and never silently reassigns an existing mapping; conflicts are reported as `ISSUE` lines. **Each bank must also be marked ownership-verified** (Settings → Bank accounts); unverified banks are mapped but excluded from capture.

`.env` keeps only machine settings (database, encryption keys, Intuit workspace app, redirect URI, write guards).

## 2. Run on the LAN

```cmd
cd /d C:\Customer\REAL\QBO
py setup.py --start --lan
```

The launcher prints `http://<server-ip>:8000`. Other machines open that address. If they cannot connect, allow inbound TCP 8000 for Private networks in Windows Defender Firewall on the server.

- Plain HTTP: use only on a trusted private network; passwords and sessions are not encrypted in transit.
- The UI is the built frontend served by the backend (same origin), so no origin list needs editing per IP. Rebuild after frontend changes: `cd frontend && npm run build`.
- Intuit OAuth (Connect to QBO) must be done **on the server machine** at `http://localhost:8000`, because Intuit accepts plain-HTTP redirects only for localhost.

## 3. Install the extension (each machine)

1. `chrome://extensions` → Developer mode → **Load unpacked** → `extensions\qbo-pending-sync` (copy the folder to other machines).
2. Open the popup → Connection settings and copy the **Extension origin**. Put it once in the server's `backend/.env` as `QBO_PENDING_EXTENSION_ORIGINS=` and restart. The manifest keeps the ID the same on every machine, so one value covers all of them.
3. In the app (any machine): **Fetch from QBO → Pending transactions captured by the AV extension → Pair Chrome extension**.
4. In the extension: Connection settings → Backend address (`http://127.0.0.1:8000` on the server, `http://<server-ip>:8000` elsewhere) → paste the code → **Pair**. Chrome asks once to allow access to a LAN address.

## 4. Capture

1. In QBO, open the company through **Switch company** (the URL shows `companyId=...`). The extension remembers that company for the tab; capture refuses data whose company it cannot identify.
2. Open **Banking → For review** for a mapped bank and clear search/date filters. DevTools / Inspect is **not** needed.
3. In the extension tick the confirmation and **Start capture**. *Company / realm* must show the right company. The rows already on screen are saved at once.
4. Page through the list (›) and open the other banks. Each bank is captured in its own sweep; status ends **SYNCED** (complete) or **PARTIAL**. Repeat for every bank and every company.
5. All rows are stored, including rule-applied rows. `ruleId`, `ruleName` and explicit rule `categorySource` evidence identify rows that bypass interbank/intercompany matching. Total received = Rules applied + Without rules. See [Rule-based processing](RULE_BASED_PROCESSING.md).

If capture stops with an *Unsupported response / Top-level keys …* message, or **Unrecognized QBO banking responses** lists paths, the real QBO response shape differs from the supported one. Send those key names and paths (no values, cookies or headers) so an adapter can be added.

## 5. Match, review, post

1. Matching starts after complete captures when **Automatically process complete captures for this company** is enabled. Use **Process transactions** to start manually with available observations. Rule-applied rows remain counted but bypass matching. Check the company period allows the dates.
2. Transfers page: open each candidate, check both sides and the match checks, edit AV_ descriptions, approve.
3. Posting prerequisites: both banks have posting links (created by sync), Manager posting allowance in Team, open local period, QBO close date earlier than the transfer date.
4. Drawer → **Check QBO books** → choose create/link → prepare preview.
5. Set `QBO_WRITE_ENABLED=true` in `backend/.env`, restart, confirm execution. Sandbox only: never set `QBO_PRODUCTION_WRITE_ENABLED` for testing.
6. Verify the receipt in the drawer and the entry in QBO. Re-run matching and confirm the posted source is not proposed again. Set `QBO_WRITE_ENABLED=false` afterwards.

## 6. Checkpoints in the database

| Step | Table(s) with new rows |
| --- | --- |
| Config sync | `pending_bank_mappings`, `qbo_bank_links` |
| Capture | `pending_observation_batches`, `pending_observations` |
| Matching | `runs`, `match_candidates` |
| Review | `reviews`, `review_history` |
| Posting | `qbo_posting_intents`, `qbo_posting_operations`, `qbo_posting_attempts`, `qbo_posting_receipts` |

## Known limits

- The real QBO For review response envelope (total/offset fields) is still unverified; row fields match the observed sample.
- 2,000 rows per bank per capture; 4 MB per normalized upload.
- Captures older than 24 hours are excluded from new matching.
- Cross-currency transfers and two-realm atomic posting are not supported (partial intercompany results are kept for recovery).

## Where captured data appears and how it is labelled

- Captured pending rows are shown on **Fetch from QBO → Pending transactions captured by the AV extension** (Import bank files is for manual statement uploads only).
- Matching runs, transactions and transfers carry a `source_system` column (migration `0016_source_system`):
  `AV_EXTENSION` (passive capture by the extension), `QBO_JSON_IMPORT`, `MOCK_BROWSER`, `FILE_UPLOAD` (uploaded statements), or `MIXED` for a run combining sources.
  Example: `SELECT * FROM match_candidates WHERE source_system='AV_EXTENSION';`

## How capture works without DevTools (extension 1.1.0)

- `qbo-hook.js` runs inside QBO pages (`https://qbo.intuit.com/*`) from page start. It wraps the page's `fetch`/`XMLHttpRequest` and copies only the allowlisted `getTransactions`/`getInitialData` responses. It never sends, changes, delays or replays a request and never reads headers, cookies or request bodies.
- Copies stay in the page until **Start capture**; then the latest pages already loaded are saved, and new pages are saved as QBO loads them.
- After installing or reloading the extension, press F5 once on any QBO tab that was already open (Chrome adds the scripts only to pages loaded afterwards).
- Chrome now shows the extension can "read and change your data on qbo.intuit.com"; this is required for in-page capture.
