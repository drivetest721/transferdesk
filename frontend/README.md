# React frontend

React 19 + Vite, with QBO-inspired navigation and bank-transfer review. Follow the root [startup instructions](../README.md) to run both services.

```powershell
cd C:\Customer\REAL\QBO\frontend
npm install
npm run dev -- --port 5173 --strictPort
```

Open http://127.0.0.1:5173/. Configure `VITE_API_BASE_URL` using `.env.example` if needed. The backend defaults to port 8000. Create the first administrator on the setup screen, then manage companies/accounts in Administration. Accountants do not see admin controls.

The app uploads files by company/role, displays import validation and coverage, starts persistent matching jobs, recovers the last run after refresh, fetches paginated API results, and records versioned reviews. It no longer imports a static customer-data JSON file or builds Excel in the browser. Both Excel downloads come from persisted backend results and decisions.

`npm test` validates display grouping, missing bank-entry semantics, filtering and colour boundaries. `npm run build` produces the production bundle.

`admin-browser-check.cjs` is the current opt-in browser QA utility. It expects the dedicated MySQL test API on 8001, Vite on 5174 and an isolated Chrome debugging session on 9223. It tests company/account setup, pause/resume, registered-file imports, matching, review, Excel and audit history without changing application users or company records. See the root administration guide for details.
