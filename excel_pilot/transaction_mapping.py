"""Transaction-first review workbook; keeps previous deliverable untouched."""
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import json
import re
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

BASE = Path(__file__).parent / 'output'


def build():
    w = openpyxl.load_workbook(BASE / 'Augusta_NGASW_Intercompany_Review.xlsx')
    txsheet = w['All Transactions']
    tx = [dict(zip([c.value for c in txsheet[1]], row)) for row in txsheet.iter_rows(min_row=2, values_only=True)]
    ids = {t['Transaction ID']: t for t in tx}
    account_types = {(r[0], r[1]): r[9] for r in list(w['Account Registry'].values)[1:]}
    by_amount = defaultdict(list)
    for t in tx:
        t['_cents'] = int(Decimal(str(t['Signed amount'])) * 100)
        by_amount[t['_cents']].append(t)

    def transfer(t):
        return bool(re.search(r'transfer|due\s*(?:to|from)|payment.*thank|autopay|checking|jsb|anderson|ngasw|augusta', t['Description'], re.I))

    def hints(t):
        return re.findall(r'(?<!x)xxx(\d{4})(?!\d)', t['Description'], re.I)

    def relationship(a, b):
        if a['Company'] != b['Company']:
            return 'Intercompany'
        types = [account_types[(t['Company'], t['Account key'])] for t in (a,b)]
        if any(s.startswith('Unverified') for s in types):
            return 'Same company; account type unverified'
        if any(s.startswith('Card') for s in types):
            return 'Card payment / same company'
        return 'Interbank / same company'

    candidates = defaultdict(list)
    all_options = []
    for a in tx:
        for b in by_amount[-a['_cents']]:
            if (a['Company'], a['Account key']) == (b['Company'], b['Account key']):
                continue
            days = abs((a['Date'] - b['Date']).days)
            if days > 3:
                continue
            ah, bh = hints(a), hints(b)
            mismatch = (ah and b['Account key'] not in ah) or (bh and a['Account key'] not in bh)
            score = -1 if mismatch else 4 if ah and bh else 3 if ah or bh else 2 if transfer(a) and transfer(b) else 0
            reason = 'Account hints conflict' if mismatch else 'Both sides name the other account' if ah and bh else 'One side names the other account' if ah or bh else 'Both descriptions suggest transfers; no account reference' if score == 2 else 'Amount/date coincidence only'
            candidates[a['Transaction ID']].append((score, b, days, reason))
            if a['_cents'] < 0:
                all_options.append((a, b, days, score, reason))
    best = {}
    for tid, options in candidates.items():
        top = max(x[0] for x in options)
        leaders = [x for x in options if x[0] == top]
        if top >= 2 and len(leaders) == 1:
            best[tid] = leaders[0]
    for name in ('Transaction Mapping', 'Possible Counterparts', 'Guide'):
        if name in w:
            del w[name]
    guide = w.create_sheet('Guide', 0)
    guide.append(['Step', 'What to do'])
    for row in [
        ['1', 'Open Transaction Mapping. Every original transaction appears once, including deposits and withdrawals. Original data is not changed.'],
        ['2', 'Filter Action to Review suggestion. The middle columns show a possible counterpart. Nothing has been approved or mapped automatically.'],
        ['3', 'Check both source records. Enter the actual counterpart ID in Mapped transaction ID and your Decision. Yellow columns are editable.'],
        ['4', 'Relationship is suggested after the counterpart is identified: Intercompany for different companies; Interbank for different banks in the same company; card payments are shown separately.'],
        ['5', 'Use Investigate alternatives for competing candidates. Unhide Possible Counterparts to inspect every amount/date option, including conflicts.'],
        ['6', 'Use Find other side when a transfer-like transaction has no safe suggestion. Check missing exports or the other two companies.'],
        ['Matching', 'Opposite amounts within 3 calendar days start the search. Account hints and transfer descriptions add evidence. A suggestion needs a unique best option on BOTH sides and no repeated-identity source rows.'],
        ['Accounting mapping', 'Ledger treatment remains blank for the accountant. An identified transfer does not establish its purpose or the correct accounts.'],
        ['Paired rows', 'Both original transactions remain visible. A reciprocal suggestion has the same Suggested pair key on both rows. Count distinct pair keys, not rows, when counting transfers.'],
        ['Limits', 'Currency and ownership need verification. Statement totals are not reconciled. Augusta 2388/2403 lack raw exports; NGASW 5543 lacks an August raw export.'],
        ['Editing', 'Suggestions and relationship columns are snapshots. Editing Mapped transaction ID does not refresh them. The Mapping check flags invalid IDs, same-side/same-account links, amount/date differences, duplicate approvals and inconsistent reciprocal mapping. It does not enforce accounting policy.'],
        ['Evidence', 'Supporting tabs are hidden to keep this view simple. Excel: right-click a sheet tab > Unhide. All source references are preserved.'],
        ['Save', 'Work in a separate saved copy. Rebuilding overwrites this generated version. No QBO actions are performed.'],
    ]:
        guide.append(row)
    s = w.create_sheet('Transaction Mapping', 1)
    headers = ['Transaction ID', 'Company', 'Bank / account', 'Date', 'Description', 'Signed amount', 'Suggested counterpart ID', 'Other company', 'Other bank / account', 'Other date', 'Other description', 'Other signed amount', 'Mapped transaction ID', 'Decision', 'Ledger treatment / purpose', 'Notes', 'Relationship (suggested)', 'Action', 'Matching explanation', 'Alternative count', 'Suggested pair key', 'Mapping check', 'Source ID']
    s.append(headers)
    counters = Counter()
    idrows = {}
    for t in tx:
        tid = t['Transaction ID']
        proposal = best.get(tid)
        mutual = proposal and best.get(proposal[1]['Transaction ID']) and best[proposal[1]['Transaction ID']][1]['Transaction ID'] == tid
        repeated = t['Duplicate group size'] > 1 or (proposal and proposal[1]['Duplicate group size'] > 1)
        safe = mutual and not repeated
        b = proposal[1] if safe else None
        useful = [o for o in candidates[tid] if o[0] >= 2]
        action = 'Review suggestion' if safe else 'Resolve repeated rows' if repeated else 'Investigate alternatives' if useful else 'Find other side' if transfer(t) else 'No transfer signal'
        explanation = proposal[3] if safe else 'Multiple or non-reciprocal candidates; do not force a match' if useful else 'No sufficiently supported counterpart in selected data'
        if repeated:
            explanation = 'Repeated source identity needs investigation before mapping'
        pairkey = ' / '.join(sorted([tid,b['Transaction ID']])) if b else ''
        s.append([tid,t['Company'],t['Account key'],t['Date'],t['Description'],t['Signed amount'],b['Transaction ID'] if b else '',b['Company'] if b else '',b['Account key'] if b else '',b['Date'] if b else None,b['Description'] if b else '',b['Signed amount'] if b else None,'','Pending','','',relationship(t,b) if b else 'Unclassified',action,explanation,len(candidates[tid]),pairkey,'',t['Source ID']])
        idrows[tid] = s._current_row
        counters[action] += 1
    last = s.max_row
    for rn in range(2,last+1):
        # Supported by Excel 2007+, with no dynamic-array functions required.
        target = f'M{rn}'
        index = f'MATCH({target},$A$2:$A${last},0)'
        def lookup(col):
            return f'INDEX(${col}$2:${col}${last},{index})'
        formula = f'=IF({target}="","Not mapped",IF(COUNTIF($A$2:$A${last},{target})<>1,"Unknown transaction ID",IF({target}=A{rn},"Cannot map to itself",IF(AND({lookup("B")}=B{rn},{lookup("C")}=C{rn}),"Same account; investigate",IF(ROUND({lookup("F")}+F{rn},2)<>0,"Amounts do not offset",IF(ABS({lookup("D")}-D{rn})>3,"Outside 3-day window",IF(COUNTIFS($M$2:$M${last},{target},$N$2:$N${last},"Confirmed")>1,"CONFLICT: counterpart reused",IF(AND({lookup("M")}<>"",{lookup("M")}<>A{rn}),"CONFLICT: other side mapped elsewhere","Check currency, purpose and source evidence"))))))))'
        s.cell(rn,22,formula)
        s.cell(rn,1).hyperlink = f"#'All Transactions'!A{rn}"
        if s.cell(rn,7).value:
            s.cell(rn,7).hyperlink = f"#'Transaction Mapping'!A{idrows[s.cell(rn,7).value]}"
    dv = DataValidation(type='list',formula1='"Pending,Confirmed,Rejected,Needs investigation"')
    s.add_data_validation(dv)
    dv.add(f'N2:N{last}')
    options = w.create_sheet('Possible Counterparts')
    options.append(['Outgoing ID','Incoming ID','Date gap','Evidence rank','Explanation','Relationship (if paired)'])
    for a,b,days,score,reason in all_options:
        options.append([a['Transaction ID'],b['Transaction ID'],days,score,reason,relationship(a,b)])
    for sheet in w:
        sheet.sheet_state = 'visible' if sheet.title in ('Guide','Transaction Mapping') else 'hidden'
    for sheet in (guide,s,options):
        sheet.freeze_panes = 'D2' if sheet == s else 'A2'
        sheet.sheet_view.showGridLines = False
        sheet.auto_filter.ref = sheet.dimensions
        sheet.row_dimensions[1].height = 42
        for c in sheet[1]:
            c.fill = PatternFill('solid',fgColor='17365D')
            c.font = Font(bold=True,color='FFFFFF')
            c.alignment = Alignment(wrap_text=True)
        for col in sheet.columns:
            sheet.column_dimensions[col[0].column_letter].width = 20
    guide.column_dimensions['A'].width = 23
    guide.column_dimensions['B'].width = 115
    for row in guide.iter_rows(min_row=2):
        row[1].alignment = Alignment(wrap_text=True,vertical='top')
        guide.row_dimensions[row[0].row].height = 45
    for col in ('E','K','O','P','S','V'):
        s.column_dimensions[col].width = 38
    for col in ('A','G','M'):
        s.column_dimensions[col].width = 18
    for col in ('B','C','H','I','D','J','F','L','N'):
        s.column_dimensions[col].width = 14
    s.sheet_view.zoomScale = 85
    for col in ('F','L'):
        for row in s.iter_rows(min_row=2):
            row[openpyxl.utils.column_index_from_string(col)-1].number_format = '#,##0.00;[Red](#,##0.00)'
    for row in s.iter_rows(min_row=2):
        for idx in (3,9):
            row[idx].number_format = 'yyyy-mm-dd'
        for c in row[12:16]:
            c.fill = PatternFill('solid',fgColor='FFF2CC')
        if row[17].value == 'Review suggestion':
            row[17].fill = PatternFill('solid',fgColor='E2F0D9')
    s.column_dimensions.group('T','W',hidden=True)
    w.active = w.sheetnames.index('Transaction Mapping')
    path = BASE / 'Augusta_NGASW_Transaction_Mapping.xlsx'
    w.save(path)
    test = openpyxl.load_workbook(path,read_only=True,data_only=False)
    assert test['Transaction Mapping'].max_row-1 == len(tx) == 7016
    assert sum(counters.values()) == 7016
    assert [x.title for x in test if x.sheet_state=='visible'] == ['Guide','Transaction Mapping']
    assert all(r[13] == 'Pending' for r in test['Transaction Mapping'].iter_rows(min_row=2,values_only=True))
    metrics = {'transaction_rows':len(tx),'actions':dict(counters),'suggested_pairs':sum(v=='Review suggestion' for v in [r[17].value for r in s.iter_rows(min_row=2)])//2,'possible_pairs':len(all_options),'visible_sheets':['Guide','Transaction Mapping'],'decisions':'All Pending'}
    (BASE/'transaction_mapping_validation.json').write_text(json.dumps(metrics,indent=2))
    sample = next(r for r in s.iter_rows(min_row=2) if r[6].value)
    (BASE/'mapping_test_rows.json').write_text(json.dumps({'row':sample[0].row,'target':sample[6].value,'otherRow':2 if sample[0].row != 2 else 3}))
    print(json.dumps(metrics,indent=2))
    test.close()


if __name__=='__main__':
    build()
