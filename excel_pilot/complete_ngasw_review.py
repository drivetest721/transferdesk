"""Complete the NGASW review package without overwriting the earlier workbook."""
import csv
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.formatting.rule import FormulaRule
from build_pilot import ROOT, DATA, OUT, date, cents, read_rows

COMPANIES = {'NGASW':'02. NGASW','Augusta':'01. Augusta','Anderson':'03. Anderson','JSB':'04. JSB'}


def complete():
    base=OUT/'NGASW_First_Interbank_Then_Intercompany.xlsx'
    w=openpyxl.load_workbook(base)
    rawrows=list(w['All Raw Transactions'].iter_rows(min_row=2,values_only=True))
    raw={r[0]:r for r in rawrows}
    keys=defaultdict(set)
    for r in rawrows:keys[r[1]].add(r[2])

    def key(co,name):
        par=re.findall(r'\((\d{4})\)',str(name))
        tokens=par or re.findall(r'(?<!\d)(\d{4})(?!\d)',str(name))
        candidates=[t for t in tokens if t in keys[co]]
        return candidates[-1] if candidates else (tokens[-1] if tokens else re.sub('[^a-z0-9]','',str(name).lower()))

    def add(name,headers,hidden=False):
        if name in w:del w[name]
        s=w.create_sheet(name);s.append(headers)
        if hidden:s.sheet_state='hidden'
        return s

    inv=add('Complete Source Index',['Source ID','Company','Role','Relative path','SHA256','Status','Rows or pages','Note'],True)
    led=add('Ledger Evidence',['Evidence ID','Company','Account key','Date','Signed amount','Transaction type','Account name','Counter-account','Payee','Memo','Class','Source ID','Source row'],True)
    cat=add('Categorized Evidence',['Evidence ID','Company','Account key','Date','Original amount','Spent','Received','Description','Payee','Recorded action','Rule','Source ID','Source row','Direction verified'],True)
    detail=add('Reference Details',['Source ID','Company','Sheet','Row','Original cells JSON'],True)
    coverage=add('Coverage & Exceptions',['Company','Account','Month','Issue','Review action','Source ID'])
    ledger_index=defaultdict(list);cat_index=defaultdict(list);sid_by_path={}
    ledger_values=defaultdict(set);cat_values=defaultdict(set)
    months_by_account=defaultdict(Counter)
    for r in rawrows:months_by_account[(r[1],r[2])][r[3].strftime('%Y-%m')]+=1
    source_files=[]
    for co,folder in COMPANIES.items():
        source_files += [(co,p) for p in (DATA/folder).rglob('*') if p.is_file() and p.name.lower()!='thumbs.db']
        source_files += [(co,p) for p in (DATA/'Bank Statements'/co).rglob('*') if p.is_file() and p.name.lower()!='thumbs.db']
    source_files += [('Reference',p) for p in (ROOT/'Rules').glob('*') if p.is_file() and not p.name.startswith(('.~','~$'))]
    file_hashes={hashlib.sha256(p.read_bytes()).hexdigest():str(p.relative_to(ROOT)) for _,p in source_files if p.suffix.lower()!='.zip'}
    archives=add('Archive Verification',['Archive source ID','Member','SHA256','Existing source','Result'],True)
    errors=[]
    for number,(co,p) in enumerate(sorted(source_files,key=lambda x:str(x[1])),1):
        sid=f'E{number:04}';relative=str(p.relative_to(ROOT));sid_by_path[str(p)]=sid
        parents=[x.name for x in p.parents]
        role='Statement' if 'Bank Statements' in parents else 'Raw export' if any(x in ('Raw Transactions','NGASW - Raw Entries') for x in parents) else 'Categorized export' if any('categori' in x.lower() for x in parents) else 'Rule reference' if 'Rules' in parents else 'Company reference'
        status='Indexed';count=0;note=''
        try:
            if p.suffix.lower() in ('.csv','.xlsx','.xls'):
                if role=='Raw export':
                    with p.open(encoding='utf-8-sig',newline='') as f:count=sum(1 for _ in csv.DictReader(f))
                    status='Included in matching'
                else:
                    for title,rows in read_rows(p):
                        count+=len(rows)
                        if role=='Categorized export':
                            headers=[str(x or '').lower() for x in rows[0]]
                            for rn,values in enumerate(rows[1:],2):
                                r=dict(zip(headers,values));d=date(r.get('date'))
                                if not d:continue
                                account=key(co,p.stem);eid=f'C{cat._current_row:06}'
                                spent,received=cents(r.get('spent')),cents(r.get('received'))
                                original=r.get('amount');signed=None
                                if spent is not None or received is not None:signed=(received or 0)-(spent or 0)
                                elif original is not None:
                                    # Single-amount categorized exports do not establish direction.
                                    original_cents=cents(original)
                                    signed=original_cents if original_cents is not None and original_cents<0 else None
                                cat.append([eid,co,account,d,original,r.get('spent'),r.get('received'),r.get('description',r.get('bank description')),r.get('payee',r.get('from/to')),r.get('added or matched',r.get('transaction posted')),r.get('rule'),sid,rn,'Spent/Received columns' if spent is not None or received is not None else 'Direction not established by single amount'])
                                cat_index[(co,account,d,signed)].append(eid)
                                value=str(r.get('added or matched',r.get('transaction posted')) or '')
                                if signed is not None:cat_values[(co,account,d,signed)].add(value)
                        else:
                            header=next((i for i,r in enumerate(rows) if 'Date' in r and 'Transaction type' in r),None)
                            if header is not None:
                                for rn,values in enumerate(rows[header+1:],header+2):
                                    r=dict(zip(rows[header],values));d=date(r.get('Date'))
                                    if not d:continue
                                    account_name=str(r.get('Account full name',r.get('Account name')) or '')
                                    account=key(co,account_name);amount=cents(r.get('Amount'))
                                    if amount is None:continue
                                    eid=f'L{led._current_row:06}';split=str(r.get('Split') or '')
                                    led.append([eid,co,account,d,amount/100,r.get('Transaction type'),account_name,split,r.get('Name'),r.get('Memo'),r.get('Store full name'),sid,rn])
                                    ledger_index[(co,account,d,amount)].append(eid);ledger_values[(co,account,d,amount)].add(split)
                            else:
                                for rn,values in enumerate(rows,1):detail.append([sid,co,title,rn,json.dumps(values,default=str,ensure_ascii=False)])
                    status='Read; evidence retained'
            elif p.suffix.lower()=='.pdf':
                suffix=re.search(r'(\d{4})\.pdf$',p.name,re.I)
                month=re.search(r'(\d{2})(\d{2})(\d{2})',p.name)
                if suffix and month:
                    period=f'20{month.group(1)}-{month.group(2)}'
                    if not months_by_account[(co,suffix.group(1))][period]:
                        coverage.append([co,suffix.group(1),period,'Statement present; no raw account/month rows','Verify zero activity versus missing export',sid])
                status='Indexed; statement balance reconciliation pending';note='Original PDF linked; not treated as extra transaction rows'
            elif p.suffix.lower()=='.zip':
                with zipfile.ZipFile(p) as archive:
                    for member in archive.infolist():
                        if member.is_dir():continue
                        count+=1;digest=hashlib.sha256(archive.read(member)).hexdigest();existing=file_hashes.get(digest,'')
                        archives.append([sid,member.filename,digest,existing,'Identical supplied file' if existing else 'Archive-only member - investigate'])
                        if not existing:coverage.append([co,'','','Archive member has no byte-identical supplied file',member.filename,sid])
                status='Archive members hash-checked';note='Identical expanded files not counted twice; any unmatched members listed as exceptions'
            else:
                status='Visual reference';note='Image reference retained; class/account mappings require verification'
        except Exception as exc:
            status='Extraction error';note=str(exc);errors.append([sid,relative,note])
            coverage.append([co,'','','Extraction error',note,sid])
        inv.append([sid,co,role,relative,hashlib.sha256(p.read_bytes()).hexdigest(),status,count,note])
        inv.cell(inv._current_row,4).hyperlink=p.resolve().as_uri()
    inv_rows={inv.cell(i,1).value:i for i in range(2,inv.max_row+1)}
    raw_sheet=w['All Raw Transactions'];raw_row={r[0]:i for i,r in enumerate(rawrows,2)}
    dup=Counter((r[1],r[2],r[3],round(r[4]*100),r[5]) for r in rawrows)
    for row in raw_sheet.iter_rows(min_row=2):
        sid=sid_by_path.get(str(DATA/row[7].value))
        row[7].hyperlink=f"#'Complete Source Index'!A{inv_rows[sid]}" if sid else None

    def evidence(t):
        k=(t[1],t[2],t[3],round(t[4]*100))
        lids=ledger_index[k];cids=cat_index[k]
        treatment=' | '.join(sorted(ledger_values[k]))
        return ', '.join(lids),', '.join(cids),treatment or 'No exact ledger-key evidence',len(lids),len(cids)

    pair_assessments=Counter();pair_rows={};one=w['Step 1 Interbank'];two=w['Step 2 Intercompany'];n1=one.max_row;n2=two.max_row
    for s in (one,two):
        for name in ['Amount/date result','Account-reference evidence','Duplicate observation check','NGASW historical treatment','Other historical treatment','NGASW ledger evidence IDs','Other ledger evidence IDs','NGASW categorized evidence IDs','Other categorized evidence IDs','Currency check']:
            s.cell(1,s.max_column+1,name)
        for row in s.iter_rows(min_row=2,max_col=28):
            rn=row[0].row;a=raw[row[1].value];b=raw[row[6].value]
            pair_rows.setdefault((s.title,a[0]),rn);pair_rows.setdefault((s.title,b[0]),rn)
            ah=re.findall(r'(?<!x)xxx(\d{4})(?!\d)',a[5],re.I);bh=re.findall(r'(?<!x)xxx(\d{4})(?!\d)',b[5],re.I)
            conflict=(ah and b[2] not in ah) or (bh and a[2] not in bh)
            hint='Conflicting account hint - investigate' if conflict else 'Reciprocal account hints' if ah and bh else 'One-sided account hint' if ah or bh else 'No explicit account hint'
            ea,eb=evidence(a),evidence(b)
            repeated=dup[(a[1],a[2],a[3],round(a[4]*100),a[5])]>1 or dup[(b[1],b[2],b[3],round(b[4]*100),b[5])]>1
            values=['Exact opposite amount; date within ±2 days',hint,'Repeated source identity - investigate' if repeated else 'No repeated source identity',ea[2],eb[2],ea[0],eb[0],ea[1],eb[1],'Not supplied in raw exports - verify before confirmation']
            for col,value in enumerate(values,19):s.cell(rn,col,value)
            s.cell(rn,2).hyperlink=f"#'All Raw Transactions'!A{raw_row[a[0]]}"
            s.cell(rn,7).hyperlink=f"#'All Raw Transactions'!A{raw_row[b[0]]}"
            pair_assessments[hint]+=1
        s.column_dimensions.group('U','AB',hidden=True)
        s.column_dimensions['T'].width=46
        s.auto_filter.ref=s.dimensions
        s.conditional_formatting.add(f'A2:S{s.max_row}',FormulaRule(formula=['LEFT($Q2,8)="CONFLICT"'],fill=PatternFill('solid',fgColor='FFC7CE')))
        s.conditional_formatting.add(f'T2:T{s.max_row}',FormulaRule(formula=['LEFT($T2,11)="Conflicting"'],fill=PatternFill('solid',fgColor='FFF2CC')))

    review=w['NGASW Review']
    for col,name in enumerate(['Analysis / next action','Interbank navigation','Intercompany navigation','Ledger treatment evidence','Exact ledger hits','Exact categorized hits','Source file','Source row'],12):review.cell(1,col,name)
    for row in review.iter_rows(min_row=2,max_col=19):
        rn=row[0].row;t=raw[row[0].value];ev=evidence(t)
        if row[7].value>1:analysis='Repeated identical observations; compare source rows before pairing'
        elif not t[6].startswith('Bank'):analysis='Card or unverified account type; excluded from bank-to-bank matching'
        elif row[5].value:analysis='Review all interbank options first; reject incorrect alternatives before intercompany review'
        elif row[6].value:analysis='No interbank option; review all intercompany options across the other three companies'
        else:analysis='No qualifying bank counterpart; check missing exports, external recipients, fees or split payments'
        review.cell(rn,12,analysis)
        for col,title in [(13,'Step 1 Interbank'),(14,'Step 2 Intercompany')]:
            target=pair_rows.get((title,t[0]));review.cell(rn,col,'Open options' if target else 'No options')
            if target:review.cell(rn,col).hyperlink=f"#'{title}'!A{target}"
        for col,value in enumerate([ev[2],ev[3],ev[4],t[7],t[8]],15):review.cell(rn,col,value)
        sid=sid_by_path.get(str(DATA/t[7]))
        if sid:review.cell(rn,18).hyperlink=f"#'Complete Source Index'!A{inv_rows[sid]}"
        old=review.cell(rn,9).value
        # Queue must not eliminate a row whose confirmed counterpart was reused elsewhere.
        conflicts=f'COUNTIFS(\'Step 1 Interbank\'!$B$2:$B${n1},A{rn},\'Step 1 Interbank\'!$Q$2:$Q${n1},"CONFLICT*")+COUNTIFS(\'Step 1 Interbank\'!$G$2:$G${n1},A{rn},\'Step 1 Interbank\'!$Q$2:$Q${n1},"CONFLICT*")+COUNTIFS(\'Step 2 Intercompany\'!$B$2:$B${n2},A{rn},\'Step 2 Intercompany\'!$Q$2:$Q${n2},"CONFLICT*")'
        new=old[1:].replace('IF(G'+str(rn)+'>0,',f'IF((G{rn}-COUNTIFS(\'Step 2 Intercompany\'!$B$2:$B${n2},A{rn},\'Step 2 Intercompany\'!$P$2:$P${n2},"Rejected"))>0,').replace('No counterpart in supplied data','No remaining counterpart - investigate')
        review.cell(rn,9,f'=IF(({conflicts})>0,"CONFLICT - review approvals",{new})')
    review.column_dimensions.group('O','S',hidden=True)
    review.auto_filter.ref=review.dimensions
    review.conditional_formatting.add(f'A2:N{review.max_row}',FormulaRule(formula=['LEFT($I2,8)="CONFLICT"'],fill=PatternFill('solid',fgColor='FFC7CE')))

    repeated_ng=[r for r in rawrows if r[1]=='NGASW' and dup[(r[1],r[2],r[3],round(r[4]*100),r[5])]>1]
    coverage.append(['All','All','All','Currency not supplied by raw CSVs','Verify both account currencies before confirming a pair',''])
    coverage.append(['All','All','All','Account ownership/type inferred from source folders and filenames','Verify ownership and account type; no approval based solely on amount/date',''])
    coverage.append(['NGASW','All','May–August',f'{len(repeated_ng)} rows belong to repeated source-identity groups','Review source rows; no identical observations were deleted',''])
    for co in COMPANIES:
        accounts=sorted({r[2] for r in rawrows if r[1]==co})
        for account in accounts:
            counts=months_by_account[(co,account)]
            for month in ('2026-05','2026-06','2026-07','2026-08'):
                if not counts[month]:coverage.append([co,account,month,'No raw account/month rows','Could be no activity or missing export; check statement and ledger',''])
    summary=add('Summary',['Metric / action','Value','Meaning'])
    for row in [
        ['Start here','NGASW Review','Use the Queue filter, then follow Open options links. Both stages are fully populated.'],
        ['NGASW raw transactions',4151,'Every supplied NGASW raw row has an analysis and review queue.'],
        ['All four companies raw rows',len(rawrows),'Counterpart search population; records have uneven period coverage.'],
        ['Interbank suggestions',n1-1,'NGASW ↔ NGASW; options, not confirmed transfers.'],
        ['Intercompany suggestions',n2-1,'NGASW ↔ Augusta / Anderson / JSB; all qualifying options preserved.'],
        ['Ledger evidence rows',led.max_row-1,'Historical evidence; exact account/date/amount links can be non-unique.'],
        ['Categorized evidence rows',cat.max_row-1,'Single-amount exports do not establish direction; not forced into signed matches.'],
        ['Indexed source files',inv.max_row-1,'Includes exports, statements, company references, rules, images and archives.'],
        ['Read errors',len(errors),'Any errors appear on Coverage & Exceptions.'],
        ['Matching rule','Equal opposite amounts, then ±2 calendar days','No automatic selection among same-date or repeated-amount alternatives.'],
        ['Confirmed interbank pairs',f'=COUNTIF(\'Step 1 Interbank\'!$P$2:$P${n1},"Confirmed")','Reviewer decisions; inspect conflicts before treating as resolved.'],
        ['Confirmed intercompany pairs',f'=COUNTIF(\'Step 2 Intercompany\'!$P$2:$P${n2},"Confirmed")','Reviewer decisions; interbank stage must be resolved first.'],
        ['Unresolved NGASW rows','=4151-COUNTIF(\'NGASW Review\'!$I$2:$I$4152,"Eliminated*")','Conflicts remain unresolved; no source rows are deleted.'],
        ['Statement reconciliation','Not performed','Statement files are linked as evidence; balances and statement-level rows are not declared reconciled.'],
        ['Completion status','Prepared for your review','Analysis, suggestions, evidence and exceptions populated. Accountant decisions remain Pending.'],
    ]:summary.append(row)
    summary.cell(2,2).hyperlink="#'NGASW Review'!A1"
    w._sheets.remove(summary);w._sheets.insert(0,summary)
    guide=w['Guide'];guide.append(['Completed review package','Summary, every NGASW review row, both matching stages, historical evidence and coverage exceptions are populated. Suggestions remain unapproved.'])
    guide.append(['Supporting detail','Expand grouped columns on the review/matching sheets for historical treatments, evidence IDs and source references. Hidden source sheets can be unhidden.'])
    guide.append(['Navigation','Open options takes you to the first matching row; filter the matching sheet by NGASW transaction ID to see every alternative.'])
    guide.append(['Historical evidence','Ledger accounts are historical comparison evidence, not approved proposed accounting. Single-amount categorized exports retain unknown direction.'])
    # Source text must remain literal even if it begins with an Excel formula prefix.
    formula_columns={'NGASW Review':{9},'Step 1 Interbank':{17},'Step 2 Intercompany':{17},'Summary':{2}}
    for s in w:
        s.freeze_panes='C2' if s.title not in ('Guide','Summary') else 'A2';s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=False
        s.row_dimensions[1].height=42
        for cell in s[1]:cell.fill=PatternFill('solid',fgColor='17365D');cell.font=Font(color='FFFFFF',bold=True);cell.alignment=Alignment(wrap_text=True)
        for col in s.columns:
            if s.column_dimensions[col[0].column_letter].width==13:s.column_dimensions[col[0].column_letter].width=20
        for row in s.iter_rows(min_row=2):
            for cell in row:
                if cell.data_type=='f' and cell.column not in formula_columns.get(s.title,set()):cell.data_type='s'
                if hasattr(cell.value,'year'):cell.number_format='yyyy-mm-dd'
    for s in (summary,coverage):
        for col in s.columns:s.column_dimensions[col[0].column_letter].width=36
        for row in s.iter_rows(min_row=2):
            for cell in row:cell.alignment=Alignment(wrap_text=True,vertical='top')
            s.row_dimensions[row[0].row].height=44
    summary.column_dimensions['C'].width=90
    coverage.column_dimensions['D'].width=56;coverage.column_dimensions['E'].width=72
    for col in ('L','O'):review.column_dimensions[col].width=65
    w.active=0
    destination=OUT/'NGASW_Complete_Review.xlsx';w.save(destination)
    check=openpyxl.load_workbook(destination,read_only=True,data_only=False)
    assert check['NGASW Review'].max_row-1==4151
    assert check['Step 1 Interbank'].max_row-1==319
    assert check['Step 2 Intercompany'].max_row-1==2595
    assert all(r[11] and r[8].startswith('=') for r in check['NGASW Review'].iter_rows(min_row=2,values_only=True))
    assert all(r[15]=='Pending' and r[18] for name in ('Step 1 Interbank','Step 2 Intercompany') for r in check[name].iter_rows(min_row=2,values_only=True))
    metrics={'ngasw_rows':4151,'interbank_options':319,'intercompany_options':2595,'source_files':inv.max_row-1,'ledger_rows':led.max_row-1,'categorized_rows':cat.max_row-1,'coverage_issues':coverage.max_row-1,'account_hint_assessments':dict(pair_assessments),'extraction_errors':errors,'all_decisions':'Pending','workbook':destination.name}
    (OUT/'complete_review_validation.json').write_text(json.dumps(metrics,indent=2))
    print(json.dumps(metrics,indent=2));check.close()


if __name__=='__main__':complete()
