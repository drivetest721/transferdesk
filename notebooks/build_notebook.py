"""Build a self-contained notebook: workflow_cells.py is embedded, never imported at runtime."""
from pathlib import Path
import re
import nbformat as nbf

HERE=Path(__file__).parent
intro=r'''# Interbank and intercompany matching — complete workflow

This notebook accepts raw transaction exports, reviews **one focus company**, checks **interbank first**, then searches for **intercompany** counterparts in the other configured companies. Its final deliverable is an Excel review workbook, with a source manifest and a readable run summary.

## Goal

1. Match **equal opposite signed amounts**: a withdrawal of −1,000 requires a deposit of +1,000.
2. Apply the inclusive **±2 calendar-day** date window (configurable).
3. Keep **every qualifying alternative**, including same-date/same-amount ties.
4. Apply valid reviewed interbank decisions before the intercompany pass.
5. Export explained suggestions and a complete focus-company review queue.

No QBO login or posting is involved. No suggestion is approved automatically.

## Setup

Use the supplied project environment or install the notebook requirements. Windows Command Prompt, from the project root:

```cmd
.venv\Scripts\python.exe -m pip install -r notebooks\requirements.txt
.venv\Scripts\python.exe -m ipykernel install --user --name qbo-intercompany --display-name "QBO Intercompany"
```

Open this file in a Jupyter-compatible editor, select that environment/kernel, edit **Parameters**, then **Restart Kernel → Run All**. The notebook contains all processing code; it does not import the earlier project scripts.

### Input contract

- Give each company a list of **raw-only directories or individual CSV/XLSX/XLS files**.
- Required: `Date`, `Description` (or `Bank description`), and signed `Amount`. Alternatively, provide `Spent` and `Received`.
- Header matching is case-insensitive. Dates accept ISO `YYYY-MM-DD` or US `MM/DD/YYYY`.
- Each file must represent one bank/card account unless every row supplies its account identifier.
- Supply account, account-type and currency metadata through columns or `ACCOUNT_OVERRIDES` where possible. Filename/folder inference is provisional.
- Do not mix raw exports with categorized exports or ledger reports. Those can describe the same economic transaction multiple times.
- PDFs and ZIPs are not raw transaction inputs. Convert and verify them separately before adding their data.

### Key assumptions and limits

Exact amount matching does not cover FX, bank fees, splits or many-to-one transfers. Unknown currencies are flagged; two known different currencies cannot pair. Card/unknown account types remain visible but are excluded from bank-to-bank matching. Identical source observations are retained and flagged. Same-day candidates do not outrank other valid date-window candidates.

The default inputs use NGASW, Augusta, Anderson and JSB. Their account/month coverage is uneven; a missing counterpart is not proof that no transfer occurred.
'''

descriptions={
'Imports':'## 1. Load the tools\n\nThese imports support input validation, deterministic matching, independent SQL checks and Excel output. No network calls occur during the matching run.',
'Parameters':'''## 2. Choose the inputs and rules

Edit this cell. Each `COMPANY_INPUTS` entry can contain directories or individual raw files. Change `FOCUS_COMPANY` to review another configured company. Use a new output location if needed.

`ACCOUNT_OVERRIDES` is the explicit mapping from company/filename to account, type and currency. Allowed types are `Bank`, `Card`, and `Unknown`. `EVIDENCE_RULES` add explanation flags; they do not select or approve pairs.

On the first run, leave `REVIEWED_DECISIONS_FILE = None`. On a later run, point it to your reviewed workbook, or a CSV with `Pair ID` and `Decision` columns. IDs are content-based so changed inputs cannot silently inherit an old approval.''',
'Input helpers':'## 3. Normalize dates, amounts and source metadata\n\nAmounts are compared as integer cents. The parser accepts optional currency symbols and thousands separators, preserves source rows, and validates nonzero signed amounts. Account-name inference is visible and can be overridden.',
'Input discovery and validation':'## 4. Discover and validate all inputs\n\nEvery configured company must have input files. Invalid dates, amounts, descriptions or headers stop matching and produce an input-error CSV. No successful matching workbook is exported from a partially invalid input set. Repeated observations are flagged, not deleted.',
'Load and profile':'## 5. Inspect the loaded data\n\nCheck the dates, bank-account counts, repeated identities and unknown currencies before trusting the pairing results. Only a small summary is displayed; the complete normalized population goes into the workbook.',
'Matching rules':'''## 6. Define and explain the matching rules

| Rule | Effect |
|---|---|
| Same absolute amount, opposite signs | Mandatory candidate requirement |
| Date difference ≤ configured window | Includes both earlier and later counterparts |
| Interbank | Different bank accounts within the focus company |
| Intercompany | Focus-company bank account versus another company's bank account |
| Known different currencies | Excluded from pairing |
| Account hints / description evidence | Annotated; conflicts do not erase amount/date alternatives |
| Multiple possible counterparts | Every option stays a suggestion |
| Valid reviewed confirmation | Eliminates a transaction from later unresolved matching |
| Reuse, repeated source identities, early Stage-2 approval | Flagged as conflicts; not eliminated |

Approving several incompatible suggestions is invalid. A single amount/date option is still only a suggestion. Before confirming, verify ownership, currency, purpose and existing bookkeeping.''',
'Stage 1':'## 7. Stage 1 — interbank within the focus company\n\nGenerate all focus-company bank-to-bank candidates. Each pair appears once, anchored on its withdrawal. Apply reviewed decisions and eliminate only valid confirmed transaction legs. Unresolved interbank options must be resolved before those transactions can be confirmed as intercompany.',
'Stage 2':'## 8. Stage 2 — intercompany against the other companies\n\nSearch the remaining focus-company bank transactions against every other configured company. Either side may be the withdrawal. Keep candidates on hold when an unresolved interbank option exists. Historical decisions absent from the current candidate set are recorded for audit, not forced onto a new pair.',
'Review tables':'## 9. Build the transaction-level review queue\n\nEach focus transaction appears once in the company review table. The two matching sheets retain every candidate pair. Candidate counts are not counts of confirmed transfers. Card exclusions, repeated rows, unresolved counterparts and conflicting decisions all receive explicit queue labels.',
'Edge cases':'## 10. Exercise the rule boundaries\n\nSmall clearly synthetic transactions check both date-window boundaries, ties, known currency mismatches, reused transactions, repeated source identities, rejection and stage ordering. These tests do not change the real input rows or reviewer decisions.',
'Independent checks':'## 10. Validate the result independently\n\nA separate SQLite join reconstructs the amount/date predicates and compares exact transaction-ID pair sets with both stages. Additional checks verify complete focus-company coverage, unique pairs, amount/date compliance and interbank-first elimination. Any assertion failure stops the notebook before export.',
'Export helpers':'## 11. Prepare the Excel writer\n\nThe workbook uses filters, frozen headers, decision dropdowns and yellow input cells. Source data is written as literal text to prevent accidental formula execution. Complete normalized inputs, registry and source hashes are retained in hidden audit tabs.',
'Write output':'''## 12. Write the output files

Each run creates a new timestamped directory containing:

- **Excel workbook:** Summary, Guide, Company Review, Stage 1, Stage 2, Exceptions, Coverage and supporting audit tabs.
- **`run_manifest.json`:** configuration, input hashes, row counts, package versions and validation status.
- **`RUN_README.md`:** human-readable results and interpretation limits.

**Excel is a snapshot.** Editing decisions in Excel does not recalculate queues. Save a reviewed copy, set `REVIEWED_DECISIONS_FILE` above and rerun the notebook. This avoids silently treating an unreviewed suggestion as a confirmed match. Do not feed the output workbook back as raw transaction input.''',
'Interpretation':'## 13. Interpret the saved results\n\nThe following summary is computed from this execution. It reports candidate options and reviewed elimination, not measured matching accuracy or reconciled accounting balances.'
}

source=(HERE/'workflow_cells.py').read_text(encoding='utf-8')
parts=re.split(r'^# %% (.+)\n',source,flags=re.M)
cells=[nbf.v4.new_markdown_cell(intro)]
for i in range(1,len(parts),2):
    name,code=parts[i],parts[i+1].strip()
    explanation=re.sub(r'^## \d+\.',f'## {(i+1)//2}.',descriptions[name])
    cells.append(nbf.v4.new_markdown_cell(explanation))
    cells.append(nbf.v4.new_code_cell(code))
notebook=nbf.v4.new_notebook(cells=cells,metadata={
    'kernelspec':{'display_name':'Python 3 (QBO environment)','language':'python','name':'python3'},
    'language_info':{'name':'python','version':'3.13'},
})
nbf.validate(notebook)
path=HERE/'Interbank_Intercompany_Workflow.ipynb'
nbf.write(notebook,path)
print(f'Created {path} ({len(cells)} cells); all workflow code embedded.')
