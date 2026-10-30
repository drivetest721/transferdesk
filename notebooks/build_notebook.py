"""Build the explanatory notebook that calls the shared Python engine."""
from pathlib import Path
import hashlib
import re
import nbformat as nbf
HERE=Path(__file__).resolve().parent
source=(HERE/'workflow_cells.py').read_text(encoding='utf-8')
explanations={
'Imports':'Load the shared backend engine. No matching runs during module import. The project Python environment needs backend and notebook requirements.',
'Parameters':'Choose the focus company and explicit input folders. Notebook discovery is local convenience only; API runs consume uploaded files exclusively. Supply verified account overrides where needed.',
'Load and validate':'Read current raw, categorized and COA files. Invalid source rows stop the run. Inspect account/month coverage and missing ownership before reviewing matches.',
'Match and inspect':'The shared resolver checks opposite integer cents, inclusive ?2 days and account references on both sides. Interbank candidates are processed before related-company candidates. Unique supported identities and uncertain suggestions remain separate.',
'Validate results':'Validate every result and run synthetic regressions for both transfer types, description constraints, coding conflicts, repeated amounts, missing bank entries and score independence.',
'Export Excel':'Write the two plain review sheets plus a source manifest and full machine-readable run evidence. JSON is an internal artifact, not the accountant download.',
'Interpretation':'Review coverage limits and the distinction between bank identity, accounting categorization and posting approval.'}
cells=[nbf.v4.new_markdown_cell('# Interbank and intercompany review ? shared Python engine\n\nThis notebook and the FastAPI backend call the same import-safe matching modules. Run top-to-bottom; no QBO writes occur. See `README.md` for startup.')]
parts=re.split(r'^# %% (.+)\n',source,flags=re.M)
for i in range(1,len(parts),2):
 name,code=parts[i],parts[i+1].strip()
 cells.extend([nbf.v4.new_markdown_cell(f'## {(i+1)//2}. {name}\n\n{explanations[name]}'),nbf.v4.new_code_cell(code)])
engine_files=sorted((HERE.parent/'backend/app/engine').glob('*.py'))
notebook=nbf.v4.new_notebook(cells=cells,metadata={'pipeline_sha256':hashlib.sha256(source.encode()).hexdigest(),'engine_sha256':hashlib.sha256(b''.join(p.read_bytes() for p in engine_files)).hexdigest(),'kernelspec':{'display_name':'Python 3 (QBO environment)','language':'python','name':'python3'},'language_info':{'name':'python','version':'3.13'}})
nbf.validate(notebook);nbf.write(notebook,HERE/'Interbank_Intercompany_Workflow.ipynb')
print(f'Created shared-engine notebook ({len(cells)} cells)')
