"""Verify actual notebook loader and reviewed-file IO using temporary, synthetic inputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re
import nbformat

ROOT=Path(__file__).resolve().parents[1]
n=nbformat.read(ROOT/'notebooks/Interbank_Intercompany_Workflow.ipynb',as_version=4)
codes=[c.source for c in n.cells if c.cell_type=='code']
env={}
exec(codes[0],env)
with TemporaryDirectory(dir=ROOT/'excel_pilot/output') as td:
    temp=Path(td)
    env.update({'DATE_FROM':None,'DATE_TO':None,'ACCOUNT_OVERRIDES':{},'FOCUS_COMPANY':'Test',
                'OUTPUT_ROOT':temp/'out','REVIEWED_DECISIONS_FILE':None,'EVIDENCE_RULES':[]})
    # The notebook's helper cells are executed verbatim, not reimplemented here.
    for code in codes:
        if code.startswith('def normalize_header') or code.startswith('def discover_files') or code.startswith('def possible_pairs'):
            exec(code,env)
    csvfile=temp/'Bank_1111.csv'
    csvfile.write_text('Date,Description,Amount\n2026-01-10,Transfer,-100.00\n',encoding='utf-8')
    xlsx=temp/'Bank_2222.xlsx'
    book=env['openpyxl'].Workbook();s=book.active;s.append(['Date','Bank description','Spent','Received']);s.append(['2026-01-12','Transfer','',100]);book.save(xlsx)
    rows,inventory,excluded=env['load_transactions']({'Test':[csvfile],'Other':[xlsx]})
    assert len(rows)==2 and {t['cents'] for t in rows}=={-10000,10000}
    pairs=env['possible_pairs'](rows,'Test','Intercompany',2)
    assert len(pairs)==1
    review=temp/'reviewed.xlsx';b=env['openpyxl'].Workbook();b.remove(b.active)
    for title in ('Step 1 Interbank','Step 2 Intercompany'):
        s=b.create_sheet(title);s.append(['Pair ID','Decision'])
        if title=='Step 2 Intercompany':s.append([pairs[0]['pair_id'],'Confirmed'])
    b.save(review)
    loaded=env['load_reviewed_decisions'](review)
    assert loaded[pairs[0]['pair_id']]=='Confirmed'
    env['by_id']={t['id']:t for t in rows}
    assert env['apply_decisions'](pairs,loaded)=={t['id'] for t in rows}
    csvfile.write_text('Date,Description,Amount\nBAD-DATE,Transfer,-100.00\n',encoding='utf-8')
    try:env['load_transactions']({'Test':[csvfile],'Other':[xlsx]})
    except ValueError:pass
    else:raise AssertionError('Invalid input was accepted')
    assert (temp/'out/input_validation_errors.csv').exists()
print('PASS: CSV and XLSX inputs, Spent/Received normalization, reviewed-workbook round trip, valid elimination and fail-closed invalid-input reporting.')
