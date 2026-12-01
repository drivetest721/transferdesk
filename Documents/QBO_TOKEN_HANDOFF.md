# Playground authorization and backend-managed tokens

The backend now accepts a one-time token handoff from `playground_automation`. It uses its existing QBO OAuth client for all subsequent recorded-book reads and posting. The worker checks connected companies every minute and refreshes tokens when five minutes or less remain. Reads and posting also refresh on demand and retry an authorization failure once using the latest encrypted token pair.

## Configure the private JSON

Use `backend/customers.example.json` as a structure reference. Keep the real file at ignored `backend/customers.json` (or `QBO_CUSTOMER_CONFIG_FILE`). Under a customer's `intuit` block, specify the exact app client ID, client secret and environment used by the automation. Under each company's existing realm/bank configuration, add:

```json
"oauth": {
  "token_file": "../playground_automation/data/companies.json"
}
```

Relative paths resolve against the customer configuration file's directory. The automation format is an object keyed by realm ID; the selected record must also contain that same `realm_id`. The file is read server-side only. A token for another realm cannot be attached to the configured company.

Alternatively, use inline values in that company's private `oauth` block:

```json
"oauth": {
  "access_token": "YOUR_ACCESS_TOKEN",
  "refresh_token": "YOUR_REFRESH_TOKEN",
  "access_token_expires_at": "2026-12-01T16:00:00+05:30",
  "refresh_token_expires_at": "2027-01-01T16:00:00+05:30",
  "client_id": "YOUR_INTUIT_APP_CLIENT_ID",
  "environment": "sandbox"
}
```

Use actual expiry timestamps with timezone offsets. Refresh expiry is optional; when Intuit supplies it, the backend retains the returned lifetime. Do not combine inline tokens with `token_file`. Tokens are per company, not per bank. Each company's banks use its realm authorization and existing account mappings.

Machine configuration still needs `QBO_OAUTH_DATA_KEY`, callback/frontend URLs, database settings and the existing write guards in `backend/.env`. Import does not enable QBO writes or change posting allowances.

## Handoff and operation

1. Authorize the correct company using the automation. `python playground_automation/scripts/get_tokens.py --connect --connect-only` opens the browser, exports tokens once and exits; manual login/MFA remains in the browser. `--connect-only` alone retains an existing export when one is present. Set `INTUIT_ENVIRONMENT` in its private `.env` to the selected app environment.
2. Add the company's `oauth` block to the private customer JSON. Stop any already-running standalone refresh process. The automation's normal loop exits when the default backend customer file points to its token store, avoiding competing refresh owners. For custom configuration paths, stop the standalone process explicitly.
3. Restart the backend after installing the update. In **Settings > Matching preferences**, select the company. Under **QuickBooks authorization for posting**, click **Import configured tokens**. Alternatively run `.venv/Scripts/python.exe -m backend.manage sync-qbo-tokens --company YOUR_COMPANY_CODE`.
4. Import verifies the refresh grant using this customer's app and reads CompanyInfo from the configured official QBO environment/realm. It stores tokens encrypted, then shows **Confirm company identity**. Confirm only after checking the returned company and realm. The import does not post accounting entries.
5. The backend is now the refresh owner. Updated tokens are saved in MySQL, not written back into the bootstrap JSON. Repeated imports retain the existing database authorization instead of overwriting it with stale file tokens. A failed CompanyInfo read retains rotated credentials encrypted in awaiting-verification state; retry import to resume verification.
6. Use the normal approved-preview posting flow. If authorization expires or is revoked, reconnect through the Settings authorization controls. Disconnect/reconnect preserves unfinished posting bindings; ordinary disconnected bank links may need `sync-config` again. Neither token refresh nor posting completes native QBO For review Add/Match actions.

## Verification and current deployment limit

Automated tests use provider doubles and cover inline/file input, wrong realms, confirmation, encryption/redaction, persisted rotation after a failed identity read, duplicate imports, proactive refresh and role restrictions. They do not certify live credentials.

During this implementation, the existing automation export's realm did **not** match the Anderson realm in the private customer configuration. No token was imported into Anderson and no live QBO accounting entry was written. Obtain authorization for the matching company, or configure the correct registered company/realm, before importing.

Generated token/session files are ignored going forward. Some automation data/session artifacts were already tracked by Git; ignore rules do not remove previously tracked files or historical copies. Keep those artifacts out of commits and use replacement credentials where existing secret exposure requires it.

Intuit references: [OAuth 2.0](https://developer.intuit.com/app/developer/qbo/docs/develop/authentication-and-authorization/oauth-2.0), [Intuit OAuth client and token handling](https://github.com/intuit/oauth-jsclient). Access-token expiry does not require browser login every hour; the latest refresh token is used for renewal. Refresh authorization itself can expire or be revoked and may require user reauthorization.
