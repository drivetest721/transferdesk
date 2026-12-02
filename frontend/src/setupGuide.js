export const setupSections=[
 {id:'start',title:'Before you start',location:'Workspace administrator',steps:[
  'For a first installation, the server operator needs Python 3.11 or later, Node.js 22.12 or later and a running MySQL server. Open a terminal in the project folder and run py setup.py.',
  'Follow the launcher prompts for MySQL access and first-Manager setup. The launcher prepares dependencies, database migrations and the frontend build. Keep database passwords and encryption keys in the private server configuration.',
  'Ask a Manager or Developer to complete customer, company, bank and team setup. A Reviewer can import and review assigned customer data; a Viewer has read-only access.',
  'On the server, start the prepared workspace with py setup.py --start. Use the address printed by the launcher. For trusted private-network access, the operator uses --lan and shares that server address.',
  'Sign in. Keep the same hostname throughout the session: localhost and 127.0.0.1 have different cookies. Change your temporary password if asked.',
  'Have the customer name, legal company names, permanent company codes, bank names, last four digits, currencies and verified QBO company/account IDs ready.'
 ],check:'You can sign in and open Settings. The correct customer and company can be selected in the header.'},
 {id:'customer',title:'Add a customer',location:'Settings / Companies & banks',href:'#settings/companies',steps:[
  'Open Companies & banks and use Add customer. A customer groups the legal companies managed together.',
  'Enter the customer name and relevant contact/responsibility details. Check for an existing record before creating another.',
  'Save the customer, then select it in the workspace header. Create its companies under this customer.',
  'Keep unrelated customers separate. Intercompany matching is limited to companies belonging to the same customer.'
 ],check:'The customer appears in the selector, is active, and owns the intended company records.'},
 {id:'company',title:'Add each company',location:'Settings / Companies & banks',href:'#settings/companies',steps:[
  'Select the customer first, then choose Add company.',
  'Choose a unique permanent company code, such as ACME_US. Enter the display name and legal name. Add aliases used in bank descriptions so company evidence can be recognized.',
  'Save and select the company. Confirm its customer ownership before adding banks.',
  'Review the company period/date restrictions. The dates you intend to capture, process and review must be allowed. Resume paused companies before use.',
  'Repeat for each related legal entity. A bank account belonging to another company must be registered under that company.'
 ],check:'Every legal entity has its own active company record and the permitted dates cover the intended transactions.'},
 {id:'bank',title:'Register and verify bank accounts',location:'Settings / Companies & banks / selected company',href:'#settings/companies',steps:[
  'Select the owning company. Expand its bank section and choose Add bank account.',
  'Enter the account label, bank name, account type, last four digits and currency. Use Bank for bank-transfer matching; cards are not bank-transfer counterparts.',
  'Preserve leading zeros in the last four digits. The current registry requires those suffixes to be unique within a company. If two real accounts share a suffix, ask the operator to resolve the limitation rather than inventing a number.',
  'Verify ownership against the actual bank/QBO records and mark ownership verified. Confirm the account is active.',
  'Repeat for every bank in every participating company. Register both the sending and receiving banks to support counterpart matching.'
 ],check:'Each bank is under the correct company, has the right currency, is active, and has verified ownership.'},
 {id:'team',title:'Assign team access',location:'Settings / Team access',href:'#settings/team',steps:[
  'As a Manager or Developer, create or edit the team member and choose the appropriate role.',
  'Assign customer access explicitly for Viewers and Reviewers. Company responsibilities alone do not grant access. Managers and Developers have access to all customers.',
  'Save. Access changes can end the affected user session; ask them to sign in again.',
  'Test with the actual user account: it should show only the assigned customers and actions allowed by its role.'
 ],check:'A new accountant can sign in and see the intended customer, company and banks.'},
 {id:'mapping',title:'Map QBO companies and banks',location:'Fetch from QBO / Map pending bank',href:'#qbo',steps:[
  'In QBO, switch to the intended company and verify its numeric company realm ID. Identify the QBO account ID for each bank from verified account data. These are different from local company codes and bank last-four digits.',
  'For a manual mapping, select the local company on Fetch from QBO, choose Map pending bank, enter the exact realm and QBO bank account ID, choose the owning local bank and confirm ownership.',
  'For managed deployments, the operator maintains backend/customers.json: each customer has pending_capture enabled as appropriate; each company specifies realm_id and banks with last_four and qbo_account_id.',
  'The operator runs .venv/Scripts/python.exe -m backend.manage check-config first, then sync-config. Check the report; resolve identity conflicts instead of silently reassigning a mapped bank.',
  'Private configuration must remain on the server. Do not paste app secrets, tokens, cookies or browser session data into transaction JSON, notes or screenshots.'
 ],check:'Every intended company/realm/bank combination maps to one correct local bank with verified ownership.'},
 {id:'extension',title:'Install and pair the Chrome extension',location:'Chrome extensions and Fetch from QBO',href:'#qbo',steps:[
  'On each workstation, open chrome://extensions, enable Developer mode, select Load unpacked and choose the extensions/qbo-pending-sync folder.',
  'Open the extension connection settings and copy its extension origin. The server operator adds that exact value to QBO_PENDING_EXTENSION_ORIGINS in backend/.env and restarts the backend.',
  'Set the extension backend address to the launcher server address. Use the server LAN address on another workstation; 127.0.0.1 on that workstation would point to itself.',
  'Sign into the application as a Reviewer, Manager or Developer with the required customer access. On Fetch from QBO, choose Pair Chrome extension.',
  'Copy the one-time pairing code into the extension and select Pair. The code expires after five minutes. Paired access lasts up to thirty minutes and ends when its application session ends; pair again when needed.',
  'If Chrome asks for access to the configured backend host, grant it for that address. Reload QBO tabs that were already open when the extension was installed or reloaded.'
 ],check:'The popup identifies the paired user and the intended backend. No real banking actions are performed by pairing.'},
 {id:'capture',title:'Capture your first bank',location:'QBO Banking / Pending or For review',href:'#qbo',steps:[
  'In QBO, switch to the mapped company. Open Bank transactions and the intended bank, then choose Pending / For review. Clear search and date filters.',
  'Open the extension, verify the company/realm, confirm the pending-view checkbox and select Start capture. DevTools is not required.',
  'Page through the list yourself. The extension observes eligible responses as QBO loads them. Repeat for the other banks and related companies.',
  'Check Fetch from QBO: observed/declared counts, coverage and import errors must make sense. Partial coverage means there are still pages to check; missing rows are not treated as posted or deleted.',
  'Repeating a capture with identical IDs and evidence reports no new transactions. It retains existing transactions and reviews. New or changed rows are identified separately.',
  'Check Total received = Rules applied + Without rules. Rule-applied entries remain in the register but never enter transfer matching or Transfers.'
 ],check:'The intended banks have complete coverage, correct company ownership and no unresolved import errors.'},
 {id:'process',title:'Configure processing and find transfers',location:'Settings / Matching preferences, then Fetch from QBO',href:'#settings/rules',steps:[
  'In Matching preferences, select the company under Automatic transaction processing and choose the desired complete-capture preference. Changes save immediately.',
  'For the first validation, use Process transactions on Fetch from QBO. Only entries without rules are passed to interbank and intercompany matching.',
  'If a complete capture has no processing run, process it manually and ask the operator to check the automatic trigger configuration. Capture completeness alone does not prove matching has finished.',
  'Wait for the run to complete, then open Transfers. Same-company interbank and separate-company intercompany candidates use exact opposite amounts, compatible currencies and dates within two days; bank references must agree.',
  'New capture data can make old results stale. Until current data is processed, the app shows work awaiting processing rather than presenting an earlier run as the current result.'
 ],check:'The matching results correspond to the current capture and contain only entries without rules.'},
 {id:'review',title:'Review results and check the register',location:'Transfers, All transactions and Dashboard',href:'#transfers',steps:[
  'Open a transfer and compare the sending/receiving bank entries, dates, amounts, currencies and matching evidence. Compare alternatives when identity is ambiguous.',
  'Approve only the verified pair, or hold/reject it with an explanatory note. Edit proposed accounting descriptions when appropriate; source bank observations remain unchanged.',
  'Use All transactions for the complete read-only register, including rule-applied and ordinary bank entries. Use Transaction log for the recorded history.',
  'Check Dashboard counts against the current capture and processing state. Rule-applied rows are excluded from transfer review counts and exports.',
  'Recaptures retain unchanged reviews. If transaction evidence changes, the old decision remains in history and the changed version needs a fresh review.'
 ],check:'An accountant can trace each reviewed pair back to its actual source rows and distinguish approval from posting.'},
 {id:'posting',title:'Authorize QBO posting when required',location:'Settings / Matching preferences / QuickBooks connection',href:'#settings/rules',steps:[
  'Pending capture and accounting authorization are separate. Ask the operator to configure the correct Intuit app/environment and the company realm before importing authorization.',
  'The private customer JSON may reference the playground automation token file or contain that company’s initial tokens and expiry timestamps. Tokens must belong to the exact configured realm and app.',
  'Select the company in Settings and choose Import configured tokens, or use Connect QuickBooks. Check the returned QBO company and realm before confirming.',
  'After confirmation, the backend stores tokens encrypted and manages refresh. Do not run a competing standalone refresh loop for the same token set. Reauthorization may still be required if access is revoked or refresh authorization expires.',
  'Before posting, the operator/accountant must verify bank and Due to / Due from account mappings, posting allowance, any independent approval, open company periods and the server write guards. Test the workflow in a sandbox first.',
  'For an approved transfer, check QBO books, choose create/link/correct, prepare and confirm the exact preview, then verify the saved receipt. Native bank-feed Add/Match in QBO remains a separate action.'
 ],check:'The company identity is confirmed and the accounting receipt has been verified. A local approval or rule suggestion is never proof of posting.'},
 {id:'help',title:'Troubleshoot setup and repeat onboarding',location:'Check the failed step first',steps:[
  'Connection unavailable despite HTTP 200: check that the browser origin and backend CORS configuration use the actual frontend hostname/port. Restart after configuration changes; do not mix localhost and 127.0.0.1 during a session.',
  'No customers assigned: a Manager must assign customer access in Team access, then the affected user signs in again.',
  'Company/bank not recognized: verify the realm, QBO account ID, local bank ownership, active status and customer JSON mapping. A display name or last four digits cannot replace a QBO account ID.',
  'Pairing expired: sign in again if necessary and create a fresh code. A code is single-use and is not an access token.',
  'Capture partial: keep paging, clear filters, and check that the popup still names the correct company/bank. After an extension update, reload it and refresh already-open QBO tabs.',
  'No new transactions: unchanged data is already saved. Open its existing processing run; repeat capture later to check for new bank activity.',
  'For another bank, repeat bank registration, mapping and capture. For another company, repeat company/bank setup, realm mapping and authorization. For another customer, also create the customer and assign team access.'
 ],check:'Complete one small end-to-end example before rolling the setup out to every bank or company.'}
];
