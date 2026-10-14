# QBO Intercompany Bank-Feed Automation

## Complete Project Discussion, Requirements, Decisions and Sprint 1 Handover

**Document date:** 14 October 2026\
**Project status:** Sprint 1 starter backend delivered; local execution
and real-QBO validation not yet confirmed\
**Purpose:** Preserve the business problem, user's requirements, options
considered, decisions, architecture, data contracts, implementation
steps, risks and next actions in one handover document.

------------------------------------------------------------------------

## 1. What I originally wanted

I manage **multiple legal companies in QuickBooks Online (QBO)**. Each
company has **multiple bank accounts**. Some payments are made **between
bank accounts owned by different companies**.

The accountants already use **QBO bank rules** for some transactions,
including ordinary transactions and transfers within the same company.
The difficult case is **cross-company / intercompany transfers**.

When Company A sends money to Company B:

1.  A withdrawal appears in a bank feed in Company A.
2.  A corresponding deposit appears in a bank feed in Company B.
3.  Accountants need to find the two sides, verify that they belong
    together, determine the correct accounting treatment, and categorize
    or match the bank-feed items.
4.  This means navigating between separate QBO company files, sometimes
    across many bank accounts, and manually checking transactions.
5.  The QBO workflow does not provide the convenient consolidated view I
    want for this purpose; accountants lose time switching contexts and
    checking both sides.

**My desired result:** A centralized automation similar in philosophy to
the earlier Hannah accounting automation: gather transaction data,
recognize relationships, suggest the right treatment, reduce manual
checking, and eventually process approved items in QBO.

> Important distinction: the project is not merely a browser bot that
> clicks transactions. It is an **intercompany identification, matching,
> review, categorization and reconciliation system**.

## 2. Confirmed business facts and choices

  -----------------------------------------------------------------------
  Topic                               Confirmed decision / information
  ----------------------------------- -----------------------------------
  Accounting product                  QuickBooks Online **Plus or
                                      Advanced**

  Total companies                     **2--5**

  Initial pilot                       **Two companies**, temporarily
                                      called Company A and Company B

  Bank accounts per pilot company     **4 or more each**

  QBO access                          **One QBO login has access to both
                                      companies**

  Where transfers appear              **Both sides appear in their
                                      respective QBO bank feeds**

  Current accountant action           **Manually categorize bank-feed
                                      transactions**

  Existing rules                      Bank rules already exist for some
                                      bank transactions; cross-company
                                      work still needs verification

  Primary workstation                 Windows; instructions should use
                                      **Command Prompt (CMD)**

  Pilot safety                        **Read-only first**, no unattended
                                      posting

  First data source                   **CSV imports** for a repeatable
                                      pilot

  First backend                       **Python + FastAPI**

  First database                      **SQLite**, with PostgreSQL planned
                                      for multi-user operation

  Planned interface                   React review dashboard

  Planned connector strategy          Hybrid-ready: CSV first, evaluate
                                      read-only Playwright, optionally
                                      add QBO API for supported ledger
                                      operations
  -----------------------------------------------------------------------

The exact legal names, QBO company identifiers, bank list, ledger
account names, and actual transaction files have **not** been supplied
or verified yet.

## 3. Illustrative accounting example

Assume Company A sends **\$5,000** from Chase to Company B's Wells Fargo
account.

  -----------------------------------------------------------------------
  Item                    Company A               Company B
  ----------------------- ----------------------- -----------------------
  Bank-feed direction     -\$5,000 withdrawal     +\$5,000 deposit

  Possible date           12 October              13 October

  Bank-feed status        For review              For review

  Possible economic       Intercompany advance    Intercompany advance
  substance                                       
  -----------------------------------------------------------------------

If it is **an intercompany advance**, proposed bookkeeping is:

  Entity      Debit                        Credit
  ----------- ---------------------------- --------------------------
  Company A   Due from Company B \$5,000   Chase Bank \$5,000
  Company B   Wells Fargo Bank \$5,000     Due to Company A \$5,000

**Not every cross-company payment is an advance.** It might instead be a
reimbursement, settlement of an existing intercompany balance, capital
contribution, loan repayment, expense allocation or another type. The
system must not automatically assume the Due To / Due From treatment
without approved mapping and transaction-purpose rules.

**Bank-feed matching versus categorizing:** If the relevant accounting
record already exists, the correct QBO action may be to *match* the
bank-feed item to it; if it does not exist, *categorizing* may create
the accounting transaction. We must prevent duplicate bookkeeping.

## 4. What the finished system should do

1.  **Company registry:** know all legal entities and their QBO company
    contexts.
2.  **Bank ownership mapping:** know which bank accounts belong to which
    entity, without requiring full account numbers.
3.  **Centralized data collection:** read or import uncategorized
    bank-feed transactions from multiple companies.
4.  **Cross-company matching:** detect opposite-direction, same-amount
    transfers across different legal entities, allowing reasonable
    posting-date differences.
5.  **Confidence and explanation:** explain why two items look related;
    avoid falsely pairing common round-number payments.
6.  **Transaction-purpose classification:** suggest the appropriate
    intercompany account mapping, subject to accountant confirmation.
7.  **Single accountant dashboard:** see both sides, filters, source
    details, confidence, exceptions, comments, and approval actions.
8.  **Controlled QBO processing:** after validation, process approved
    entries or bank-feed actions through supported means, with
    per-company verification.
9.  **Two-sided reconciliation:** confirm the transfer and the resulting
    Due To / Due From balances agree.
10. **Auditability:** preserve who imported, changed, approved, posted
    or rejected each item; never silently overwrite or delete the
    history.
11. **Exception handling:** unmatched items, duplicate candidates, wrong
    company, closed periods, already-posted items, fees and
    foreign-currency differences.
12. **Scalability:** pilot with two companies and later add the
    remaining companies without rebuilding the core.

## 5. Integration approaches discussed

  -----------------------------------------------------------------------
  Approach          Benefits          Limitations       Decision
  ----------------- ----------------- ----------------- -----------------
  **Playwright      Can interact with Sensitive to UI   Evaluate as
  browser           QBO's visible     changes, MFA,     **read-only
  automation**      bank-feed         session           connector** after
                    workflow without  expiration,       CSV baseline
                    developing an API active-company    
                    integration       mistakes and      
                                      browser state     

  **QBO API**       Structured access Public accounting Optional later
                    to supported      APIs do **not**   component for
                    accounting        expose the full   supported ledger
                    records,          pending bank-feed operations
                    reporting and     review workflow   
                    posting           as equivalent     
                    operations; more  endpoints; OAuth  
                    maintainable than setup per company 
                    screen scraping                     
                    for supported                       
                    actions                             

  **CSV / Excel**   Quick, safe,      Exports are       **Chosen for
                    repeatable,       manual; formats   Sprint 1**
                    testable; no live may differ; no    
                    QBO connection    direct bank-feed  
                    needed            posting           

  **Hybrid**        Combines          More moving parts **Target
                    structured ledger and maintenance   architecture**
                    access with                         after validation
                    browser or export                   
                    access to pending                   
                    bank-feed items                     
  -----------------------------------------------------------------------

We also discussed evaluating native Intuit multi-entity functionality
where available. However, **the confirmed product is QBO Plus /
Advanced**, not Intuit Enterprise Suite; native Enterprise Suite
functionality should not be assumed to apply.

**Key technical caution:** One login may access multiple QBO companies,
but each is a separate company context. Any future automation must
positively verify the active company and bank before taking action.

## 6. Selected architecture

``` text
QBO Company A (4+ banks)      QBO Company B (4+ banks)
            \                         /
             \                       /
       CSV exports / read-only browser collection
                        |
                Import and normalization
                        |
             Central database (SQLite pilot)
                        |
          Intercompany candidate matching
                        |
          Duplicate and exception validation
                        |
              Accountant review dashboard
                        |
            Approval and audit trail
                        |
     Controlled QBO processing (future sprint)
                        |
          Both-company reconciliation
```

**Technology choices**

-   **Backend:** Python + FastAPI.
-   **Database:** SQLite for a single-machine pilot; PostgreSQL before
    multi-user production.
-   **Frontend (planned):** React.
-   **Browser connector (planned):** Playwright, initially read-only.
-   **QBO API (optional):** OAuth-based connection for supported records
    and operations.
-   **Operating system:** Windows.
-   **Deployment initially:** localhost only.

The central matching engine should not depend on QBO's webpage
structure; browser code should be an interchangeable data connector.

## 7. Matching logic and safeguards

### Basic candidate requirements

-   Different legal companies.
-   One negative bank transaction and one positive bank transaction.
-   Same currency and matching absolute amount for the initial
    one-to-one pilot.
-   Transaction dates within a configurable window, initially around
    **0--3 days**.
-   Both bank accounts mapped to their verified owning companies.
-   No previously confirmed conflicting match or duplicate posted
    record.

### Stronger evidence

-   Bank reference / ACH trace ID.
-   Descriptions indicating known counterparties.
-   Known bank-account relationships.
-   Uniqueness of candidate amount/date within the window.
-   Historical validated transfer patterns.

### Exceptions

-   Two or more possible counterparts.
-   Missing counterpart or one side not yet in the feed.
-   One side already categorized or matched.
-   Fees, currency conversion or split transfers.
-   Transfers spanning accounting periods.
-   Ambiguous or unknown transaction purpose.
-   Closed books or restricted posting permissions.

A confidence score is only a **prioritization aid**. We discussed an
illustrative **90% high-confidence threshold**, but it is **not a
validated accuracy metric**. Even high-confidence matches require
mandatory safety checks and accountant approval during the pilot.

### Critical controls

-   No automatic posting during initial development.
-   Idempotent imports and processing.
-   Never create a duplicate accounting entry because the bank-feed item
    is already represented in the ledger.
-   Every candidate pairing must be reversible or rejectable before
    posting.
-   If one side posts and the other fails, flag a **partial failure**
    and reconcile explicitly; do not report the pair as completed.
-   Record every approval, rejection, mapping change and processing
    attempt.

## 8. Sprint roadmap discussed

  -----------------------------------------------------------------------
  Sprint                  Scope                   Output
  ----------------------- ----------------------- -----------------------
  **Sprint 1 ---          Company registry, bank  Executable read-only
  Foundation**            mappings, ledger        FastAPI prototype
                          mappings, import        
                          batches, CSV            
                          validation, database,   
                          API, audit log          

  **Sprint 2 ---          Candidate generation,   Tested intercompany
  Matching**              matching scores,        matching engine
                          ambiguity handling,     
                          duplicate protection    

  **Sprint 3 ---          Company/bank filters,   React review
  Accountant dashboard**  side-by-side review,    application
                          approvals, comments,    
                          exceptions, exports     

  **Sprint 4 --- QBO      Read-only Playwright    Validated QBO
  connector feasibility** testing, QBO context    integration path
                          verification,           
                          comparison with         
                          exports, posting design 

  **Later controlled      Approved posting,       Production-oriented
  rollout**               two-sided               automation
                          reconciliation,         
                          monitoring,             
                          permissions, recovery   
                          and multi-company       
                          expansion               
  -----------------------------------------------------------------------

**Sprint 1 is the current stage.** Sprint 2 onward is planned, not
delivered.

## 9. Sprint 1 database schema

The starter implementation uses these conceptual entities:

  -------------------------------------------------------------------------
  Table                     Main purpose            Important fields /
                                                    considerations
  ------------------------- ----------------------- -----------------------
  `companies`               Register each legal     Unique company code,
                            entity                  name, optional QBO
                                                    identifier

  `bank_accounts`           Register banks and      Company code, unique
                            ownership               bank code, bank name,
                                                    nickname, masked
                                                    account number,
                                                    currency

  `intercompany_mappings`   Define expected ledger  Sending company,
                            relationships           receiving company, Due
                                                    From account, Due To
                                                    account; names
                                                    provisional

  `bank_transactions`       Preserve normalized     Company, bank,
                            bank-feed data          transaction date,
                                                    signed amount,
                                                    currency, description,
                                                    source ID/reference,
                                                    duplicate identity

  `import_batches`          Trace each upload       File/batch metadata,
                                                    import outcome and
                                                    counts

  `audit_logs`              Preserve application    Event, timestamp and
                            events                  relevant object/actor
                                                    metadata
  -------------------------------------------------------------------------

Production enhancements will need explicit user roles, approval records,
immutable audit controls, source snapshots, posting attempts, pairing
tables, QBO transaction IDs, and stronger multi-user permissions.

### Mapping examples --- illustrative only

  --------------------------------------------------------------------------
  Company     Bank code   Bank name   Nickname    Masked account Currency
  ----------- ----------- ----------- ----------- -------------- -----------
  A           A_CHASE     Chase       Operating   \*\*\*\*1234   USD

  B           B_WELLS     Wells Fargo Operating   \*\*\*\*5678   USD
  --------------------------------------------------------------------------

Actual bank names, codes and account identifiers still need to be
provided. With **4+ banks in each company**, we must register all bank
accounts before expecting complete matching coverage.

## 10. Sprint 1 CSV contract

**Required columns**

  -----------------------------------------------------------------------
  Column                  Meaning                 Example
  ----------------------- ----------------------- -----------------------
  `company_code`          Registered company      `A`

  `bank_code`             Registered bank         `A_CHASE`

  `transaction_date`      Date, ISO format        `2026-10-12`

  `amount`                Signed number:          `-5000.00`
                          withdrawal negative,    
                          deposit positive        

  `description`           Original bank           `ACH TRANSFER`
                          description             

  `currency`              ISO currency            `USD`
  -----------------------------------------------------------------------

**Optional columns**

  -----------------------------------------------------------------------
  Column                              Meaning
  ----------------------------------- -----------------------------------
  `source_id`                         Stable bank/source transaction ID;
                                      strongly recommended

  `bank_reference`                    ACH trace/reference or other bank
                                      reference
  -----------------------------------------------------------------------

Example:

``` csv
company_code,bank_code,transaction_date,amount,description,currency,source_id,bank_reference
A,A_CHASE,2026-10-12,-5000.00,ACH TRANSFER,USD,A-1001,TRACE-01
B,B_WELLS,2026-10-13,5000.00,INCOMING ACH,USD,B-2001,TRACE-01
```

**Import rules:** validate registered companies and banks, dates, signed
amounts and currency; reject malformed files atomically; skip recognized
duplicates; retain batch and audit information.

**Known duplicate limitation:** If a file lacks stable source IDs, a
fingerprint based on bank/date/amount/description/reference can
mistakenly treat two genuine identical payments as duplicates. We must
test and improve this before production use.

## 11. Sprint 1 starter project and executable module

The prior Sprint 1 delivery included a ZIP named:

`QBO_Intercompany_Sprint1.zip`

The package was described as containing a Python/FastAPI application,
SQLite setup, CSV importer, requirements, sample transactions and
README.

The starter exposes these endpoints:

  Method   Endpoint          Purpose
  -------- ----------------- -----------------------------------------
  POST     `/companies`      Register a company
  POST     `/banks`          Register a bank account
  POST     `/mappings`       Register an intercompany ledger mapping
  POST     `/imports/csv`    Upload a CSV
  GET      `/transactions`   Inspect imported transactions

### Windows setup (Command Prompt)

Extract the package into `C:\QBO_Intercompany`, then:

``` cmd
cd C:\QBO_Intercompany
py -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8050
```

Open:

`http://127.0.0.1:8050/docs`

The intended first test sequence:

1.  Register Company A and Company B.
2.  Register at least one bank per company, then all remaining pilot
    banks.
3.  Configure the provisional A-to-B ledger mapping.
4.  Upload the sample CSV.
5.  Call `/transactions` to confirm the imported data.
6.  Repeat the upload and verify duplicates are not added.

**Current verification status:** A starter package was delivered and
Python syntax compilation was reported as passing. The conversation does
**not** establish that the app has run successfully on the user's
Windows machine or that any real QBO data has been imported. Treat all
live integration and matching capabilities as unimplemented until
tested.

### Example setup payloads

Register Company A:

``` json
{"code":"A","name":"Company A"}
```

Register Company B:

``` json
{"code":"B","name":"Company B"}
```

Register a bank:

``` json
{
  "company_code":"A",
  "code":"A_CHASE",
  "bank_name":"Chase",
  "nickname":"Operating",
  "masked_number":"****1234",
  "currency":"USD"
}
```

Provisional mapping:

``` json
{
  "from_company_code":"A",
  "to_company_code":"B",
  "due_from_account":"Due from B",
  "due_to_account":"Due to A"
}
```

## 12. Security, limitations and operational rules

-   The starter API has **no user authentication**. Keep it bound to
    `127.0.0.1`; **do not expose it to the LAN or internet**.
-   No QBO credentials are required for Sprint 1.
-   Do not store QBO passwords or full bank account numbers in the pilot
    database.
-   Do not commit real bank CSV files, OAuth tokens or confidential
    accounting information to source control.
-   The starter does **not** connect to QBO, access live bank feeds,
    categorize transactions, match transfers, or post journal entries.
-   The pilot does **not** implement cross-currency matching or FX
    accounting.
-   Application-level append-only audit events are a start; production
    needs access controls, database protections, backups and retention
    policies.
-   A browser connector must validate the active QBO company and bank on
    every run and handle MFA/session expiration without bypassing
    security.
-   Accountant approval and ledger policy are required before any live
    posting.

## 13. Acceptance criteria and measurements

  -----------------------------------------------------------------------
  Measure                             Initial expectation
  ----------------------------------- -----------------------------------
  Import completeness                 100% of valid supplied rows, with
                                      errors explained

  Duplicate bookkeeping entries       Zero
  created                             

  False auto-approved matches         Zero observed during pilot
                                      validation; not a guarantee

  Approval history                    Complete trace for all
                                      approvals/rejections

  Unmatched items                     Visible and reviewable

  Failed processing                   Explicit exception and
                                      retry/recovery status

  Live posting                        Disabled until a separate approval
                                      and test

  Business outcome                    Fewer company switches and less
                                      accountant review time
  -----------------------------------------------------------------------

We should measure matching precision, matching coverage, review minutes
per transaction, ambiguous cases, and reconciliation differences using
accountant-labeled historical data.

## 14. What is decided vs. still open

### Decided

-   Build a centralized intercompany automation system.
-   Start with **two** of the **2--5** QBO Plus/Advanced companies.
-   Support **4+ bank accounts per company**.
-   Accountants currently manually categorize both sides in QBO bank
    feeds.
-   One QBO login can access both pilot companies.
-   Start with CSV + FastAPI + SQLite in read-only mode.
-   Keep matching and approval separate from posting.
-   Develop on Windows, with CMD-based steps.

### Still open

-   Actual company names, QBO IDs and complete bank-account registry.
-   Actual chart-of-accounts mappings and transfer-purpose rules.
-   Whether the accountants' exported data includes stable source IDs.
-   Availability and format of bank-feed exports for every bank.
-   Volume of transactions per month and expected processing frequency.
-   Required accountant roles, approval limits and access permissions.
-   Whether API integration is authorized, and for which companies.
-   Browser connector feasibility for the current QBO interface.
-   Handling of split payments, FX, fees, reversals and
    accounting-period restrictions.
-   Whether a central dashboard must be accessible to multiple users on
    the LAN.
-   Whether the delivered Sprint 1 ZIP has been installed and tested.

## 15. Immediate next actions --- finish Sprint 1

1.  **Install and run** the delivered FastAPI project on Windows.
2.  **Confirm `/docs` loads** and the app starts without errors.
3.  **Register Company A and B** using placeholders initially.
4.  **Build the complete bank registry** for all 4+ accounts per
    company.
5.  **Confirm Due To / Due From mappings** with the accountant.
6.  **Test the sample CSV import**, duplicate behavior and transaction
    retrieval.
7.  **Obtain 60 days of real transaction exports** from both companies,
    sanitized where needed.
8.  **Validate actual CSV field names** and adjust the importer without
    losing source information.
9.  **Record a Sprint 1 test report**: passed/failed tests, limitations
    and unresolved issues.
10. **Only then begin Sprint 2** with accountant-reviewed transaction
    pairs as ground truth.

## 16. End-state vision

The final experience should be:

**One dashboard → view all relevant bank-feed transactions → identify
intercompany pairs → confirm transaction purpose → approve both sides →
process safely in QBO → verify both companies → reconcile intercompany
balances.**

The system should reduce routine company switching and manual searching
while preserving accountant judgment, accuracy, controls and a complete
audit trail.

------------------------------------------------------------------------

*This is a discussion and implementation handover through Sprint 1, not
a claim that the complete QBO automation has been built.*
