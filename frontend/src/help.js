const columns={
 'QBO type':'Accounting entity returned by QuickBooks, such as Transfer, Purchase or JournalEntry. These are recorded book entries, not pending bank-feed items.',
 'QBO transaction ID':'The recorded transaction identity within this QBO company. The entity type and bank leg also form part of its identity; an ID alone is not globally unique.',
 'Bank legs':'Bank-side accounting movements extracted from the supported entities. One transfer can yield two bank legs; this count is not a pending bank-feed count.',
 Rows:'Number of non-empty transaction rows accepted by the server after virus and format checks. Headers and blank rows are excluded. The count is unavailable until upload and validation complete.',
 Format:'File extension: CSV, XLSX or XLS. All files in this import contain raw bank transactions.',
 Size:'File size in MB and exact bytes. Upload limits are 30 MB per file and 150 MB per check.',
 'File check':'Server validation and virus-scan status. Only a validated batch can be used to find transfers.',

 'Matching check':'Evidence or conflict reported by the matching engine for this source entry. A candidate match still needs accountant verification.',
 'Review status':'Latest saved accountant decision, or the engine matching state when no decision has been saved.',
 'Transfer type':'Interbank means the same company; Intercompany means different companies.',
 'Needs attention':'Matching issue or coding conflict still requiring an accountant review. A saved Reviewed decision removes it from this queue.',
 Date:'Date recorded on the source bank transaction.',
 Transaction:'Source company, bank account and the original bank description. Money in is a credit; money out is a debit.',
 Amount:'Signed source amount. Positive means money in; negative means money out.',
 Counterpart:'The other company and bank account, with the candidate transaction date when available. Multiple candidates still need review.',
 Evidence:'Supporting evidence score based on the matching checks. A high score is not a guarantee or approval.',
 Status:'Current state of this record.',
 Person:'Team member name and contact email. A different sign-in username and job title appear when available.',
 Role:'Workspace permissions: Viewer, Reviewer, Manager or Developer. Role changes require signing in again.',
 'Customer access':'Customers a Viewer or Reviewer can access. Managers and Developers automatically have access to all customers.',
 Companies:'Company responsibilities within the workspace. Access to customer data is controlled separately by Customer access.',
 'Posting limit':'Maximum posting allowance for an authorized Manager or Developer; server write guards and independent approval still apply.',
 'Last sign-in':'Most recent successful sign-in recorded for this team member.',
 Actions:'Available actions for this record. Some actions require a Manager or Developer role.',
 When:'Time the event was recorded, shown in AM/PM format.',
 Who:'Person or background process that performed the recorded action.',
 Action:'Type of change or event recorded in the audit trail.',
 Result:'Whether the recorded action succeeded or failed.',
 Details:'Recorded changes, with before and after values when available.',
 Method:'HTTP request method used by the application.',
 Route:'API endpoint that handled this request.',
 'Duration (ms)':'Time taken to process the request, in milliseconds.',
 Reference:'Identifier used to trace this request in the application logs.',
 'What happened':'Action recorded in the activity history.',
 'Bank entry':'Company, bank account and source transaction connected to this event.',
 Note:'Review note or explanation saved with this action.',
 To:'Email address that will receive, or has received, this notification.',
 Subject:'Subject line of the notification email.',
 Attempts:'Number of email delivery attempts. Failed messages retry up to five attempts.',
 File:'Original name of the file selected for import.',
 Company:'Company that owns this record or uploaded file.',
 Contents:'Type of uploaded data: raw bank entries, categorized transactions or chart of accounts.',
 'Bank account':'Registered account that owns the uploaded transactions. Confirm this matches the file.',
 Account:'Bank account number or suffix associated with these entries.',
 Transactions:'Number of imported transaction observations for this company and account.',
 From:'Earliest source transaction date in this file coverage.',
 ToDate:'Latest source transaction date in this file coverage.',
 'Account used by the first company':'Due from/to account label used by the first company. Saving this label does not post a QBO entry.',
 'Account used by the second company':'Due from/to account label used by the second company. Saving this label does not post a QBO entry.',
 Field:'Name of the field that changed.',
 Before:'Value recorded before the change.',
 After:'Value recorded after the change.',
 Notification:'Subject of the alert addressed to your profile email. Open it to read the full message.',
 };
export function columnHelp(table,column){
 if(table==='Transfers'){
  const descriptions={From:'Company and bank account the money left. Not found means the withdrawal has not been identified.',To:'Company and bank account that received the money. Not found means the deposit has not been identified.',Amount:'Absolute transfer amount in the source bank currency. This is shown once, rather than adding both bank entries.',Select:'Select an identified pair for bulk approval in Transfer Desk. Suggested and missing pairs must be reviewed individually.',Type:'Own accounts means two banks of the same company; Between companies means banks belonging to different companies.',Actions:'Open the transfer drawer to compare both bank entries, record a decision, add a note and view history.'};
  if(descriptions[column])return descriptions[column];
 }
 if(column==='Status'){
  if(table==='Transfers')return 'Ready for approval means a matching pair was found and still needs approval. Approved; QBO match pending means the review is saved locally. Accounting entry recorded in QBO requires verified QuickBooks receipts. Already recorded in QuickBooks is an existing entry, not a new posting. Posting needs attention means an unfinished operation requires review.';
  if(table==='Team')return 'Active members can sign in; Paused members cannot sign in.';
  if(table==='Notifications')return 'Unread means you have not opened this alert. Opening it saves a read receipt for your account.';
  if(table==='Email deliveries')return 'Delivery state: waiting for configuration, pending, sending, sent or failed. This is separate from whether an in-app alert was read.';
 }
 if(column==='Companies'&&table==='Intercompany accounts')return 'Pair of companies whose Due from/to account labels are being configured.';
 if(column==='To'&&table==='Table')return columns.ToDate;
 return columns[column]||`Information recorded in the ${column.toLowerCase()} column of ${table.toLowerCase()}.`;
}
const actions={
 Dashboard:'See the latest completed matching run, pending reviews and bank account priorities for the header company.',
 'Review transaction':'Open this source entry and its candidate matches to record your review.',
 'My profile':'Manage your name, notification email, time zone and personal display settings.',
 'Companies & banks':'Manage customers, companies and the bank accounts owned by each company.',
 'Team access':'Manage local sign-ins, roles, customer access and company responsibilities.',
 'Intercompany accounts':'Set Due from/to account labels for each company pair. This does not change bank matching.',
 'Matching preferences':'Set review highlighting and posting preferences. Core matching checks stay on.',
 Notifications:'Read your alerts or configure notification rules and personal preferences.',
 'Audit history':'Inspect recorded changes, including who acted and before and after values.',
 'Request logs':'Developer-only view of API requests, status codes and processing time.',
 Interbank:'Review transfers between bank accounts owned by the same company.',
 Intercompany:'Review transfers between bank accounts owned by different companies.',

 Edit:'Open this record for editing. Saving records who changed it and when.',
 'Add company':'Create a company under the selected customer and record its accounting details.',
 'Add customer':'Create a customer workspace for its companies and bank accounts.',
 'Add bank account':'Register a bank account owned by the selected company.',
 'Add team member':'Create a local sign-in and set the member’s role and company responsibilities. No email invitation is sent.',
 'Edit details':'Update this member’s name, email and responsibility settings.',
 'Change role':'Change workspace permissions. Affected sessions are ended; the final active Manager or Developer cannot be removed.',
 'Change status':'Change whether this record is active. A reason is required and the change is logged.',
 'Edit company':'Update the company details and recorded tool connections.',
 'Edit account':'Update this bank account’s details. Its company ownership stays recorded.',
 'Create notification':'Choose an event, recipients and condition for an alert. Matching alerts appear in recipients’ inboxes and queue an email.',
 'Edit rule':'Change the event, condition or recipients for this notification rule.',
 'Preview HTML email':'Preview the email using sample event data. Enter a rule name, recipients and subject first. No email is sent.',
 Preview:'View the stored email body. This does not send another email.',
 Retry:'Queue another delivery attempt for this email.',
 'Save notification':'Save the event rule. Future matching events can queue alerts.',
 'Save alert preferences':'Save your personal alert preferences. Scheduled summaries are not sending yet.',
 'Save changes':'Save the changes made in this settings section.',
 Save:'Save this form. Changes are recorded in the activity log.',
 Cancel:'Close this form without saving the current edits.',
 Discard:'Restore the last saved settings and discard your edits.',
 Refresh:'Reload the latest records from the service.',
 'Reset table':'Clear search, column filters and sorting for this table.',
 Reset:'Clear the filters in this section.',
 Previous:'Show the previous page of table rows.',
 Next:'Show the next page of table rows.',
 'Find transfers':'Validate these files and run interbank matching first, then intercompany matching. No entries are posted to QBO.',
 'Download Excel':'Download the current transaction review results as an Excel workbook.',
 'View change':'Open the recorded before and after values for this change.',
 'View notification':'Open this alert and mark it read for your account.',
 'Mark reviewed':'Record your acceptance of this candidate. Requires review permissions and a counterpart entry. This does not post to QBO.',
 'Keep for review':'Save this transaction for further investigation, together with your note.',
 'Reject candidate':'Record that this candidate is unsuitable. This does not delete the source transaction.',
 'Sign out':'End your current application session.',
 'Expand all':'Show the details of all bank cards in this company.',
 'Collapse all':'Hide the details of all bank cards in this company.',
 'Edit profile email':'Open My profile to update the email used for your notification inbox.',
 'Import bank files':'Upload bank transactions and supporting files for matching.',
 Transfers:'Review interbank and intercompany transfer matches and suggestions.',
 'Activity log':'View who changed records, when, and the saved before and after values.',
 Settings:'Manage your profile and workspace configuration, subject to your role.',
 Pause:'Pause this member or rule. Existing history is retained.',
 Resume:'Allow this paused member or rule to become active again.',
 Show:'Reveal the stored bank account number. This action is audited.',
 Hide:'Mask the account number on screen again.',
 };
export const fieldHelp={
 'Fetch start date':'First transaction date to include in the QBO read. This filters TxnDate, not creation time. Example: November 1 includes recorded transactions dated November 1.',
 'Fetch end date':'Last transaction date to include, inclusive. Use up to 93 calendar days per fetch. Example: November 1 through November 30 includes the full month.',
 'Local bank account':'Select the registered bank corresponding to this QBO Account ID. QBO chart-of-accounts numbers are not guaranteed bank account numbers. Verify the company, currency and bank identity before saving.',
 'Bank account for upload':'Select the source bank that owns the raw transactions before adding a file. Account numbers in descriptions may refer to the counterpart bank. Only one file per bank is allowed in this check.',

 'Manual matching benchmark (seconds)':'Your measured or assumed time to complete one source transaction match manually. It is a benchmark, not an automatically recorded staff time. Example: 120 seconds.',
 'Review benchmark with the tool (seconds)':'Your estimate of human review time for a tool match accepted unchanged. It is included in assisted time and deducted from savings. Example: 20 seconds.',

 'Start posting date':'First transaction date allowed for this company, inclusive. Set an end date too. Closed periods require a Manager permission before matching or approval.',
 'End posting date':'Last allowed transaction date, inclusive. After this date the algorithm is locked until a Manager grants a reasoned permission lasting 10 Monday-Friday business days.',
 'Reason for period permission':'Explain why this company period needs an exception. The Manager, reason and 10-business-day expiry are recorded in the audit history.',
 'Action when triggered':'Choose whether a rule shows a warning, requires an explanation, requires Manager approval, or blocks approval completely.',
 'Apply exception when':'Apply a rule to every transfer, only amounts above or below a threshold, or descriptions containing particular text.',
 'Transfer direction':'Check only the selected sending-to-receiving direction, or check transfers in both directions.',
 'Exception amount threshold':'Compare the absolute source amount with this threshold. Source units are used; no currency conversion is applied.',
 'Description text to check':'Case-insensitive text to find in either side of the candidate bank transfer. Example: loan repayment.',
 'Notification folder':'Inbox contains active notices. Archived contains notices removed from the inbox. Both show only the current and previous calendar month.',
 'Read status':'Show all, read or unread notifications within the selected folder and two-month portal window.',

 'In-house manager':'Person in your accounting team responsible for managing this company. Existing Company manager values are retained here.',
 'Out-of-house manager':'External manager or outsourced provider responsible for this company, when applicable.',
 'Customer-side handler':'Company contact on the customer side who supplies information and handles accounting queries.',
 'Monthly average transactions':'Raw entries from the latest completed import snapshot containing this bank, divided by calendar months between its first and last raw entry. Includes empty intervening and partial months. Reruns are not added together.',
 'Sending bank':'The bank whose money-out entry is the source of the restricted transfer. The reverse direction is a separate rule.',
 'Receiving bank':'The bank whose money-in entry receives the restricted transfer. Both banks must belong to the same customer.',
 'Exception status':'Active rules flag transactions immediately, including previously imported results. Paused rules do not flag current views.',
 'Exception name':'A short explanation of the bank pair restriction. A permanent unique EXC code is assigned when saved.',

 'Description / notes':'Optional context saved with this record. Explain its purpose, responsibilities and accounting instructions. You can write 50 words or more, up to 5,000 characters.',
 'Matching run':'Completed matching snapshot to analyse. Latest is selected by default; choose a previous run to inspect earlier imports and its saved reviews.',
 'Transaction month':'Filter all dashboard KPIs, charts and the priority queue by source bank transaction month. This does not change the source files.',
 'Company name':'Full company name used in the registry and source-file ownership checks.',
 'Customer name':'Name of the customer whose companies you manage in this workspace.',
 'Company type':'Legal or operating type of the company, for example LLC or corporation.',
 'Company manager':'Person responsible for overseeing this company.',
 'Handled by / accountant':'Accountant or team responsible for day-to-day company records.',
 'One-line description':'Short explanation of what this company does.',
 'Legal name':'Registered legal name of the company.',
 'Permanent company code':'Unique stable code used to connect source files and matching results to this company.',
 'Aliases (comma separated)':'Other names used for this company in source files. Separate names with commas.',
 'Account name':'Name used to identify this bank account in your records.',
 'Bank name':'Name of the financial institution that holds this account.',
 Currency:'Enter a code or supported symbol. $ means USD; use CAD or AUD for other dollar currencies. Symbols are saved as standard currency codes. This does not convert amounts.',
 'Fetching method':'Recorded data source for this account. Selecting API or bank feed does not connect a live service.',
 'Recorded connection status':'Recorded state of the connection. This does not verify or start a live bank feed.',
 'Account status':'Active accounts can be used for new imports. Inactive or closed accounts retain their existing history.',
 Reason:'Explain why this status is changing. The explanation is saved in the activity log.',

 Role:columns.Role,
 Companies:columns.Companies,
 Customer:'Choose the customer whose companies and bank accounts you want to work with.',
 Company:'Choose the company to review or manage. Bank ownership is checked against the selected company.',
 Event:'Event that can trigger this notification rule, such as a sign-in, completed match run or transaction review.',
 Measure:'Value checked when the event occurs. Choose Every matching event to alert without a numeric threshold.',
 Threshold:'Value compared with the event measure. A matching condition queues the alert.',
 'Posting allowance':columns['Posting limit'],

 Email:'Contact email used for in-app alerts addressed to this account.',
 'Rule name':'Name used to identify this notification rule.',
 'Email recipients':'Email addresses that should receive the alert. Separate multiple addresses with commas.',
 'Email subject':'Email subject template. You can use {rule}, {company} and {event}.',
 'Second approval amount':'Saved amount at which a future posting would need another approval. QBO execution also enforces independent approval and server write guards.',
 'Full bank account number (optional)':'Stored encrypted and masked in the app. The last four digits must agree with the registered suffix.',
 'Last four digits':'Bank account suffix used to identify ownership and interpret account references in transaction descriptions.',
 'Short name / pseudoname':'Short display name used around the app instead of the full name.',
 'Highlight evidence scores at or above':'Choose the evidence score highlighted for review. This does not change the amount, date or account matching checks.',
 'Other valid candidates stay as':'Ambiguous candidates remain suggestions for a person to review.',
 'Initial password':'Set the initial local sign-in password; use at least 12 characters and share it securely.',
 Password:'Enter your local application sign-in password.',
 Username:'Unique name used to sign in to this application.',
 };
export function controlHelp(element){
 if(element.matches('input,textarea'))return '';
 if(element.hasAttribute('data-tooltip'))return element.getAttribute('data-tooltip');
 if(element.closest('.custom-select-popup,[role=listbox],.custom-date-popup,[role=tooltip]'))return '';
 const label=element.getAttribute('aria-label')||element.textContent?.trim().replace(/\s+/g,' ')||'';
 if(element.classList.contains('info-button'))return '';
 if(element.getAttribute('role')==='combobox'||element.getAttribute('role')==='tab'||element.closest('.settings-tabs'))return '';
 if(element.classList.contains('metric'))return 'Filter the review table to this group of transactions. The number shows how many transfers are in the group.';
 if(element.classList.contains('table-sort'))return 'Sort this column. Select again to reverse the order.';
 if(element.getAttribute('role')==='switch')return element.closest('.setting-toggle')?.querySelector('small')?.textContent||`Turn ${label.toLowerCase()} on or off.`;
 if(element.matches('input,textarea')||element.getAttribute('role')==='combobox'){
  const field=element.closest('label')?.firstChild?.textContent?.trim()||label;
  if(fieldHelp[field])return fieldHelp[field];
  if(label.startsWith('Search'))return 'Search the visible records using words, account details or amounts.';
  if(label.startsWith('Filter column'))return 'Choose the table column to filter.';
  if(label.startsWith('Filter value'))return 'Choose or enter a value for the selected column.';
  if(element.getAttribute('role')==='combobox')return `Choose ${field.toLowerCase()||'an option'} from this list.`;
  if(element.readOnly)return 'This value is read-only in the current form.';
  return field?`Enter ${field.toLowerCase()}.`:'';
 }
 if(element.disabled&&label==='Download Excel')return 'Excel download becomes available after a matching run completes.';
 if(label.startsWith('Notifications,'))return 'Open your notification inbox. The count shows alerts you have not read.';
 if(label.startsWith('Close'))return 'Close this popup and return to the page.';
 if(label.startsWith('Review'))return 'Compare the source transaction with its candidate bank entries and record a review.';
 return actions[label]|| (label?'Select '+label.replace(/[\u2191\u2193\u2195\u2304\u203a]/g,'').trim()+'.':'');
}

export function selectHelp(label){return fieldHelp[label]|| (label.startsWith('Filter column')?'Choose which table column to filter.':label.startsWith('Filter value')?'Choose a value for the selected column.':'Choose '+label.toLowerCase()+' from the available options.');}
export function tabHelp(label){return actions[label]||'Open '+label+'.';}
