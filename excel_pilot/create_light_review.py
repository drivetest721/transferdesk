"""Create a formula-free review snapshot, preserving every source/evidence sheet."""
from pathlib import Path
from collections import Counter
import json
import openpyxl

ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'excel_pilot/output/NGASW_Complete_Review.xlsx'
target=ROOT/'NGASW_Review_Open_This.xlsx'
w=openpyxl.load_workbook(source)
ib=w['Step 1 Interbank'];ic=w['Step 2 Intercompany'];review=w['NGASW Review']
pairs=[]
for s in (ib,ic):
    for row in s.iter_rows(min_row=2):
        pairs.append({'sheet':s,'row':row[0].row,'a':row[1].value,'b':row[6].value,'decision':row[15].value,
                      'multiple':row[13].value>1 or row[14].value>1,
                      'repeated':str(row[20].value).startswith('Repeated')})
degree=Counter(t for p in pairs if p['decision']=='Confirmed' for t in (p['a'],p['b']))
bad={id(p) for p in pairs if p['decision']=='Confirmed' and (p['repeated'] or degree[p['a']]>1 or degree[p['b']]>1)}
accepted_ib={t for p in pairs if p['sheet']==ib and p['decision']=='Confirmed' and id(p) not in bad for t in (p['a'],p['b'])}
pending_ib={t for p in pairs if p['sheet']==ib and p['decision']!='Rejected' and not ({p['a'],p['b']}&accepted_ib) for t in (p['a'],p['b'])}
for p in pairs:
    if p['sheet']==ic and p['decision']=='Confirmed' and p['a'] in pending_ib:bad.add(id(p))
accepted_ic={t for p in pairs if p['sheet']==ic and p['decision']=='Confirmed' and id(p) not in bad for t in (p['a'],p['b'])}
conflict_ids={t for p in pairs if id(p) in bad for t in (p['a'],p['b'])}
for p in pairs:
    used={p['a'],p['b']}&(accepted_ib|accepted_ic)
    status=('Rejected' if p['decision']=='Rejected' else 'CONFLICT - review approval' if id(p) in bad else
            'Confirmed - eliminated' if p['decision']=='Confirmed' else 'Eliminated by confirmed pair' if used else
            'Hold - review interbank first' if p['sheet']==ic and p['a'] in pending_ib else
            'Suggestion - multiple options' if p['multiple'] else 'Suggestion - single option')
    p['sheet'].cell(p['row'],17,status)
active_ic={p['a'] for p in pairs if p['sheet']==ic and p['decision']!='Rejected' and not ({p['a'],p['b']}&(accepted_ib|accepted_ic))}
for row in review.iter_rows(min_row=2):
    tid=row[0].value
    status=('CONFLICT - review approvals' if tid in conflict_ids else 'Eliminated - interbank confirmed' if tid in accepted_ib else
            'Eliminated - intercompany confirmed' if tid in accepted_ic else 'Resolve repeated rows' if row[7].value>1 else
            'Card / account type review' if not str(row[9].value).startswith('Bank') else
            'Step 1 - review interbank' if tid in pending_ib else 'Step 2 - review intercompany' if tid in active_ic else
            'No remaining counterpart - investigate')
    review.cell(row[0].row,9,status)
for row in w['Summary'].iter_rows(min_row=2):
    label=str(row[0].value)
    if label=='Confirmed interbank pairs':row[1].value=sum(p['sheet']==ib and p['decision']=='Confirmed' for p in pairs)
    elif label=='Confirmed intercompany pairs':row[1].value=sum(p['sheet']==ic and p['decision']=='Confirmed' for p in pairs)
    elif label=='Unresolved NGASW rows':row[1].value=sum(not str(r[8].value).startswith('Eliminated') for r in review.iter_rows(min_row=2))
    if row[1].data_type=='f':raise ValueError('Unconverted summary formula')
w['Summary'].insert_rows(2)
w['Summary'].cell(2,1,'Open-friendly version')
w['Summary'].cell(2,2,'Precalculated review snapshot')
w['Summary'].cell(2,3,'All evidence is preserved. This copy displays saved results; Status and Queue do not recalculate when decisions are edited. Save your review edits separately for a refreshed processing run.')
for row in w['Guide'].iter_rows(min_row=2):
    if str(row[0].value)=='Recalculation':row[1].value='This is a formula-free snapshot for reliable opening. Editing Decision does not update Queue or Status. Save your review edits separately; applying decisions requires a refreshed processing run.'
for s in w:
    # Conditional formats are cosmetic; removing their formulas avoids all recalc work.
    s.conditional_formatting._cf_rules.clear()
    s.sheet_view.zoomScale=85
    for row in s:
        for c in row:
            if c.data_type=='f':raise ValueError(f'Formula still present: {s.title}!{c.coordinate}')
w.active=w.sheetnames.index('Summary')
w.save(target)
check=openpyxl.load_workbook(target,read_only=True)
assert check['NGASW Review'].max_row==4152
assert check['Step 1 Interbank'].max_row==320
assert check['Step 2 Intercompany'].max_row==2596
assert not any(c.data_type=='f' for s in check for row in s for c in row)
check.close()
print(json.dumps({'file':str(target),'formula_count':0,'all_original_sheets_preserved':True,'bytes':target.stat().st_size},indent=2))
