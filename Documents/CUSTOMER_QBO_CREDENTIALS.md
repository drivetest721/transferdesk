# Customer-specific Intuit credentials

Each QBO company is authorized separately. Customers can share one Intuit developer app or provide their own. Client ID and secret identify that app, not the company Realm ID or QBO login.

1. Edit `backend/qbo_customers.json`, a private file excluded from Git. Follow `backend/qbo_customers.example.json`. Key each profile by the customer database ID from your customer registry, not the company name.
2. Each profile needs `client_id`, `client_secret` and `environment` (`sandbox` or `production`). The file is server-only; secrets are not included in API responses.
3. Set `QBO_CUSTOMER_CREDENTIALS_FILE=C:/Customer/REAL/QBO/backend/qbo_customers.json` in `backend/.env`, using your actual absolute path. Restart the backend.
4. Keep `QBO_REDIRECT_URI`, `QBO_FRONTEND_URL` and `QBO_OAUTH_DATA_KEY` in `.env`. Register the same callback URL in each Intuit app. Keep the encryption key stable.
5. Connect each company through Fetch from QBO. The backend resolves credentials from its stored customer ID, never an arbitrary browser-supplied profile.

When enabled, missing customer profiles fail closed rather than borrowing another customer's credentials. Without the file setting, existing `.env` single-app credentials remain supported. The empty private file is prepared but not enabled automatically, preserving your current connection.

Switching an existing connection to a different app requires reconnection. Older connections without a saved app binding also require reconnection when moving to customer profiles. Refresh and disconnect use the customer's profile. Tokens remain encrypted in the existing database. Restrict access to the private file to the backend service account and protect its backups.

No secrets were copied or printed, and live posting remains disabled.
