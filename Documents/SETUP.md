# Transfer Desk — setup, start and user administration

Use the single script **`setup.py`** from the repository root. It prepares the application without importing demonstration transactions, preloading matching results or changing existing user passwords.

Current application release: **v1.0.0**. Run `py setup.py --version` to display it. [CHANGELOG.md](CHANGELOG.md) describes the features available to users. Application release versions are separate from database migration numbers.

## 1. What must already be installed

- Windows with **Python 3.11+** available as `py` or `python`.
- **Node.js 22.12+** (or a supported newer LTS). Node is used to build React, not as a second application server.
- A running **MySQL 8+** server and credentials permitted to create/upgrade the application database. The script creates the database and tables; it does not install the MySQL server or guess its password.
- Internet access on the first run to install Python and JavaScript dependencies.

The script checks requirements and stops with an explanation when one is missing. It does not silently install Windows services, replace your MySQL installation or reset a database.

## 2. First setup — one command

Open **Command Prompt** in the repository folder:

```cmd
cd /d C:\Customer\REAL\QBO
py setup.py
```

If the Python launcher is unavailable but `python` is installed:

```cmd
python setup.py
```

The script automatically:

1. Creates/reuses `.venv` and installs backend requirements.
2. Checks Node/npm and installs the locked frontend dependencies when needed.
3. Creates `backend\.env` from the example only when missing. Existing credentials, SMTP/QBO settings and encryption keys are preserved.
4. Asks for MySQL host, port, database, username and hidden password only if no database connection is configured. Passwords are not passed on the command line or printed.
5. Creates the named MySQL database if absent and runs versioned Alembic migrations. Existing records are preserved.
6. Generates missing bank/OAuth encryption keys and saves them locally. If encrypted records already exist and their key is missing, setup stops and asks you to restore the original key rather than generating an unusable replacement.
7. Asks you to create the first **Manager** application account only when the users table is empty. Existing users are kept; no sample account is added. Application and MySQL credentials are separate.
8. Builds React for the same origin as the backend.
9. Starts the backend, waits for its health check and opens **`http://127.0.0.1:8000`**.

Keep that terminal open. **Ctrl+C** stops the service started by this launcher. It does not stop an unrelated service already running in another terminal.

Do not open `frontend\index.html` directly. With this launcher, you do not need a separate Vite terminal or a manually entered frontend API URL. React and `/api` are served together, avoiding separate-port/hostname connection issues.

## 3. Normal start after setup

```cmd
cd /d C:\Customer\REAL\QBO
py setup.py --start
```

This starts the prepared application without reinstalling dependencies or rebuilding React.

Prepare everything without starting:

```cmd
py setup.py --setup-only
```

Check the existing database, schema, build and application availability:

```cmd
py setup.py --check
```

Start without opening a browser:

```cmd
py setup.py --start --no-browser
```

Use another port if 8000 is occupied:

```cmd
py setup.py --port 8002
```

On subsequent launches of that port:

```cmd
py setup.py --start --port 8002
```

The launcher registers its local frontend origins in `.env`. If an existing backend is using outdated code/configuration, stop it in its own terminal, then restart through this script. The script refuses to kill another process or assume an unknown service on that port is Transfer Desk.

## 4. Updating an existing installation

Stop the application's existing terminal first, update the repository, then run:

```cmd
py setup.py
```

The same command applies new migrations and rebuilds React. It preserves users, companies, banks, settings, source files and existing transaction data. It never runs `bootstrap_real_data --apply` or any transaction-reset routine.

Back up the database and `backend\.env` before moving machines. Encryption keys must move with the database. Replacing a key does not decrypt existing records. Keep `.env`, local setup logs and database backups private and outside version control.

## 5. Sign-in and connection messages

The original message **“The matching service is unavailable”** meant the browser could not contact the API. It was not a password validation result. The setup path now waits for the backend and uses one origin for frontend and API.

- **Connection unavailable:** the application cannot reach the backend. Start the launcher, then select **Retry connection**. Credential submission is disabled until the connection is available.
- **Username or password is incorrect:** connection succeeded, but authentication did not. Paused/archived accounts receive the same generic message.
- **Too many sign-in attempts:** wait for the existing 15-minute limit. Five failed attempts are recorded persistently.
- **Your session ended:** sign in again. Normal anonymous session checks return an unauthenticated state without deliberately producing a 401 error on the sign-in page.
- **Set your password:** an administrator issued temporary credentials. You must choose your own password before entering the workspace. Restricted API access is enforced on the server too.

Passwords require 12–200 characters when created or changed. Confirmation and show/hide controls are provided. Password whitespace is preserved rather than silently trimmed.

## 6. User create/read/update/remove operations

Open **Settings → Team access** as Manager or Developer.

| Operation | Behavior |
| --- | --- |
| Add team member | Create a local account with display name, username, email, role, company responsibilities and notes. Username is the stable sign-in identity. |
| First sign-in password change | Enabled by default in the creation form. The user must change the initial password before workspace access. |
| Read/search/filter | Team table supports existing search/sort/column filters, plus Active/Paused/Archived/All status selection. Archived users are hidden from the current list by default. |
| Edit details | Update display name, contact email, job/responsibility, company assignments and notes with optimistic version checks. |
| Change role | Viewer, Reviewer, Manager or Developer. Role changes revoke existing sessions. At least one active administrator must remain. |
| Pause / Resume | Pause blocks sign-in and revokes sessions. Resume enables a reviewed account. You cannot pause your own sign-in. |
| Reset password | Set and confirm a temporary password for another user, with a reason. Existing sessions are revoked and the user must change the temporary password at sign-in. |
| Archive | Reversible user removal. Blocks sign-in, revokes sessions and removes the user from the current list. Historical reviews/audit ownership remain intact. Your own account and the last active administrator are protected. |
| Restore | Find the account under Archived and provide a reason. It returns as **Paused**; review its details and select Resume before granting access. |

There is intentionally no hard-delete operation that breaks historical accounting ownership or reuses an archived username. Removal is implemented as archiving. Email invitations and password-reset emails are not sent by these forms: share initial/temporary credentials through your approved secure channel.

Viewer and Reviewer cannot manage other users. Every signed-in role can change its own password. Existing company-assignment behavior is unchanged by this work; assigning responsibility does not redesign the legacy workspace permissions.

## 7. Change your own password

Open **Settings → My profile → Change my password**. Enter the current password, a different new password and confirmation.

On success, all of that user's sessions are revoked, including the current session, and the app asks for sign-in with the new password. An administrator uses this same self-service path for their own password; Reset password in Team access is for other users.

## 8. Local recovery if the only administrator forgets their password

A trusted operator with access to this repository, its `.env` and database can use:

```cmd
py setup.py --reset-password YOUR_USERNAME
```

The script prompts for a new password and confirmation with hidden input. It preserves that user's role/status, revokes sessions and logs a local-console recovery event. It does not print the new password, reactivate an archived user or create another administrator. This is a local administrative recovery command, not an unauthenticated web reset endpoint.

## 9. Logging and access controls

- User creation, detail/role changes, pause/resume, reset, archive/restore, password changes and local recovery have audit events with actor/time and applicable reasons.
- Successful and failed sign-ins are recorded. Successful sign-in request logs identify the authenticated user.
- Protected API requests retain request references, response status and timing. Static React assets are not treated as failed sign-in attempts.
- Passwords, hashes, cookies, reset values, tokens and authentication headers are not returned in user APIs or audit payloads. Password-related validation errors omit submitted input values.
- Session cookies remain HttpOnly, SameSite=Lax and Secure when served over HTTPS. Password/role/pause/archive changes revoke relevant sessions; pending-extension credentials remain bound to those sessions.
- The existing Audit history and Developer logs pages show the recorded events. Accounting source data and matching rules are unchanged.

## 10. Troubleshooting

| Problem | Action |
| --- | --- |
| `py` or `python` not found | Install Python with its launcher/PATH option, then reopen CMD. |
| Node/npm unavailable or too old | Install a supported Node LTS, then reopen CMD and rerun setup. |
| MySQL connection/schema setup fails | Check that MySQL is running, the configured host/port/password are correct, and the account has database/schema creation permissions. Existing `.env` is preserved, so correct its values rather than deleting unrelated keys. |
| Port occupied | Stop the old application in its own terminal or select another port. The launcher does not terminate unrelated processes. |
| Backend does not start | Inspect `backend\data\setup\backend.log`; rerun `py setup.py --check`. |
| Browser opens but cannot sign in after an upgrade | Stop/restart the existing backend so it loads updated origins, migrations and routes; refresh the browser with Ctrl+F5. |
| Missing encryption key with existing encrypted records | Restore the original key from the private backup. Do not rotate it as a repair. |
| Dependency installation fails | Fix the network/package error and rerun the same setup command; the database is not reset. |

The default launcher binds to the local PC only. An approved LAN deployment still needs HTTPS, a trusted local proxy and explicitly configured application origins. OAuth, SMTP and the pending extension retain their separate configuration; they are not required for basic account setup and sign-in.

## 11. Verification

Verified using isolated data: user create/read/edit, all four roles, pause/resume, reset and forced password change, session revocation, archive/restore, password whitespace preservation, validation redaction and audit events. The bundled React application was tested in Chrome, including a simulated unavailable API and Retry connection recovery.

Setup functions were exercised against a newly created disposable MySQL database: database creation, private key generation, all migrations through 0011, first-Manager creation and repeat setup without duplicate users or transaction seeding. Existing application users and its empty transaction workspace were preserved.

Developer regression commands (not required for normal setup):

```cmd
.venv\Scripts\python.exe -m pytest backend\tests -q
cd frontend
npm test
npm run build
```

## Updating the application version

Edit only the root `VERSION` file, for example `1.0.1`. Do not set an additional version in `.env` or edit package versions manually. The application displays exactly this value: `1`, `1.0` and `1.0.0` stay as entered. Package and extension metadata use the required three-part equivalent; they do not change the displayed value.

For a prepared installation, run:

```cmd
npm --prefix frontend run build
```

The build reads `VERSION` for the UI and automatically updates frontend package/lock metadata and the Chrome extension manifest. Restart the backend so its health response and API documentation read the new version, then refresh the browser. For development, restart `npm run dev` after changing `VERSION`. Reload the unpacked Chrome extension if you use it.

`py setup.py` also builds the frontend as part of normal setup. `py setup.py --start` starts an existing build; it does not rebuild version changes. Add user-facing release notes in `CHANGELOG.md` separately; changing the version number does not invent release notes.
# LAN access and QuickBooks authorization

For the Hostinger VPS at `31.97.236.30` and the public
`transferdesk.accuvelocity.in` hostname, follow
[the VPS deployment guide](../deployment/ROUTE53_VPS_HTTPS.md) instead of the
local LAN instructions below.

Run the application on the host computer with `py setup.py --start`. The launcher
binds both services to the LAN by default, opens `http://localhost:5185` on the
host, and prints `http://<host-private-IP>:5185` for other computers on the same
network. Each browser sends `/api` to its own frontend origin; Vite forwards those
requests to the backend on port 8012. The launcher also adds the detected private
IP origins to `QBO_FRONTEND_ORIGINS`. Allow inbound port 5185 on the host's private
network. Port 8012 is needed only for direct API access and the extension bridge.

For the local Intuit OAuth registration, use
`QBO_REDIRECT_URI=http://localhost:8012/api/qbo/callback` and
`QBO_FRONTEND_URL=http://localhost:5185`, and register that exact redirect URI in
the Intuit app. A Manager must perform Connect QuickBooks from a browser on the
host computer at `http://localhost:5185`. A LAN user's `localhost` refers to that
user's own computer, so the local callback cannot complete from a remote browser.
Once the company connection is confirmed, LAN users continue using the printed
private-IP frontend link with their own sign-ins. Restart the backend after any
OAuth or origin changes. A browser must sign in again when switching between
`localhost` and a private-IP address because cookies are host scoped.

For remote OAuth authorization, deploy an HTTPS hostname reachable from all
clients, register its exact callback in Intuit, and use that hostname for both
frontend and API. A private-IP HTTP callback is outside the current OAuth URL
validation and should not be substituted for the localhost registration.
