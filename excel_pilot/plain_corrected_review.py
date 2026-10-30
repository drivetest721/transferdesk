"""Plain transaction-format workbook, with hard reference constraints and exact categorized joins."""
import hashlib
import json
import re
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
import openpyxl
from openpyxl.styles import Font,Alignment
from build_pilot import ROOT,DATA,OUT,cents
from reference_rules import transfer_bank_references,references_allow_pair


def norm(s):return ' '.join(str(s or '').split()).casefold()


def build():
    source=ROOT/'NGASW_Review.xlsx'
    w=openpyxl.load_workbook(source,read_only=True,data_only=True)
    raw=list(w['All Raw Transactions'].iter_rows(min_row=2,values_only=True))
    categorized=list(w['Categorized Evidence'].iter_rows(min_row=2,values_only=True))
    old_ib=list(w['Step 1 Interbank'].iter_rows(min_row=2,values_only=True))
    old_ic=list(w['Step 2 Intercompany'].iter_rows(min_row=2,values_only=True))
    indexes={r[0]:r for r in w['Complete Source Index'].iter_rows(min_row=2,values_only=True)}
    # Check that cached source rows still describe the actual supplied exports.
    for co,path,count,digest in w['Source Inventory'].iter_rows(min_row=2,values_only=True):
        assert hashlib.sha256((DATA/path).read_bytes()).hexdigest()==digest,f'Raw source changed: {path}'
    for row in indexes.values():
        if row[2]=='Categorized export':
            assert hashlib.sha256((ROOT/row[3]).read_bytes()).hexdigest()==row[4],f'Categorized source changed: {row[3]}'
    w.close()
    by_id={r[0]:r for r in raw}
    lookup=defaultdict(list)
    for r in categorized:
        # NGASW has explicit Spent/Received: no guessing sign from the action text.
        spent,received=cents(r[5]),cents(r[6])
        amount=(received or 0)-(spent or 0) if spent is not None or received is not None else None
        if amount is not None:lookup[(r[1],r[2],r[3],amount,norm(r[7]))].append(r)
    cat_hits={r[0]:lookup[(r[1],r[2],r[3],round(r[4]*100),norm(r[5]))] for r in raw}
    account_owners=defaultdict(set)
    for r in raw:account_owners[r[2]].add(r[1])
    def previous(r):
        hits=cat_hits[r[0]]
        return ' | '.join(sorted({str(x[8]) for x in hits if x[8]})), ' | '.join(sorted({str(x[9]) for x in hits if x[9]}))
    def historical_target(r):
        _,action=previous(r)
        # Only explicitly recorded QBO transfers constrain the within-company account.
        refs=set(re.findall(r'\bTransfer:\s*Bank Accounts:[^|]*?\((\d{4})\)',action,re.I))
        return refs
    def history_conflict(a,b):
        refs=historical_target(a)
        if refs and (b[1]!=a[1] or b[2] not in refs):return True
        _,action=previous(a)
        entities=set()
        for name,pattern in [('JSB',r'due to/from JSB'),('Augusta',r'due to/from Augusta'),('Anderson',r'due to/from Anderson'),('NGASW',r'due to/from NGASW')]:
            if re.search(pattern,action,re.I):entities.add(name)
        return bool(entities and b[1] not in entities)
    def bank(r):return str(r[6]).startswith('Bank')
    def transfer_signal(r):
        return bool(re.search(r'\btransfer\b|due to/from',r[5]+' '+previous(r)[1],re.I))
    focus=[r for r in raw if r[1]=='NGASW']
    amounts=defaultdict(list)
    for r in raw:
        if bank(r):amounts[round(r[4]*100)].append(r)
    pairs=[];rejected=[];amount_only=[]
    for a in focus:
        if not bank(a):continue
        for b in amounts[-round(a[4]*100)]:
            if (a[1],a[2])==(b[1],b[2]) or abs((a[3]-b[3]).days)>2:continue
            if b[1]=='NGASW' and a[4]>0:continue
            if not references_allow_pair(a[5],a[4],a[2],b[5],b[4],b[2]):
                rejected.append((a,b,'Description account/direction contradicts counterpart'));continue
            if history_conflict(a,b) or history_conflict(b,a):
                rejected.append((a,b,'Existing categorized transfer/countercompany contradicts counterpart'));continue
            ar,_=transfer_bank_references(a[5],a[4]);br,_=transfer_bank_references(b[5],b[4])
            evidence='Both descriptions name the other account' if ar and br else 'Description names the other account' if ar or br else 'Existing categorized transfer account' if historical_target(a) or historical_target(b) else 'Transfer wording only; no account number'
            if not (ar or br or transfer_signal(a) and transfer_signal(b)):
                amount_only.append((a,b,'Amount/date coincidence; no supporting transfer evidence'));continue
            pairs.append((a,b,evidence))
    pair_options=defaultdict(list)
    for a,b,evidence in pairs:
        pair_options[a[0]].append((b,evidence))
        if b[1]=='NGASW':pair_options[b[0]].append((a,evidence))
    duplicate=Counter((r[1],r[2],r[3],r[4],norm(r[5])) for r in raw)
    blocked=Counter(a[0] for a,b,why in rejected)
    plain=openpyxl.Workbook();plain.remove(plain.active)
    def sheet(name,headers):
        s=plain.create_sheet(name);s.append(headers);return s
    primary=sheet('NGASW Transactions',['Bank account','Date','Bank description','Spent','Received','From/To','Transaction Posted','Transfer type','Suggested other company','Suggested other account','Result','Reason','Valid options','Source file','Source row'])
    suggestions=sheet('Transfer Suggestions',['NGASW account','NGASW date','NGASW bank description','Spent','Received','From/To','Transaction Posted','Transfer type','Other company','Other account','Other date','Other bank description','Other signed amount','Date difference','Result','Evidence','NGASW options','Other options','Other Transaction Posted'])
    needs=sheet('Needs Review',list(c.value for c in primary[1]))
    corrections=sheet('Removed Wrong Suggestions',['NGASW account','Date','Bank description','Signed amount','Previously suggested company','Previously suggested account','Required account in description','Why removed'])
    trace=sheet('Source References',['Company','Account','Date','Bank description','Raw source file','Raw source row','Categorized source file','Categorized source row','Historical action','Join method'])
    registry=sheet('Bank Account List',['Company','Account','Account type','Raw export filename'])
    note=sheet('Read Me',['Item','Explanation'])
    for row in [
        ['Start','NGASW Transactions follows the categorized-export columns. Filter Bank account / Date / Bank description to locate a transaction.'],
        ['Corrected rule','Equal opposite amounts and ±2 days are necessary. A transfer-description account number MUST equal the proposed counterpart account. Both sides are checked.'],
        ['Historical evidence','Raw and categorized rows join on company, account, date, signed amount and normalized bank description. The original From/To and Transaction Posted are retained. No date/amount-only join is forced.'],
        ['Suggestions','Transfer Suggestions contains account-consistent candidates with transfer evidence. Ties remain suggestions; an unsupported amount/date coincidence is not a mapping.'],
        ['Single counterpart','Suggested account is filled only when each side has one valid option and neither belongs to repeated raw identities. Multiple options leave the primary suggested-account fields blank.'],
        ['No automatic approvals','Unique evidence-supported candidates are still suggestions. Currency, ownership and purpose require review. No QBO transactions are created.'],
        ['Not eliminated','The full NGASW raw population remains. Interbank options are shown before intercompany options, but no unapproved candidate is used to eliminate another candidate.'],
        ['Review','Needs Review includes transactions with missing/ambiguous counterparts, repeated raw rows, unverified account types or absent exact categorized evidence.'],
        ['Removed suggestions','Removed Wrong Suggestions audits account-description/categorization contradictions from the earlier workbook. Do not use the earlier suggestions as valid mappings.'],
        ['File','Plain values, gridlines, white headers, filters, no hidden tabs, no merged cells, no calculation formulas. Historical QBO actions are evidence, not a new accounting recommendation.'],
    ]:note.append(row)
    result_counts=Counter()
    for a in sorted(focus,key=lambda r:(r[2],r[3],r[8])):
        payee,posted=previous(a);opts=pair_options[a[0]]
        unique=len(opts)==1 and len(pair_options[opts[0][0][0]])==1 if opts and opts[0][0][1]=='NGASW' else len(opts)==1
        # Across other companies, a counterpart shared by two NGASW rows is not unique.
        if unique and opts[0][0][1]!='NGASW':unique=sum(b[0]==opts[0][0][0] for x,b,_ in pairs)==1
        repeated=duplicate[(a[1],a[2],a[3],a[4],norm(a[5]))]>1 or any(duplicate[(b[1],b[2],b[3],b[4],norm(b[5]))]>1 for b,e in opts)
        ar,direction_bad=transfer_bank_references(a[5],a[4])
        if not bank(a):result='Account type review';reason='Card / unverified account; not a bank-to-bank transfer suggestion'
        elif repeated:result='Repeated rows - review';reason='Identical source observations retained; counterpart not selected'
        elif len(opts)>1 or (opts and not unique):result='Multiple suggestions';reason='Several valid counterpart possibilities; none selected'
        elif unique:result='Single valid suggestion';reason=opts[0][1]
        elif ar or transfer_signal(a):result='No valid counterpart';reason=('Transfer direction contradicts signed amount' if direction_bad else 'Required account '+', '.join(sorted(ar))+' has no valid opposite entry within ±2 days' if ar else 'Transfer-like text but no account-consistent counterpart; check missing sources')
        else:result='No transfer identified';reason='No evidence-supported transfer counterpart in supplied data'
        chosen=opts[0][0] if unique and not repeated and bank(a) else None
        relationship=('Interbank' if chosen[1]=='NGASW' else 'Intercompany') if chosen else ''
        row=[a[2],a[3],a[5],-a[4] if a[4]<0 else None,a[4] if a[4]>0 else None,payee,posted,relationship,chosen[1] if chosen else '',chosen[2] if chosen else '',result,reason,len(opts),a[7],a[8]]
        primary.append(row);result_counts[result]+=1
        if result not in ('No transfer identified','Single valid suggestion') or not posted:needs.append(row)
        for c in cat_hits[a[0]]:
            idx=indexes.get(c[11]);catpath=idx[3] if idx else c[11]
            trace.append([a[1],a[2],a[3],a[5],a[7],a[8],catpath,c[12],c[9],'Exact company/account/date/signed amount/description'])
        if not cat_hits[a[0]]:trace.append([a[1],a[2],a[3],a[5],a[7],a[8],'','','','No exact categorized row - not forced'])
    for a,b,evidence in sorted(pairs,key=lambda p:(p[1][1]!='NGASW',p[0][2],p[0][3],p[1][2],p[1][3])):
        _,posted=previous(a);payee,_=previous(a)
        options_a=len(pair_options[a[0]])
        options_b=len(pair_options[b[0]]) if b[1]=='NGASW' else sum(y[0]==b[0] for x,y,_ in pairs)
        result='Multiple options - review' if max(options_a,options_b)>1 else 'Single option - review'
        suggestions.append([a[2],a[3],a[5],-a[4] if a[4]<0 else None,a[4] if a[4]>0 else None,payee,posted,'Interbank' if b[1]=='NGASW' else 'Intercompany',b[1],b[2],b[3],b[5],b[4],abs((a[3]-b[3]).days),result,evidence,options_a,options_b,previous(b)[1]])
    for r in old_ib+old_ic:
        if not references_allow_pair(r[4],r[5],r[2],r[10],r[11],r[8]):
            refs,_=transfer_bank_references(r[4],r[5])
            corrections.append([r[2],r[3],r[4],r[5],r[7],r[8],', '.join(sorted(refs)),'Bank reference contradicts proposed account on one or both sides'])
    for co,acct,typ,filename in sorted({(r[1],r[2],r[6],Path(r[7]).name) for r in raw}):registry.append([co,acct,typ,filename])
    # Plain Excel presentation: only conventional bold headers and standard numeric/date formats.
    for s in plain:
        s.freeze_panes='A2';s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=True;s.sheet_view.zoomScale=90
        for cell in s[1]:cell.font=Font(name='Calibri',size=11,bold=True)
        for col in s.columns:
            title=str(col[0].value)
            s.column_dimensions[col[0].column_letter].width=55 if any(v in title.lower() for v in ('description','posted','reason','evidence','explanation')) else 22 if 'date' not in title.lower() else 13
            for cell in col[1:]:
                if isinstance(cell.value,datetime):cell.number_format='mm/dd/yyyy'
                if cell.data_type=='f':cell.data_type='s'
                if isinstance(cell.value,float):cell.number_format='#,##0.00;(#,##0.00)'
    assert primary.max_row-1==4151
    assert all(references_allow_pair(a[5],a[4],a[2],b[5],b[4],b[2]) for a,b,_ in pairs)
    # Regression checks for the five rows supplied in the user's screenshot.
    cases=[('5354','2026-06-24',-700,'5471'),('5384','2026-05-21',-1500,'5471'),('5384','2026-06-11',-1500,'5354'),('5420','2026-06-24',-1000,'5354'),('5504','2026-05-22',-1500,'5354')]
    for account,day,amount,target in cases:
        selected=[(a,b) for a,b,e in pairs if a[2]==account and str(a[3])[:10]==day and a[4]==amount]
        assert selected and all(b[2]==target for a,b in selected),(account,day,target,selected)
    dest=ROOT/'NGASW_Transactions_Corrected.xlsx';plain.save(dest)
    checks={'file':str(dest),'ngasw_rows':4151,'exact_categorized_links':sum(bool(cat_hits[t[0]]) for t in focus),
            'interbank_candidates':sum(b[1]=='NGASW' for a,b,e in pairs),'intercompany_candidates':sum(b[1]!='NGASW' for a,b,e in pairs),
            'old_reference_conflicts_removed':corrections.max_row-1,'amount_date_only_not_mapped':len(amount_only),'results':dict(result_counts),'screenshot_cases_passed':5}
    OUT.mkdir(exist_ok=True);(OUT/'plain_corrected_validation.json').write_text(json.dumps(checks,indent=2))
    print(json.dumps(checks,indent=2))


if __name__=='__main__':build()
