"""Two plain transfer sheets; identify the counter-account before choosing a counterpart row."""
import json
import re
from collections import Counter,defaultdict
from pathlib import Path
import openpyxl
from openpyxl.styles import Font
from build_pilot import ROOT,DATA,OUT,cents
from reference_rules import transfer_bank_references,references_allow_pair
from plain_corrected_review import norm


def build():
    book=openpyxl.load_workbook(ROOT/'NGASW_Review.xlsx',read_only=True,data_only=True)
    rows=list(book['All Raw Transactions'].iter_rows(min_row=2,values_only=True))
    cats=list(book['Categorized Evidence'].iter_rows(min_row=2,values_only=True))
    ledgers=list(book['Ledger Evidence'].iter_rows(min_row=2,values_only=True))
    book.close()
    bankrows=[r for r in rows if str(r[6]).startswith('Bank')]
    focus=[r for r in bankrows if r[1]=='NGASW']
    owners=defaultdict(set)
    for r in bankrows:owners[r[2]].add(r[1])
    for r in ledgers:
        if 'Bank Accounts:' in str(r[6]) and re.fullmatch(r'\d{4}',str(r[2])):owners[r[2]].add(r[1])
    catlookup=defaultdict(list)
    for r in cats:
        spent,received=cents(r[5]),cents(r[6])
        if spent is not None or received is not None:
            catlookup[(r[1],r[2],r[3],(received or 0)-(spent or 0),norm(r[7]))].append(str(r[9] or ''))
    def history(r):return ' | '.join(sorted(set(catlookup[(r[1],r[2],r[3],round(r[4]*100),norm(r[5]))])))
    def historical_targets(r):
        action=history(r)
        accounts=set(re.findall(r'\bTransfer:\s*Bank Accounts:[^|]*?\((\d{4})\)',action,re.I))
        entities={co for co in ('JSB','Augusta','Anderson','NGASW') if re.search(r'due to/from\s+'+co,action,re.I)}
        return accounts,entities
    def targets(r):
        refs,bad=transfer_bank_references(r[5],r[4])
        historical,entities=historical_targets(r)
        # Explicit description ownership leads; historical coding is supporting evidence.
        companies=set().union(*(owners[a] for a in refs)) if refs else entities or ({r[1]} if historical else set())
        return refs or historical,companies,bad,bool(refs)
    def signal(r):return bool(re.search(r'\btransfer\b|due to/from',r[5]+' '+history(r),re.I))
    amounts=defaultdict(list)
    for r in bankrows:amounts[round(r[4]*100)].append(r)
    cache={}
    def options(a):
        if a[0] in cache:return cache[a[0]]
        refs,entities,bad,description_ref=targets(a)
        result=[]
        if bad:cache[a[0]]=[];return []
        ha,he=historical_targets(a)
        for b in amounts[-round(a[4]*100)]:
            if (a[1],a[2])==(b[1],b[2]) or abs((a[3]-b[3]).days)>2:continue
            if refs and b[2] not in refs:continue
            if entities and b[1] not in entities:continue
            if not references_allow_pair(a[5],a[4],a[2],b[5],b[4],b[2]):continue
            hb,hbe=historical_targets(b)
            if ha and (b[1]!=a[1] or b[2] not in ha):continue
            if hb and (a[1]!=b[1] or a[2] not in hb):continue
            if he and b[1] not in he or hbe and a[1] not in hbe:continue
            br,_,_,bdesc=targets(b)
            # A fee or purchase is not a transfer merely because its amount matches.
            if not signal(a) or not signal(b):continue
            score=4 if description_ref and bdesc else 3 if description_ref or bdesc else 2 if ha or hb or he or hbe else 1
            result.append((score,b))
        cache[a[0]]=result
        return result
    duplicate=Counter((r[1],r[2],r[3],r[4],norm(r[5])) for r in rows)
    def repeated(r):return duplicate[(r[1],r[2],r[3],r[4],norm(r[5]))]>1
    def best(r,excluded=None):
        opts=[(score,b) for score,b in options(r) if not excluded or b[0] not in excluded]
        if not opts:return []
        level=max(score for score,b in opts)
        return [(score,b) for score,b in opts if score==level]
    # First reserve unique mutual matches involving explicit description references.
    resolved={};reserved={}
    for a in focus:
        candidates=best(a)
        if len(candidates)!=1 or repeated(a):continue
        score,b=candidates[0]
        if score<3 or repeated(b):continue
        back=best(b)
        if len(back)==1 and back[0][1][0]==a[0]:
            resolved[a[0]]=b;reserved[a[0]]=b[0];reserved[b[0]]=a[0]
    output=openpyxl.Workbook();output.remove(output.active)
    sheets={name:output.create_sheet(name) for name in ('Interbank','Intercompany')}
    for s in sheets.values():s.append(['Date','Transaction','Account Number','Description','Amount','Mapped To'])
    exported=[];unclassified=[];counts=Counter()
    def counterpart_text(b):return f'{b[1]} account {b[2]} | {b[3]:%m/%d/%Y} | {b[4]:,.2f}'
    for a in sorted(focus,key=lambda r:(not targets(r)[3],r[3],r[2],r[8])):
        refs,companies,bad,explicit=targets(a)
        if not signal(a) and not refs:continue
        b=resolved.get(a[0]);candidate_options=best(a,{tid for tid,other in reserved.items() if other!=a[0]}) if not b else []
        if b:
            classification='Interbank' if b[1]=='NGASW' else 'Intercompany'
            mapping='Reference match - '+counterpart_text(b)
            counts['reference_matched_rows']+=1
        else:
            possible_companies=companies or {x[1] for score,x in candidate_options}
            if possible_companies=={'NGASW'}:classification='Interbank'
            elif possible_companies and 'NGASW' not in possible_companies:classification='Intercompany'
            else:
                unclassified.append({'account':a[2],'date':str(a[3])[:10],'description':a[5],'amount':a[4],
                                     'reason':'No evidence to separate interbank from intercompany','source':a[7],'source_row':a[8]})
                continue
            known=' / '.join(f'{co} account {acct}' for acct in sorted(refs) for co in sorted(owners[acct]) if co in possible_companies)
            if not known and refs:known='Account '+', '.join(sorted(refs))+' (ownership unverified)'
            if candidate_options:
                detail='; '.join(counterpart_text(x) for score,x in candidate_options)
                label='Repeated transaction rows - review' if repeated(a) or any(repeated(x) for score,x in candidate_options) else 'Transaction options - review' if len(candidate_options)>1 else 'Suggested transaction - review'
                mapping=(known+' | ' if known else '')+label+': '+detail
                counts['review_option_rows']+=1
            else:
                mapping=(known or ', '.join(sorted(possible_companies)))+' | Account identified; no valid opposite transfer within 2 days'
                counts['account_identified_no_entry']+=1
            if bad:mapping+='; description direction conflicts with amount'
        row=[a[3],'Money out' if a[4]<0 else 'Money in',str(a[2]),a[5],a[4],mapping]
        sheets[classification].append(row)
        exported.append((classification,a,b,mapping))
    for s in sheets.values():
        s.freeze_panes='A2';s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=True
        for cell in s[1]:cell.font=Font(name='Calibri',size=11,bold=True)
        for col,width in {'A':14,'B':14,'C':18,'D':85,'E':16,'F':100}.items():s.column_dimensions[col].width=width
        for row in s.iter_rows(min_row=2):
            row[0].number_format='mm/dd/yyyy';row[2].number_format='@';row[4].number_format='#,##0.00;(#,##0.00)'
            for cell in row:
                if cell.data_type=='f':cell.data_type='s'
    # Every screenshot reference must map to JSB's named account, without generic ambiguity.
    screenshot_accounts=['0215','0188','0077','0143','0155','0218','0239']
    for acct in screenshot_accounts:
        matching=[(typ,a,b,text) for typ,a,b,text in exported if a[2]=='5354' and str(a[3])[:10]=='2026-05-05' and a[4]==200 and f'xxx{acct}' in a[5]]
        assert matching and all(typ=='Intercompany' and b and b[1]=='JSB' and b[2]==acct for typ,a,b,text in matching),(acct,matching)
    case=[(typ,a,b,text) for typ,a,b,text in exported if a[2]=='4239' and str(a[3])[:10]=='2026-08-11' and a[4]==12.5]
    assert case and all(b and b[1]=='JSB' and b[2]=='2685' and str(b[3])[:10]=='2026-08-11' for typ,a,b,text in case)
    assert len({a[0] for typ,a,b,text in exported})==len(exported)
    assert all(references_allow_pair(a[5],a[4],a[2],b[5],b[4],b[2]) for typ,a,b,text in exported if b)
    path=OUT/'NGASW_Interbank_Intercompany.xlsx';output.save(path)
    metrics={'workbook':str(path),'sheets':{name:s.max_row-1 for name,s in sheets.items()},'outcomes':dict(counts),
             'unclassified_transfer_rows':len(unclassified),'nontransfer_or_unclassified_bank_rows_not_forced':len(focus)-len(exported),
             'screenshot_rows_passed':8,'format':'Exactly two sheets and six columns; reference-account matches before no-reference suggestions',
             'note':'Reference match identifies a data-supported counterpart, not accountant approval or posting.'}
    (OUT/'two_sheet_validation.json').write_text(json.dumps(metrics,indent=2))
    (OUT/'two_sheet_unclassified.json').write_text(json.dumps(unclassified,indent=2))
    print(json.dumps(metrics,indent=2))


if __name__=='__main__':build()
