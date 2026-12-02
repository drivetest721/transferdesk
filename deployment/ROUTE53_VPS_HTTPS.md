# Transfer Desk at transferdesk.accuvelocity.in on Hostinger VPS

Target public IPv4: `31.97.236.30`. This is a public VPS deployment, separate
from the current Windows workspace. Do not point DNS at `192.168.21.18`.

## 1. Create the subdomain in Route 53

In the existing public `accuvelocity.in` hosted zone, choose **Create record**.
Use record name `transferdesk`, type **A**, value `31.97.236.30`, simple routing,
alias **off**, TTL 300. This creates `transferdesk.accuvelocity.in`. Leave the
root `accuvelocity.in` A record, MX, NS and other records unchanged. Verify
public DNS returns `31.97.236.30` for the new name.

## 2. Put the application on the VPS

Copy or deploy this project to the VPS using your normal deployment process.
Prepare Python, Node, a MySQL database and the private backend configuration.
Preserve database records and the existing encryption keys when migrating an
existing installation; changing keys prevents decrypting stored bank/OAuth data.
Run Alembic migrations and build the frontend with `npm run build`. The FastAPI
backend serves the built frontend at `/`, so Vite is not needed for users.

Run Uvicorn as a persistent service on `127.0.0.1:8012`, trusting proxy headers
only from `127.0.0.1`. The equivalent command is:

```text
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8012 --proxy-headers --forwarded-allow-ips 127.0.0.1
```

Set `QBO_PENDING_REQUIRE_HTTPS=true` on the VPS. The proxy must forward the
original HTTPS scheme, or extension requests will be rejected. Keep MySQL on
the VPS loopback address; if the database is on another host, require an
encrypted MySQL connection and restrict its firewall to this VPS.
Create a dedicated MySQL user for this application with access only to its
database. Store `backend/.env`, `backend/customers.json`, database backups and
encryption keys outside the web root with access limited to the service
account. Encrypt backups and retain the original keys so saved OAuth and bank
data remain readable after restore.

Do not run the Windows LAN launcher as the production VPS service. Check that
the backend and database are healthy locally before routing user traffic.

## 3. Add HTTPS reverse proxy

Install ordinary Caddy on the VPS and use
`deployment/Caddyfile.vps.example`. Caddy forwards the hostname to the local
backend and automatically requests/renews a public TLS certificate. Public DNS
must already point to this VPS, and TCP ports 80 and 443 must be open in both
the VPS firewall and Hostinger firewall. Keep 8012 and MySQL closed to the
public internet. If the VPS already runs nginx or another server on 80/443,
configure that existing proxy instead; do not start a competing listener.

## 4. Set application and Intuit URLs

In the VPS backend environment, merge the URL settings from
`deployment/backend.vps.env.example` into your private `backend/.env` (or
service environment). Keep the existing MySQL credentials and encryption keys.
The required public URLs are:

```text
QBO_FRONTEND_URL=https://transferdesk.accuvelocity.in
QBO_REDIRECT_URI=https://transferdesk.accuvelocity.in/api/qbo/callback
QBO_FRONTEND_ORIGINS=https://transferdesk.accuvelocity.in
```

The VBO customer profile must use the Production Intuit client ID/secret and
`environment=production`. Keep Anderson's saved realm `9341458768594076` and
its existing bank mappings. Register the exact redirect URL above under the
Intuit app's **Production → Redirect URIs**, then restart the backend.

## 5. Verify and connect

Open `https://transferdesk.accuvelocity.in` on a user computer. Confirm the
certificate is trusted and the sign-in works. `https://transferdesk.accuvelocity.in/api/health`
should return Transfer Desk health JSON. Sign in again using the HTTPS hostname
before starting OAuth. In Settings → Matching preferences → QuickBooks
connection, connect Anderson and verify that Intuit returns realm
`9341458768594076` before confirming the company.

This OAuth connection supports QBO accounting-book checks. QBO pending bank-feed
Add/Match remains a separate action outside the Accounting API.

## 6. Re-pair the Chrome extension

`QBO_FRONTEND_URL` is for the OAuth browser return. The extension has its own
backend address. In the extension popup, set that address to the origin
`https://transferdesk.accuvelocity.in` (no `/api` path). Accept Chrome's
one-time host permission for this HTTPS origin.

On the VPS, set `QBO_PENDING_EXTENSION_ORIGINS` to the exact
`chrome-extension://...` origin shown in the extension popup. Keep any other
authorized extension origins only if those installations are still in use.
Restart the backend after changing this setting. The extension's bearer token
is scoped to its original backend and portal session, so create a new pairing
code from Fetch from QBO and pair again after switching to the VPS.

Move the existing MySQL records, customer configuration and encryption keys to
the VPS before expecting prior mappings, approvals and capture history there.
Without that data the new server is a separate empty Transfer Desk instance.
After pairing, open the mapped QBO company and Pending / For review page,
refresh the tab, capture one bank, and verify the received count in the VPS
portal before processing transactions.

## 7. Enable guarded QBO accounting entries when ready

An approved transfer can be prepared as a QBO accounting entry from Transfers.
The app checks all supported ledger entities for possible existing bank effects,
uses stable pending-row IDs as bank references, and keeps one durable Intuit
`requestid` for retries. If QBO already indicates a Match candidate, a new
create is blocked. Existing entries should be linked after identity review;
do not delete and recreate an entry merely to avoid a duplicate.

First deploy and test the updated code with the write guards disabled. For an
authorized production rollout, grant the executing Manager a posting allowance
in Team access and explicitly set both `QBO_WRITE_ENABLED=true` and
`QBO_PRODUCTION_WRITE_ENABLED=true` in the VPS backend environment, then restart
the backend. Start with one low-value same-company transfer captured by the
extension. **Approve & post to QBO** creates a QBO Transfer only when both bank
rows have stable pending IDs, their dates match, the completed ledger search
finds no possible existing entry, and the running server permits production
writes. A verified receipt marks the accounting entry recorded. Ambiguous,
existing, intercompany and grouped transfers are blocked from this direct path
and need separate accounting review. An uncertain write retains its original
operation and request identity for recovery; never delete and recreate it to
retry. Downloaded bank-feed items still need matching in the QBO interface.
