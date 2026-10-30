# %% Imports
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import sys
import pandas as pd
from IPython.display import display, Markdown, FileLink
PROJECT_ROOT = next((p for p in [Path.cwd(), *Path.cwd().parents] if (p/'backend/app/engine').exists()), Path.cwd())
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0,str(PROJECT_ROOT))
from backend.app.engine.models import EngineConfig, InputFile
from backend.app.engine.runner import ReconciliationEngine

# %% Parameters
FOCUS_COMPANY = 'NGASW'
DATA_ROOT = PROJECT_ROOT/'Accu_VBO/VBO/Raw Data from QBO'
COMPANY_FOLDERS = {'NGASW':'02. NGASW','Augusta':'01. Augusta','Anderson':'03. Anderson','JSB':'04. JSB'}
DATE_FROM = None
DATE_TO = None
OUTPUT_ROOT = PROJECT_ROOT/'excel_pilot/output/notebook_runs'
ACCOUNT_OVERRIDES = {}  # (company, original filename): {'account':'0143','ownership_verified':True}
inputs=[]
for company,folder in COMPANY_FOLDERS.items():
    for path in sorted((DATA_ROOT/folder).rglob('*')):
        if path.suffix.lower() not in ('.csv','.xlsx','.xls') or path.name.startswith(('~$','.~')):
            continue
        role = 'coa' if 'coa' in path.stem.lower() else 'categorized' if any('categori' in p.name.lower() for p in path.parents) else 'raw' if any('raw' in p.name.lower() for p in path.parents if p != DATA_ROOT) else None
        if role:
            inputs.append(InputFile(company,role,path.resolve(),path.name,**ACCOUNT_OVERRIDES.get((company,path.name),{})))
if not inputs:
    raise ValueError('No files found: configure DATA_ROOT and COMPANY_FOLDERS')
run_folder=OUTPUT_ROOT/datetime.now(timezone.utc).strftime('run_%Y%m%dT%H%M%S_%fZ')
run_folder.mkdir(parents=True,exist_ok=False)
config=EngineConfig(FOCUS_COMPANY,run_folder,date_from=DATE_FROM,date_to=DATE_TO)
print(f'{len(inputs)} explicit input/reference files; focus {FOCUS_COMPANY}; opposite cents; inclusive ?2 days')

# %% Load and validate
engine=ReconciliationEngine(config,inputs).load()
display(pd.DataFrame(engine.import_summary()['coverage']))
print('Raw rows:',engine.raw_transaction_count,'; categorized-only supplemental rows:',len(engine.supplemental_counterparts))
print('Unverified ownership rows:',engine.import_summary()['ownership_unverified_rows'])

# %% Match and inspect
engine.match()
result=engine.result()
display(pd.DataFrame([{'Sheet':name,'Review rows':len(frame)} for name,frame in result.tables.items()]))
for name,frame in result.tables.items():
    display(Markdown(f'### {name}'))
    display(frame.head(5))

# %% Validate results
from backend.app.engine.validation import validate_result
validate_result(result,engine)
# Tests target the SAME shared engine called by the API, never a notebook copy.
import subprocess
subprocess.run([sys.executable,'-m','pytest','backend/tests/test_engine.py','-q'],cwd=PROJECT_ROOT,check=True)
print('Every exported candidate passed exact cents, date, both bank references and accepted-counterpart reuse checks.')

# %% Export Excel
workbook_path=run_folder/f'{FOCUS_COMPANY}_Interbank_Intercompany_Review.xlsx'
engine.export_workbook(workbook_path,result.tables)
(run_folder/'result.json').write_text(json.dumps({'rows':result.rows,'summary':result.summary,'unclassified':result.unclassified}),encoding='utf-8')
(run_folder/'scoring_audit.json').write_text(json.dumps(result.audits,default=str,indent=2),encoding='utf-8')
engine_files=sorted((PROJECT_ROOT/'backend/app/engine').glob('*.py'))
engine_sha256=hashlib.sha256(b''.join(p.read_bytes() for p in engine_files)).hexdigest()
manifest={'focus_company':FOCUS_COMPANY,'date_window_days':2,'date_from':DATE_FROM,'date_to':DATE_TO,
          'input_files':engine.source_inventory,'reference_files':engine.reference_inventory,
          'engine_sha256':engine_sha256,'pipeline_sha256':hashlib.sha256((PROJECT_ROOT/'notebooks/workflow_cells.py').read_bytes()).hexdigest(),
          'sheet_rows':{name:len(frame) for name,frame in result.tables.items()},'approved_mappings':0,
          'identified_bank_pairs_rows':sum(r['matchStatus']=='matched' for r in result.rows),
          'suggestion_rows':sum(r['matchStatus']=='suggested' for r in result.rows),'summary':result.summary}
(run_folder/'run_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
(run_folder/'RUN_README.md').write_text(f'# {FOCUS_COMPANY} review\n\nShared Python engine; interbank first, then intercompany.\n\n{len(result.rows)} candidate/review rows. {len(result.unclassified)} transfers have unresolved classification and are retained in result.json. No QBO posting.\n',encoding='utf-8')
display(FileLink(str(workbook_path)))
print('Run saved:',run_folder)

# %% Interpretation
display(Markdown(f"""## Review the result

The shared engine processed **{engine.raw_transaction_count:,} raw observations** and produced **{len(result.rows):,} review rows**.

Open **Interbank**, then **Intercompany**. Source and counterpart entries are separate columns. Suggestions are not confirmations; repeated observations remain visible. Colour measures evidence strength, not guaranteed accuracy. Missing bank entries have no invented dates or amounts. Existing coding conflicts appear separately.

**{len(result.unclassified)} transfers could not be assigned to either type.** Inspect `result.unclassified`; they have not been silently mapped or deleted. No accounting entries are posted. The API calls the same Python modules without starting Jupyter.
"""))
