"""Execute, audit and refresh the local review workbook."""
from pathlib import Path
import json, shutil, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
for script in ('execute_notebook.py','audit_pipeline.py'):
 subprocess.run([sys.executable,str(ROOT/'notebooks'/script)],cwd=ROOT,check=True)
audit=json.loads((ROOT/'excel_pilot/output/whole_pipeline_audit.json').read_text())
target=ROOT/'excel_pilot/output/NGASW_Review_With_Suggestions.xlsx'
shutil.copy2(next(Path(audit['run_folder']).glob('*.xlsx')),target)
print('DELIVERABLE:',target)
