"""Execute using the current venv kernel without registering a user-wide kernelspec."""
from pathlib import Path
import json
import ast
import hashlib
import os
import sys
import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbconvert import HTMLExporter

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'excel_pilot/output/notebook'
OUT.mkdir(parents=True,exist_ok=True)
os.environ['IPYTHONDIR']=str(OUT/'ipython_profile')
os.environ['JUPYTER_RUNTIME_DIR']=str(OUT/'jupyter_runtime')
kernels=OUT/'kernels'
spec=kernels/'qbo_runtime'
spec.mkdir(parents=True,exist_ok=True)
(spec/'kernel.json').write_text(json.dumps({'argv':[sys.executable,'-m','ipykernel_launcher','-f','{connection_file}'],
    'display_name':'QBO project environment','language':'python'}))
manager=KernelManager(kernel_name='qbo_runtime',kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernels)]))
notebook=nbformat.read(ROOT/'notebooks/Interbank_Intercompany_Workflow.ipynb',as_version=4)
source=(ROOT/'notebooks/workflow_cells.py').read_text(encoding='utf-8')
assert notebook.metadata['engine_sha256']==hashlib.sha256(b''.join(p.read_bytes() for p in sorted((ROOT/'backend/app/engine').glob('*.py')))).hexdigest(),'Shared engine changed: rebuild the notebook'
assert notebook.metadata['pipeline_sha256']==hashlib.sha256(source.encode()).hexdigest(),'Notebook is stale: rebuild from current canonical source'
embedded='\n\n'.join(c.source for c in notebook.cells if c.cell_type=='code')
assert ast.dump(ast.parse(embedded))==ast.dump(ast.parse(source)),'Notebook code differs from the canonical pipeline'
client=NotebookClient(notebook,km=manager,timeout=600,resources={'metadata':{'path':str(ROOT)}})
client.execute()
notebook.metadata.kernelspec={'name':'python3','display_name':'Python 3 (QBO environment)','language':'python'}
nbformat.validate(notebook)
target=OUT/'Interbank_Intercompany_Workflow.executed.ipynb'
nbformat.write(notebook,target)
html,_=HTMLExporter(template_name='lab').from_notebook_node(notebook)
(OUT/'Interbank_Intercompany_Workflow.html').write_text(html,encoding='utf-8')
assert all(c.execution_count is not None for c in notebook.cells if c.cell_type=='code')
assert not any(o.output_type=='error' for c in notebook.cells if c.cell_type=='code' for o in c.outputs)
print(f'Executed {sum(c.cell_type=="code" for c in notebook.cells)} code cells; saved notebook and HTML preview: {OUT}')
