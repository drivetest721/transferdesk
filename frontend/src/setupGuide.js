export const setupSections=[
 {id:'start',title:'Sign in and select your workspace',location:'Sign in / workspace header',steps:[
  'Open the Transfer Desk address shared by your Manager. On another computer in the same office network, use the server address supplied to your team rather than localhost.',
  'Sign in with your own account and change a temporary password if prompted. Select the correct customer and company in the header before working with transactions.',
  'A Manager can add customers, companies, banks and team members. A Reviewer can capture, process and review assigned customer data. A Viewer can inspect data but cannot approve it.',
  'For QuickBooks authorization, a Manager opens the same HTTPS portal address used by the team. If your organization is still using the local test setup, connect from its host computer using the configured localhost address.'
 ],check:'You can sign in, see the intended customer and company, and open the pages allowed for your role.'},
 {id:'customer',video:'initial-settings',title:'Add a customer',location:'Settings / Companies & banks',href:'#settings/companies',steps:[
  'Open Companies & banks and use Add customer. A customer groups the legal companies managed together.',
  'Enter the customer name and relevant contact/responsibility details. Check for an existing record before creating another.',
  'Save the customer, then select it in the workspace header. Create its companies under this customer.',
  'Keep unrelated customers separate. Intercompany matching is limited to companies belonging to the same customer.'
 ],check:'The customer appears in the selector, is active, and owns the intended company records.'},
 {id:'company',video:'initial-settings',title:'Add each company',location:'Settings / Companies & banks',href:'#settings/companies',steps:[
  'Select the customer first, then choose Add company.',
  'Choose a unique permanent company code, such as ACME_US. Enter the display name and legal name. Add aliases used in bank descriptions so company evidence can be recognized.',
  'Save and select the company. Confirm its customer ownership before adding banks.',
  'Review the company period/date restrictions. The dates you intend to capture, process and review must be allowed. Resume paused companies before use.',
  'Repeat for each related legal entity. A bank account belonging to another company must be registered under that company.'
 ],check:'Every legal entity has its own active company record and the permitted dates cover the intended transactions.'},
 {id:'bank',video:'initial-settings',title:'Register and verify bank accounts',location:'Settings / Companies & banks / selected company',href:'#settings/companies',steps:[
  'Select the owning company. Expand its bank section and choose Add bank account.',
  'Enter the account label, bank name, account type, last four digits and currency. Use Bank for bank-transfer matching; cards are not bank-transfer counterparts.',
  'Preserve leading zeros in the last four digits. The current registry requires those suffixes to be unique within a company. If two real accounts share a suffix, ask a Manager to resolve the limitation rather than inventing a number.',
  'Verify ownership against the actual bank/QBO records and mark ownership verified. Confirm the account is active.',
  'Repeat for every bank in every participating company. Register both the sending and receiving banks to support counterpart matching.'
 ],check:'Each bank is under the correct company, has the right currency, is active, and has verified ownership.'},
 {id:'team',video:'initial-settings',title:'Assign team access',location:'Settings / Team access',href:'#settings/team',steps:[
  'As a Manager or Developer, create or edit the team member and choose the appropriate role.',
  'Assign customer access explicitly for Viewers and Reviewers. Company responsibilities alone do not grant access. Managers and Developers have access to all customers.',
  'Save. Access changes can end the affected user session; ask them to sign in again.',
  'Test with the actual user account: it should show only the assigned customers and actions allowed by its role.'
 ],check:'A new accountant can sign in and see the intended customer, company and banks.'},
 {id:'mapping',title:'Map QBO companies and banks',location:'Fetch from QBO / Map pending bank',href:'#qbo',steps:[
  'In QuickBooks, switch to the intended company. Confirm its company ID and each bank account ID using the correct company records. A QBO account ID is different from a bank last-four value.',
  'In Transfer Desk, select the same local company, open Fetch from QBO, and choose Map pending bank.',
  'Choose the registered local bank, enter the exact QBO company ID and QBO bank account ID, then confirm the ownership statement and save.',
  'Repeat for each participating bank and company. If a mapping conflicts with an existing one, ask a Manager to verify the identities before changing it.'
 ],check:'Each bank appears under the correct local company and QBO company ID.'},
 {id:'extension',video:'fetching-transactions',title:'Install and pair the Chrome extension',location:'Chrome extensions and Fetch from QBO',href:'#qbo',steps:[
  'Ask your Manager for the approved extension package and the Transfer Desk address for your office network. Install the extension in Chrome on the computer used to open QuickBooks.',
  'In the extension, enter that Transfer Desk server address. If you are on another computer, do not enter localhost; that address points to your own computer.',
  'Sign in to Transfer Desk with an assigned Reviewer, Manager or Developer account. On Fetch from QBO, choose Pair Chrome extension.',
  'Copy the one-time code into the extension and choose Pair. The code expires after five minutes; pair again when the extension session expires.',
  'If Chrome requests access to the server address, allow it. Refresh any QuickBooks tab that was already open when the extension was installed or updated.'
 ],check:'The extension popup shows the intended Transfer Desk server and your paired session.'},
 {id:'capture',video:'fetching-transactions',title:'Capture your first bank',location:'QBO Banking / Pending or For review',href:'#qbo',steps:[
  'In QBO, switch to the mapped company. Open Bank transactions and the intended bank, then choose Pending / For review. Clear search and date filters.',
  'Open the extension, verify the company/realm, confirm the pending-view checkbox and select Start capture. DevTools is not required.',
  'Page through the list yourself. The extension observes eligible responses as QBO loads them. Repeat for the other banks and related companies.',
  'Check Fetch from QBO: observed/declared counts, coverage and import errors must make sense. Partial coverage means there are still pages to check; missing rows are not treated as posted or deleted.',
  'Repeating a capture with identical IDs and evidence reports no new transactions. It retains existing transactions and reviews. New or changed rows are identified separately.',
  'Check Total received = Rules applied + Without rules. Rule-applied entries remain in the register but never enter transfer matching or Transfers.'
 ],check:'The intended banks have complete coverage, correct company ownership and no unresolved import errors.'},
 {id:'process',video:'fetching-transactions',title:'Process captured transactions',location:'Fetch from QBO, then Transfers',href:'#qbo',steps:[
  'After capture, inspect the observed count, coverage and import errors for each bank on Fetch from QBO. Continue paging in QuickBooks if coverage is incomplete.',
  'Choose Process transactions. This starts matching entries without bank rules; capture alone does not finish matching.',
  'Wait for processing to finish, then open the saved matching run in Transfers. Check the selected customer, company and date coverage before reviewing candidates.',
  'Repeat processing after a new capture brings in new or changed transactions. Previously saved reviews remain available for unchanged observations.'
 ],check:'The run completed and the transfer results correspond to the current captured bank data.'},
 {id:'review',title:'Review results and check the register',location:'Transfers, All transactions and Dashboard',href:'#transfers',steps:[
  'Open a transfer and compare the sending/receiving bank entries, dates, amounts, currencies and matching evidence. Compare alternatives when identity is ambiguous.',
  'Approve only the verified pair, or hold/reject it with an explanatory note. Edit proposed accounting descriptions when appropriate; source bank observations remain unchanged.',
  'Use All transactions for the complete read-only register, including rule-applied and ordinary bank entries. Use Transaction log for the recorded history.',
  'Check Dashboard counts against the current capture and processing state. Rule-applied rows are excluded from transfer review counts and exports.',
  'Recaptures retain unchanged reviews. If transaction evidence changes, the old decision remains in history and the changed version needs a fresh review.'
 ],check:'An accountant can trace each reviewed pair back to its actual source rows and distinguish approval from posting.'},
 {id:'posting',title:'Confirm the QuickBooks company',location:'Settings / Matching preferences / QuickBooks connection',href:'#settings/rules',steps:[
  'A Manager or Developer selects the company in the header and opens Settings, then Matching preferences, then QuickBooks connection.',
  'For a live company, open the organization\'s HTTPS Transfer Desk address and sign in there before connecting QuickBooks. The sandbox-only localhost callback can be used from the local test host, but not from another computer.',
  'Choose Connect QuickBooks, sign in to the intended sandbox or production company, and return to Transfer Desk. Select Refresh authorization status if the company does not appear automatically.',
  'Compare the returned QuickBooks company name and company ID with the selected local company. Tick the confirmation box and choose Confirm QBO company only when they agree.',
  'Repeat for another legal company only when a transfer spans companies. The extension pairing and this accounting connection are separate.',
  'A confirmed connection allows book checks used by accounting plans. It does not match a pending bank-feed item in QuickBooks. After local approval, complete any bank-feed Add/Match action in QuickBooks separately.'
 ],check:'The connection badge says Connected for the correct company. Local approval and QuickBooks bank-feed matching remain distinct states.'},
 {id:'help',title:'Troubleshoot a portal step',location:'Check the page that shows the error',steps:[
  'Cannot sign in from another office computer: use the Transfer Desk network address shared by your Manager and confirm both computers are on the same office network.',
  'No customers appear: ask a Manager to assign your customer access in Team access, then sign in again.',
  'Wrong company or bank: check the selected company, the QBO company ID, QBO bank account ID and verified local bank. Names and last-four digits alone do not prove identity.',
  'Pairing code expired: create a new code on Fetch from QBO and pair the extension again.',
  'Capture is incomplete: clear filters in QuickBooks, page through the pending list, and check that the extension names the correct company and bank.',
  'Connect QuickBooks reports a callback hostname mismatch: sign in again through the same portal hostname registered for the QuickBooks connection. For a live company use the HTTPS portal address; for a local sandbox use localhost on the host computer.',
  'Approved, not posted means the decision is saved in Transfer Desk. It does not mean the bank-feed item has been matched inside QuickBooks.'
 ],check:'The correct company and bank are visible at each step, and any remaining error is shared with the Manager.'}
];
