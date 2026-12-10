# Changelog

## Unreleased ? guarded QBO accounting execution

Approved transfers can now create, link or correct supported QBO ledger entries after a saved accounting preview. Durable request identities, source-reference aliases, verified receipts and independent intercompany recovery prevent duplicate posting. The React drawer, dashboard, register and exports distinguish local approvals, existing accounting, verified posting and recovery. Migration 0015 is additive; writes remain disabled by default. Live sandbox acceptance remains a deployment requirement.

## Version 2.0.0 | 10 December 2026 - Thu

This update improves personal profile management, transfer review, customer settings and overall usability.

**1. Personal profile settings**

Access personal profile settings directly from the profile icon. Manage personal details and password settings with appropriate access controls.

**2. Team access improvements**

Simplified team management with organized user actions and role management. Company responsibility options now display companies associated with the selected customer.

**3. Transfer confidence categories**

Transfer suggestions are organized into three confidence categories: Ready for Approval, Needs Review and Manual Action Needed, with clear matching percentage descriptions.

**4. Transfer dashboard improvements**

Reorganized KPI cards for approvals, pending postings, posted transactions, review requirements, held transactions and manual actions.

**5. Customer, company and bank management**

Improved customer-wise organization of companies and bank accounts, with better handling of inactive customers.

**6. Field validation and password controls**

Added mandatory field indicators, clearer validation messages and persistent password requirement guidance during user creation.

**7. Everyday usability**

Improved calendar dropdown visibility, settings navigation, field descriptions and overall interface consistency.

## Version 1.0.0 | 18 November 2026 - Wed

Your first complete workspace for importing bank transactions, finding transfers and recording accountant reviews across companies.

### 1. Companies and banks

Manage customers, companies and bank accounts in one place. Keep contacts, responsibilities and account details organized, with controls to pause accounts and set transfer exceptions.

### 2. Bank file imports

Upload an Excel or CSV transaction file for each selected bank. Check file details, transaction counts and upload warnings before matching, with sample templates available for guidance.

### 3. Transfer matching

Find transfers within a company and between companies using amounts, dates and account numbers in descriptions. Clear bank-reference matches receive priority. Repeated transfers can be reconciled as a balanced group, with every entry shown and no invented individual links. Earlier statement months remain available when newer files are added.

### 4. Accountant review

View both sides of a transfer and preview the accounting entry. Edit proposed descriptions with the AV_ prefix while bank details and amounts stay unchanged. See matched, failed and not-applicable checks, with a count of applicable checks passed. Review stronger and limited-evidence suggestions separately, mark entries for manual processing or hold them for follow-up. Compare similar past transactions for context. Balanced groups are reviewed together. Record your decision and notes, then download the results in Excel. Company date restrictions and Manager permissions help control reviews.

### 5. Dashboard insights

See processed transactions, existing mappings, approvals unchanged, approvals with human input, suggestions and accountant-held work as separate counts. Compare bank activity by month and estimated time saved.

### 6. Team access and activity

Give team members appropriate access, manage their accounts and passwords, and see who changed records or reviewed transfers and when.

### 7. Notifications

Receive alerts for the events you choose. Read messages from the notification bell or Notifications page, move between them and archive those you have finished with. Email alerts are available when configured.

### 8. QuickBooks connection

Connect an authorized QuickBooks company to retrieve supported recorded transactions after setup. **Posting to QuickBooks and automatic collection of pending bank-feed items are not available in this version.**

### 9. Everyday usability

Search and filter tables, navigate with the keyboard and find explanations beside fields. Dates include the weekday, times use AM/PM, and How this works provides guidance whenever you need it.
