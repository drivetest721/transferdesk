"""Independent SQLite reconstruction of the amount/date candidate sets."""
import json
import sqlite3
from pathlib import Path
import openpyxl

OUT=Path(__file__).parent/'output'
w=openpyxl.load_workbook(OUT/'NGASW_Complete_Review.xlsx',read_only=True,data_only=False)
rows=list(w['All Raw Transactions'].iter_rows(min_row=2,values_only=True))
c=sqlite3.connect(':memory:')
c.execute('CREATE TABLE tx(id TEXT,co TEXT,account TEXT,dt TEXT,cents INTEGER,bank INTEGER)')
c.executemany('INSERT INTO tx VALUES(?,?,?,?,?,?)',[(r[0],r[1],r[2],r[3].strftime('%Y-%m-%d'),round(r[4]*100),r[6].startswith('Bank')) for r in rows])
c.execute('CREATE INDEX amount_date ON tx(cents,dt)')
base="SELECT a.id,b.id FROM tx a JOIN tx b ON a.cents=-b.cents AND b.dt BETWEEN date(a.dt,'-2 days') AND date(a.dt,'+2 days') WHERE a.co='NGASW' AND a.bank=1 AND b.bank=1"
checks={}
for sheet,where in [('Step 1 Interbank'," AND b.co='NGASW' AND a.account<>b.account AND a.cents<0"),('Step 2 Intercompany'," AND b.co<>'NGASW'")]:
    expected=set(c.execute(base+where))
    actual_rows=list(w[sheet].iter_rows(min_row=2,values_only=True))
    actual={(r[1],r[6]) for r in actual_rows}
    assert actual==expected,(sheet,'candidate set mismatch')
    assert len(actual)==len(actual_rows),'Repeated candidate pair'
    assert all(r[15]=='Pending' for r in actual_rows)
    checks[sheet]={'sql_expected':len(expected),'workbook_rows':len(actual_rows),'identical_sets':True,'all_pending':True}
review=list(w['NGASW Review'].iter_rows(min_row=2,values_only=True))
assert len(review)==4151 and len({r[0] for r in review})==4151
assert {r[0] for r in review}=={r[0] for r in rows if r[1]=='NGASW'}
assert all(r[11] for r in review),'Missing transaction analysis'
assert w['Complete Source Index'].max_row-1>=347
checks['population']={'NGASW_rows':4151,'all_raw_rows':len(rows),'all_NGASW_ids_accounted_for':True}
checks['statements']='Indexed with links; no balance reconciliation claimed'
review_by_id={r[0]:(i,r) for i,r in enumerate(review,2)}
ic_rows=list(w['Step 2 Intercompany'].iter_rows(min_row=2,values_only=True))
target=next(r[1] for r in ic_rows if review_by_id[r[1]][1][5]==0)
reject_rows=[i for i,r in enumerate(ic_rows,2) if r[1]==target]
by_other={}
reuse=None
for i,r in enumerate(ic_rows,2):
    if r[6] in by_other and by_other[r[6]][1]!=r[1]:
        first=by_other[r[6]]
        if review_by_id[first[1]][1][5]==0:
            reuse={'rows':[first[0],i],'reviewRow':review_by_id[first[1]][0]};break
    elif review_by_id[r[1]][1][5]==0:by_other[r[6]]=(i,r[1])
assert reuse
(OUT/'complete_review_test_scenarios.json').write_text(json.dumps({'rejectRows':reject_rows,'rejectReviewRow':review_by_id[target][0],'reuse':reuse}))
(OUT/'complete_review_independent_validation.json').write_text(json.dumps(checks,indent=2))
print(json.dumps(checks,indent=2))
w.close();c.close()
