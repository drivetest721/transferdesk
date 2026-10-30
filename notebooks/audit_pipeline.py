"""Audit shared-engine notebook, source hashes, all candidates and baseline parity."""
from pathlib import Path
import ast,hashlib,json
import nbformat
import openpyxl
ROOT=Path(__file__).resolve().parents[1]
source=(ROOT/'notebooks/workflow_cells.py').read_text(encoding='utf-8')
notebook=nbformat.read(ROOT/'excel_pilot/output/notebook/Interbank_Intercompany_Workflow.executed.ipynb',as_version=4)
assert ast.dump(ast.parse('\n\n'.join(c.source for c in notebook.cells if c.cell_type=='code')))==ast.dump(ast.parse(source))
assert all(c.execution_count is not None and not any(o.output_type=='error' for o in c.outputs) for c in notebook.cells if c.cell_type=='code')
engine_sha=hashlib.sha256(b''.join(p.read_bytes() for p in sorted((ROOT/'backend/app/engine').glob('*.py')))).hexdigest()
assert notebook.metadata['engine_sha256']==engine_sha
runs=[]
for path in (ROOT/'excel_pilot/output/notebook_runs').glob('run_*'):
 if (path/'run_manifest.json').exists():
  manifest=json.loads((path/'run_manifest.json').read_text())
  if manifest.get('engine_sha256')==engine_sha:runs.append((path,manifest))
run,manifest=sorted(runs,key=lambda x:str(x[0]))[-1]
for item in manifest['input_files']+manifest['reference_files']:
 assert hashlib.sha256(Path(item['file']).read_bytes()).hexdigest()==item['sha256']
result=json.loads((run/'result.json').read_text())
partners={}
for r in result['rows']:
 if r['counterpartId']:
  from datetime import date
  assert abs(r['amount']+r['otherAmount'])<0.000001
  assert abs((date.fromisoformat(r['date'])-date.fromisoformat(r['otherDate'])).days)<=2
  import re
  for desc,other in ((r['description'],r['otherAccount']),(r['otherDescription'],r['account'])):
   refs=re.findall(r'xxx(\d{4})',desc,re.I)
   if refs:assert other in refs
  if r['matchStatus']=='matched':
   for a,b in ((r['sourceId'],r['counterpartId']),(r['counterpartId'],r['sourceId'])):
    assert a not in partners or partners[a]==b
    partners[a]=b
 else:assert r['otherDate'] is None and r['otherAmount'] is None
 assert not r['postingApproved']
book=openpyxl.load_workbook(next(run.glob('*.xlsx')),read_only=True,data_only=False)
assert book.sheetnames==['Interbank','Intercompany']
assert sum(s.max_row-1 for s in book)==len(result['rows'])
assert not any(c.data_type=='f' for s in book for row in s for c in row)
# Baseline comparison is local because baseline contains real customer data.
baseline_path=ROOT/'backend/data/baseline.json'
parity=None
if baseline_path.exists():
 baseline=json.loads(baseline_path.read_text())
 actual={s.title:[[None if v is None else str(v.date()) if hasattr(v,'date') else str(v) for v in row] for row in s.iter_rows(min_row=2,values_only=True)] for s in book}
 # Excel normalizes floats (e.g. 1500.0 -> 1500), so compare numerically where appropriate.
 from decimal import Decimal,InvalidOperation
 def same(a,b):
  if a==b:return True
  try:return Decimal(a)==Decimal(b)
  except (InvalidOperation,TypeError):return False
 assert all(len(actual[k])==len(baseline[k]) and all(all(same(a,b) for a,b in zip(ar,br)) for ar,br in zip(actual[k],baseline[k])) for k in baseline)
 parity=True
book.close()
audit={'engine_sha256':engine_sha,'canonical_notebook_ast_identical':True,'source_hashes_verified':len(manifest['input_files'])+len(manifest['reference_files']),'all_candidate_rows_checked':len(result['rows']),'all_accepted_bank_matches_checked':sum(r['matchStatus']=='matched' for r in result['rows']),'suggestion_rows_checked_not_promoted':sum(r['matchStatus']=='suggested' for r in result['rows']),'pre_extraction_baseline_equal':parity,'new_posting_approvals':0,'run_folder':str(run)}
(ROOT/'excel_pilot/output/whole_pipeline_audit.json').write_text(json.dumps(audit,indent=2))
print(json.dumps(audit,indent=2))
