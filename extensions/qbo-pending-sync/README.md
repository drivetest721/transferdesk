# AccuVelocity Pending Import

Load this directory with Chrome → `chrome://extensions` → Developer mode → **Load unpacked**.

This extension imports a JSON file selected by the user into a paired local application. **It does not capture transactions directly from QBO.** Live page capture is disabled; there are no QBO host permissions, content scripts, cookie access or private-endpoint interception.

Follow [the setup and pairing guide](../../QBO_PENDING_SYNC_SETUP.md). Its local-only backend allowlist and exact extension-origin registration are intentional restrictions. User customer assignments and any narrower pending-company/token permissions are enforced by the backend.
