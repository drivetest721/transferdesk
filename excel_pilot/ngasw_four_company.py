"""NGASW-first staged matching: exact opposite amounts, +/-2 calendar days."""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from build_pilot import DATA, OUT, date, cents, acct_key, account_type


def build():
    companies = {'NGASW':'02. NGASW','Augusta':'01. Augusta','Anderson':'03. Anderson','JSB':'04. JSB'}
    transactions, inventory, errors = [], [], []
    for co, folder in companies.items():
        for p in sorted((DATA/folder).rglob('*.csv')):
            if not any(x.name in ('Raw Transactions','NGASW - Raw Entries') for x in p.parents):
                continue
            count = 0
            with p.open(encoding='utf-8-sig',newline='') as f:
                reader = csv.DictReader(f)
                for rn, row in enumerate(reader,2):
                    row = {k.lower():v for k,v in row.items() if k}
                    try:
                        d, amount = date(row.get('date')), cents(row.get('amount'))
                        if not d or amount is None:
                            raise ValueError('Invalid date or amount')
                        stem = re.sub(r'^(?:RUN1_MayJunJul_|RUN2_Aug_|SepOct_)','',p.stem,flags=re.I)
                        # For Subway store files, the final four-digit token is the account, not store number.
                        key = re.findall(r'(?<!\d)(\d{4})(?!\d)',stem)
                        account = key[-1] if co in ('JSB','Anderson') and key else acct_key(stem)
                        transactions.append({'id':f'{co[:3].upper()}-{hashlib.sha256(str(p.relative_to(DATA)).encode()).hexdigest()[:8]}-{rn}', 'co':co,'account':account,'date':d,'amount':amount,'desc':row.get('description',''),'type':account_type(stem),'source':str(p.relative_to(DATA)),'row':rn})
                        count += 1
                    except Exception as exc:
                        errors.append([co,str(p.relative_to(DATA)),rn,str(exc)])
            inventory.append([co,str(p.relative_to(DATA)),count,hashlib.sha256(p.read_bytes()).hexdigest()])
    assert not errors, errors
    byamount = defaultdict(list)
    for t in transactions:
        byamount[t['amount']].append(t)
    ng = [t for t in transactions if t['co']=='NGASW']
    first, second = [], []
    for a in ng:
        if not a['type'].startswith('Bank'):
            continue
        for b in byamount[-a['amount']]:
            if not b['type'].startswith('Bank') or abs((a['date']-b['date']).days)>2:
                continue
            if b['co']=='NGASW':
                if a['amount']<0 and a['account']!=b['account']:
                    first.append((a,b))
            else:
                second.append((a,b))
    first_count = Counter(t['id'] for pair in first for t in pair)
    second_count = Counter(a['id'] for a,b in second)
    second_other = Counter(b['id'] for a,b in second)
    repeats = Counter((t['co'],t['account'],t['date'],t['amount'],t['desc']) for t in transactions)
    w = openpyxl.Workbook()
    w.remove(w.active)
    guide=w.create_sheet('Guide')
    guide.append(['Step','Instructions'])
    for row in [
        ['Scope','NGASW is the only company under review. Counterparts are searched in NGASW first, then Augusta, Anderson and JSB.'],
        ['Rule 1: amount','Find the exact opposite signed amount: a withdrawal of 1,000 needs a deposit of 1,000. No fees, splits or FX tolerance is applied.'],
        ['Rule 2: date','Include every counterpart within minus 2 through plus 2 calendar days, inclusive. Same-day options do not eliminate other qualifying options.'],
        ['1. NGASW Review','One row for each NGASW raw transaction. Filter Queue to see which step needs attention.'],
        ['2. Step 1 Interbank','Review NGASW-to-NGASW bank pairs. All alternatives are retained. Change Decision to Confirmed only after verification, or Rejected to rule it out.'],
        ['3. Step 2 Intercompany','Search NGASW against Augusta, Anderson and JSB. These rows are provisional while Step 1 has unresolved suggestions. Resolve those first.'],
        ['Elimination','A Confirmed pair removes its transaction(s) from the unresolved queue by formulas. No original row is deleted. Merely suggesting a pair never eliminates a transaction.'],
        ['Ambiguity','Same amount and date can describe several genuine transactions. Every qualifying option remains visible; no automatic one-to-one selection is made.'],
        ['Priority','Single-option and multiple-option labels are counts, not confidence or approval. Account hints and descriptions are visible evidence; they do not change the requested amount/date rule.'],
        ['Cards','Card and unverified account types remain in NGASW Review but are excluded from bank-to-bank pairing. B. COHEE account type remains unverified.'],
        ['Data gaps','Anderson raw accounts 4390, 4411, 4447 and 8208 are supplied for September/October rather than May/August. Missing overlapping records can prevent matches. Augusta 2388/2403 and NGASW 5543 August also have known raw-export gaps.'],
        ['Currency and accounting','Currency, ownership and accounting purpose still require verification. Confirming a relationship is not an instruction to post accounting entries.'],
        ['Duplicate rows','Identical source identities are retained and flagged. Resolve repeated observations before confirming any affected pair.'],
        ['Recalculation','Status and Queue columns recalculate in Excel. Use the Status filter to hide eliminated rows. All decisions are initially Pending.'],
        ['Evidence','All Raw Transactions and Source Inventory are hidden supporting tabs. Unhide them if needed. Original sources and previous workbooks are preserved.'],
    ]:guide.append(row)
    review=w.create_sheet('NGASW Review')
    review.append(['NGASW transaction ID','Bank / account','Date','Description','Signed amount','Interbank options','Intercompany options','Repeated identity rows','Queue','Account type','Notes'])
    one=w.create_sheet('Step 1 Interbank');two=w.create_sheet('Step 2 Intercompany')
    headers=['Pair ID','NGASW transaction ID','NGASW account','NGASW date','NGASW description','NGASW signed amount','Counterpart ID','Counterpart company','Counterpart account','Counterpart date','Counterpart description','Counterpart signed amount','Date gap days','NGASW option count','Other-side option count','Decision','Status','Review notes']
    for s in (one,two):s.append(headers)
    n1,n2=max(2,len(first)+1),max(2,len(second)+1)
    def confirmed(s, col, idcell, last):
        return f'COUNTIFS(\'{s}\'!${col}$2:${col}${last},{idcell},\'{s}\'!$P$2:$P${last},"Confirmed")'
    def interbank(idcell):
        return '+'.join(confirmed('Step 1 Interbank',col,idcell,n1) for col in ('B','G'))
    def intercompany(idcell, counterpart=False):
        return confirmed('Step 2 Intercompany','G' if counterpart else 'B',idcell,n2)
    for s,pairs,phase in [(one,first,1),(two,second,2)]:
        for i,(a,b) in enumerate(pairs,2):
            counta=first_count[a['id']] if phase==1 else second_count[a['id']]
            countb=first_count[b['id']] if phase==1 else second_other[b['id']]
            s.append([f'{"IB" if phase==1 else "IC"}-{i-1:05}',a['id'],a['account'],a['date'],a['desc'],a['amount']/100,b['id'],b['co'],b['account'],b['date'],b['desc'],b['amount']/100,abs((a['date']-b['date']).days),counta,countb,'Pending','',''])
            if phase==1:
                used=f'({interbank(f"B{i}")})+({interbank(f"G{i}")})'
                other=f'({intercompany(f"B{i}")})+({intercompany(f"G{i}")})'
                s.cell(i,17,f'=IF(P{i}="Rejected","Rejected",IF(P{i}="Confirmed",IF(OR(({used})>2,({other})>0),"CONFLICT: transaction reused","Confirmed - eliminate both sides"),IF(({used})+({other})>0,"Eliminated by another confirmed pair",IF(OR(N{i}>1,O{i}>1),"Suggestion - multiple options","Suggestion - single option"))))')
            else:
                used=f'({intercompany(f"B{i}")})+({intercompany(f"G{i}",True)})'
                ib=interbank(f'B{i}')
                pending=f'COUNTIF(\'Step 1 Interbank\'!$B$2:$B${n1},B{i})+COUNTIF(\'Step 1 Interbank\'!$G$2:$G${n1},B{i})-COUNTIFS(\'Step 1 Interbank\'!$B$2:$B${n1},B{i},\'Step 1 Interbank\'!$P$2:$P${n1},"Rejected")-COUNTIFS(\'Step 1 Interbank\'!$G$2:$G${n1},B{i},\'Step 1 Interbank\'!$P$2:$P${n1},"Rejected")'
                s.cell(i,17,f'=IF(P{i}="Rejected","Rejected",IF(P{i}="Confirmed",IF(OR(({used})>2,({ib})>0),"CONFLICT: transaction reused",IF(({pending})>0,"CONFLICT: resolve interbank first","Confirmed - eliminate NGASW row")),IF(({ib})>0,"Eliminated by confirmed interbank",IF(({used})>0,"Eliminated by confirmed intercompany",IF(({pending})>0,"Hold - review interbank first",IF(OR(N{i}>1,O{i}>1),"Suggestion - multiple options","Suggestion - single option"))))))')
        dv=DataValidation(type='list',formula1='"Pending,Confirmed,Rejected,Needs investigation"');s.add_data_validation(dv)
        if pairs:dv.add(f'P2:P{len(pairs)+1}')
    for i,t in enumerate(ng,2):
        identity=(t['co'],t['account'],t['date'],t['amount'],t['desc'])
        review.append([t['id'],t['account'],t['date'],t['desc'],t['amount']/100,first_count[t['id']],second_count[t['id']],repeats[identity],'',t['type'],''])
        ib,ic=interbank(f'A{i}'),intercompany(f'A{i}')
        pending=f'F{i}-COUNTIFS(\'Step 1 Interbank\'!$B$2:$B${n1},A{i},\'Step 1 Interbank\'!$P$2:$P${n1},"Rejected")-COUNTIFS(\'Step 1 Interbank\'!$G$2:$G${n1},A{i},\'Step 1 Interbank\'!$P$2:$P${n1},"Rejected")'
        review.cell(i,9,f'=IF(({ib})+({ic})>1,"CONFLICT - review approvals",IF(({ib})>0,"Eliminated - interbank confirmed",IF(({ic})>0,IF(({pending})>0,"CONFLICT - resolve interbank first","Eliminated - intercompany confirmed"),IF(H{i}>1,"Resolve repeated rows",IF(LEFT(J{i},4)<>"Bank","Card / account type review",IF(({pending})>0,"Step 1 - review interbank",IF(G{i}>0,"Step 2 - review intercompany","No counterpart in supplied data")))))))')
    raw=w.create_sheet('All Raw Transactions');raw.append(['Transaction ID','Company','Account','Date','Signed amount','Description','Account type','Source file','Source row'])
    for t in transactions:raw.append([t['id'],t['co'],t['account'],t['date'],t['amount']/100,t['desc'],t['type'],t['source'],t['row']])
    inv=w.create_sheet('Source Inventory');inv.append(['Company','Raw CSV path','Imported rows','SHA256'])
    for row in inventory:inv.append(row)
    for s in w:
        s.freeze_panes='C2' if s!=guide else 'A2';s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=False;s.sheet_view.zoomScale=85
        for c in s[1]:c.fill=PatternFill('solid',fgColor='17365D');c.font=Font(color='FFFFFF',bold=True);c.alignment=Alignment(wrap_text=True)
        s.row_dimensions[1].height=42
        for col in s.columns:s.column_dimensions[col[0].column_letter].width=19
        for row in s.iter_rows(min_row=2):
            for c in row:
                if hasattr(c.value,'year'):c.number_format='yyyy-mm-dd'
                if c.data_type=='s' and str(c.value).startswith(('=','+','@')):c.data_type='s'
    guide.column_dimensions['B'].width=115
    for row in guide.iter_rows(min_row=2):row[1].alignment=Alignment(wrap_text=True);guide.row_dimensions[row[0].row].height=44
    for s in (one,two):
        for col in ('E','K','Q','R'):s.column_dimensions[col].width=42
        for row in s.iter_rows(min_row=2):
            for idx in (5,11):row[idx].number_format='#,##0.00;[Red](#,##0.00)'
            for idx in (15,17):row[idx].fill=PatternFill('solid',fgColor='FFF2CC')
    review.column_dimensions['D'].width=48;review.column_dimensions['I'].width=42
    raw.sheet_state='hidden';inv.sheet_state='hidden';w.active=1
    OUT.mkdir(exist_ok=True,parents=True)
    path=OUT/'NGASW_First_Interbank_Then_Intercompany.xlsx';w.save(path)
    assert len(ng)==4151
    assert all(a['co']=='NGASW' and b['co']=='NGASW' and a['amount']==-b['amount'] and abs((a['date']-b['date']).days)<=2 for a,b in first)
    assert all(a['co']=='NGASW' and b['co']!='NGASW' and a['amount']==-b['amount'] and abs((a['date']-b['date']).days)<=2 for a,b in second)
    metrics={'ngasw_transactions':len(ng),'all_raw_rows':len(transactions),'rows_by_company':dict(Counter(t['co'] for t in transactions)),'interbank_suggestions':len(first),'intercompany_suggestions':len(second),'intercompany_options_by_company':dict(Counter(b['co'] for a,b in second)),'date_window_days':2,'auto_confirmed':0,'source_files':len(inventory),'errors':errors}
    (OUT/'ngasw_first_validation.json').write_text(json.dumps(metrics,indent=2))
    # One Step-1 pair which also has a Step-2 alternative exercises staged elimination.
    test=next(((i,a,b) for i,(a,b) in enumerate(first,2) if second_count[a['id']] or second_count[b['id']]),None)
    if test:
        i,a,b=test;focus=a if second_count[a['id']] else b
        j=next(j for j,(x,y) in enumerate(second,2) if x['id']==focus['id'])
        (OUT/'ngasw_first_test.json').write_text(json.dumps({'interbankRow':i,'intercompanyRow':j,'reviewRow':next(k for k,t in enumerate(ng,2) if t['id']==focus['id'])}))
    print(json.dumps(metrics,indent=2))


if __name__=='__main__':build()
