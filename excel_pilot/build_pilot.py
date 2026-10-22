"""Rebuild the local Excel review pilot without modifying source files."""
import csv
import hashlib
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import openpyxl
import xlrd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from pypdf import PdfReader
from format_workbook import format_review

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'Accu_VBO/VBO/Raw Data from QBO'
OUT = ROOT / 'excel_pilot/output'
COMPANIES = {'Augusta': '01. Augusta', 'NGASW': '02. NGASW'}


def read_rows(p):
    if p.suffix.lower() == '.csv':
        with p.open(encoding='utf-8-sig', newline='') as f:
            return [('CSV', list(csv.reader(f)))]
    if p.suffix.lower() == '.xlsx':
        w = openpyxl.load_workbook(p, read_only=True, data_only=True)
        result = [(s.title, list(s.values)) for s in w]
        w.close()
        return result
    w = xlrd.open_workbook(str(p))
    return [(s.name, [s.row_values(i) for i in range(s.nrows)]) for s in w.sheets()]


def text(v):
    return '' if v is None else str(v)


def date(v):
    if isinstance(v, datetime):
        return v.date()
    for fmt in ('%m/%d/%Y', '%Y-%m-%d', '%m/%d/%y'):
        try:
            return datetime.strptime(text(v).strip(), fmt).date()
        except ValueError:
            pass
    return None


def cents(v):
    s = text(v).strip().replace('$', '').replace(',', '')
    if not s:
        return None
    if s.startswith('(') and s.endswith(')'):
        s = '-' + s[1:-1]
    d = Decimal(s) * 100
    if not d.is_finite() or abs(d - d.to_integral_value()) > Decimal('0.00001'):
        raise ValueError('Invalid monetary value: ' + s)
    return int(d.to_integral_value())


def acct_key(name):
    parenthesized = re.findall(r'\((\d{4})\)', name)
    if parenthesized:
        return parenthesized[0]
    store = re.search(r'STORE_\d+_(\d{4})_', name, re.I)
    if store:
        return store.group(1)
    hits = re.findall(r'(?<!\d)(\d{4})(?!\d)', name)
    return hits[0] if hits else re.sub(r'[^a-z0-9]', '', name.lower())


def account_type(filename):
    if re.search(r'amex|bonvoy|delta|credit.card', filename, re.I):
        return 'Card (filename evidence)'
    if 'COHEE' in filename.upper():
        return 'Unverified account type; excluded from bank-pair shortlist'
    return 'Bank (filename evidence; verify)'


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    sheets = {}

    def sheet(name, headers):
        s = wb.create_sheet(name)
        s.append(headers)
        sheets[name] = s
        return s

    def append(s, values):
        # All supplied text is literal, including strings beginning with '='.
        s.append(values)
        for col in range(1, len(values) + 1):
            c = s.cell(s._current_row, col)
            if c.data_type == 'f':
                c.data_type = 's'

    instructions = sheet('Start Here', ['Topic', 'Explanation'])
    notes = [
        ('Scope', 'Augusta + NGASW; supplied May–August 2026 records; proposals only; no QBO writes.'),
        ('Workflow', 'Source Inventory > Account Registry > All Transactions > Candidate Pairs > Review Decisions > Exceptions.'),
        ('Source preservation', 'Sources are read-only. Workbook rows retain file and row/page references. Output contains confidential banking data; keep local.'),
        ('Currency', 'Not supplied in raw CSVs. Currency is UNVERIFIED; do not approve pairs until both account currencies are verified.'),
        ('Account ownership', 'Company inferred from source folder; account identifier inferred from filename. Verify the Account Registry before approving.'),
        ('Duplicates', 'Identical raw bank/date/amount/description rows are flagged, never silently deleted. They may be genuine repeat payments.'),
        ('Source linkage', 'Categorized and ledger records remain separate evidence. Date/account/amount links are suggestions and can be non-unique.'),
        ('Candidate rule', 'Opposite signs, equal absolute amount, different company, within 3 calendar days. No pair is confirmed automatically.'),
        ('Ambiguity', 'Alternative cross-company candidates and same-company counterparts are counted. Amount/date alone is weak evidence.'),
        ('Chronology', 'May–June development; July test; August holdout. Supplied reference rules already use later months, so this is not a blind experiment.'),
        ('Purpose', 'Transfer identification does not determine advance, settlement, reimbursement or other purpose. Proposed accounting remains blank pending review.'),
        ('Statements', 'Extracted PDF text is reference evidence, not parsed or reconciled statement transactions. Review page references; scanned pages may need OCR.'),
        ('Reconciliation', 'Summary is source inventory and candidate coverage, not a reconciled intercompany balance or validated matching accuracy.'),
        ('Rebuild', 'Run python excel_pilot/build_pilot.py. Rebuild replaces generated workbook; save accountant decisions in a separate copy first.'),
    ]
    for row in notes:
        append(instructions, row)
    inventory = sheet('Source Inventory', ['Source ID', 'Company', 'Role', 'Path', 'SHA256', 'Status', 'Rows or pages', 'Note'])
    registry = sheet('Account Registry', ['Company', 'Account key', 'Raw filename', 'May rows', 'June rows', 'July rows', 'August rows', 'Currency', 'Ownership status', 'Account type'])
    txs = sheet('All Transactions', ['Transaction ID', 'Company', 'Account key', 'Date', 'Signed amount', 'Description', 'Currency', 'Source ID', 'Source row', 'Duplicate group size', 'Cross-company alternatives', 'Same-company alternatives', 'Ledger exact-key hits', 'Ledger row references', 'Categorized date/account hits', 'Review status'])
    cats = sheet('Categorized Evidence', ['Evidence ID', 'Company', 'Account key', 'Date', 'Original amount', 'Spent', 'Received', 'Description', 'Payee', 'Recorded action', 'Rule', 'Source ID', 'Source row', 'Raw date/account hits'])
    ledger = sheet('Ledger Evidence', ['Evidence ID', 'Company', 'Date', 'Type', 'Account', 'Account key', 'Signed amount', 'Counter-account', 'Payee', 'Memo', 'Class', 'Source ID', 'Source row'])
    details = sheet('Company Details', ['Source ID', 'Company', 'Sheet', 'Source row', 'Original cells JSON'])
    rules = sheet('Existing Rule Reference', ['Source ID', 'Sheet', 'Source row', 'Original cells JSON', 'Use'])
    pdfs = sheet('Statement Text', ['Source ID', 'Company', 'Month folder', 'Page', 'Part', 'Extracted text', 'Status'])
    archive_sheet = sheet('Archive Contents', ['Archive source ID', 'Member name', 'SHA256', 'Existing matching source', 'Status'])
    coverage_sheet = sheet('Statement Coverage', ['Company', 'Statement account suffix', 'Month', 'Source ID', 'Raw rows for account/month', 'Status'])
    exceptions = sheet('Exceptions', ['Type', 'Reference', 'Company', 'Detail', 'Required action'])
    sources = []
    for co, folder in COMPANIES.items():
        sources += [(co, p) for p in (DATA / folder).rglob('*') if p.is_file() and p.name.lower() != 'thumbs.db']
        sources += [(co, p) for p in (DATA / 'Bank Statements' / co).rglob('*') if p.is_file() and p.name.lower() != 'thumbs.db']
    sources += [('Reference', p) for p in (ROOT / 'Rules').rglob('*') if p.is_file() and not p.name.startswith(('.~', '~$'))]
    pdf_hashes = {hashlib.sha256(p.read_bytes()).hexdigest(): str(p.relative_to(ROOT)) for p in DATA.rglob('*.pdf')}
    raw = []
    cat_records = []
    ledger_index = defaultdict(list)
    accounts = defaultdict(Counter)
    source_errors = []
    statement_coverage = []
    for idx, (co, p) in enumerate(sorted(sources, key=lambda x: str(x[1])), 1):
        sid = f'S{idx:04}'
        rel = str(p.relative_to(ROOT))
        parents = [x.name for x in p.parents]
        role = ('Statement' if 'Bank Statements' in parents else 'Reference rules' if 'Rules' in parents else
                'Raw transactions' if any(x in parents for x in ('Raw Transactions', 'NGASW - Raw Entries')) else
                'Categorized transactions' if any('categori' in x.lower() for x in parents) else 'Company detail')
        status, count, note = 'Read', 0, ''
        try:
            if p.suffix.lower() == '.pdf':
                suffix = re.search(r'(\d{4})\.pdf$', p.name, re.I)
                month = re.search(r'\d+', p.parent.name)
                if suffix and month:
                    statement_coverage.append((co, suffix.group(1), int(month.group()), sid))
                reader = PdfReader(p)
                count = len(reader.pages)
                for page_no, page in enumerate(reader.pages, 1):
                    extracted = page.extract_text() or ''
                    if len(extracted.strip()) < 50:
                        append(exceptions, ['PDF needs visual/OCR review', sid, co, f'Page {page_no}', 'Inspect original PDF; text may be incomplete'])
                    for start in range(0, max(1, len(extracted)), 30000):
                        append(pdfs, [sid, co, p.parent.name, page_no, start // 30000 + 1, extracted[start:start + 30000], 'Extracted; not reconciled'])
                note = 'Text only; transaction parsing and statement reconciliation pending'
            elif p.suffix.lower() == '.zip':
                with zipfile.ZipFile(p) as archive:
                    for member in archive.infolist():
                        if member.is_dir():
                            continue
                        count += 1
                        digest = hashlib.sha256(archive.read(member)).hexdigest()
                        existing = pdf_hashes.get(digest, '')
                        append(archive_sheet, [sid, member.filename, digest, existing, 'Byte-identical existing PDF; not counted twice' if existing else 'Unresolved archive member'])
                        if not existing:
                            append(exceptions, ['Unresolved archive member', sid, co, member.filename, 'Extract and inspect before acceptance'])
                note = 'Archive members compared against all supplied PDFs; archive location does not establish company ownership'
            elif p.suffix.lower() in ('.csv', '.xlsx', '.xls'):
                for title, rows in read_rows(p):
                    count += len(rows)
                    if role == 'Raw transactions':
                        headers = [text(x) for x in rows[0]]
                        for rn, values in enumerate(rows[1:], 2):
                            r = dict(zip(headers, values))
                            d = date(r.get('Date'))
                            if not d:
                                raise ValueError(f'Unparseable raw date, row {rn}')
                            amt = cents(r.get('Amount'))
                            if amt is None:
                                raise ValueError(f'Missing raw amount, row {rn}')
                            key = acct_key(p.stem)
                            t = {'id': f'T{len(raw)+1:05}', 'co': co, 'key': key, 'date': d, 'cents': amt, 'desc': text(r.get('Description')), 'sid': sid, 'row': rn, 'filename': p.name}
                            raw.append(t)
                            accounts[(co, key, p.name)][d.month] += 1
                    elif role == 'Categorized transactions':
                        headers = [text(x) for x in rows[0]]
                        for rn, values in enumerate(rows[1:], 2):
                            r = {k.lower(): v for k, v in zip(headers, values)}
                            cat_records.append([f'C{len(cat_records)+1:05}', co, acct_key(p.stem), date(r.get('date')), r.get('amount'), r.get('spent'), r.get('received'), r.get('description', r.get('bank description')), r.get('payee', r.get('from/to')), r.get('added or matched', r.get('transaction posted')), r.get('rule'), sid, rn])
                    elif role == 'Reference rules':
                        for rn, values in enumerate(rows, 1):
                            append(rules, [sid, title, rn, json.dumps(values, default=str, ensure_ascii=False), 'Historical reference; not approved for intercompany automation'])
                    else:
                        header = next((i for i, r in enumerate(rows) if 'Transaction type' in r and 'Date' in r), None)
                        if header is not None:
                            for rn, values in enumerate(rows[header+1:], header+2):
                                r = dict(zip(rows[header], values))
                                d = date(r.get('Date'))
                                if not d:
                                    continue
                                account = text(r.get('Account full name', r.get('Account name')))
                                amt = cents(r.get('Amount'))
                                lid = f'L{ledger._current_row:05}'
                                append(ledger, [lid, co, d, r.get('Transaction type'), account, acct_key(account), amt / 100 if amt is not None else None, r.get('Split'), r.get('Name'), r.get('Memo'), r.get('Store full name'), sid, rn])
                                ledger_index[(co, acct_key(account), d, amt)].append(lid)
                        for rn, values in enumerate(rows, 1):
                            append(details, [sid, co, title, rn, json.dumps(values, default=str, ensure_ascii=False)])
            else:
                status = 'Class screenshot visually transcribed'
                note = 'Visible class names recorded in Class Reference; account-to-class mapping still requires verification'
                append(exceptions, ['Class mapping verification', sid, co, p.name, 'Verify account-to-class mapping; screenshot only establishes visible class names'])
        except Exception as exc:
            status = 'Extraction error'
            note = str(exc)
            source_errors.append((sid, note))
            append(exceptions, ['Extraction error', sid, co, note, 'Resolve before final acceptance'])
        append(inventory, [sid, co, role, rel, hashlib.sha256(p.read_bytes()).hexdigest(), status, count, note])
        inventory.cell(inventory._current_row, 4).hyperlink = p.resolve().as_uri()

    dup = Counter((t['co'], t['key'], t['date'], t['cents'], t['desc']) for t in raw)
    date_account = Counter((t['co'], t['key'], t['date']) for t in raw)
    cat_index = Counter((r[1], r[2], r[3]) for r in cat_records)
    for r in cat_records:
        append(cats, r + [date_account[(r[1], r[2], r[3])]])
    for (co, key, filename), months in sorted(accounts.items()):
        append(registry, [co, key, filename, *[months[m] for m in (5, 6, 7, 8)], 'UNVERIFIED', 'Inferred from source folder; verify', account_type(filename)])
    for co, key, month, sid in statement_coverage:
        n = sum(months[month] for (owner, account, _), months in accounts.items() if owner == co and account == key)
        status = 'Account/month present in raw exports; totals not reconciled' if n else 'No corresponding raw account/month'
        append(coverage_sheet, [co, key, month, sid, n, status])
        if not n:
            append(exceptions, ['Statement/raw coverage gap', sid, co, f'Account suffix {key}, month {month}', 'Determine whether account export is missing or outside intended scope'])
    amount_index = defaultdict(list)
    for t in raw:
        amount_index[t['cents']].append(t)
    cross = Counter()
    same = Counter()
    proposed = []
    for a in raw:
        if a['cents'] >= 0:
            continue
        for b in amount_index[-a['cents']]:
            days = abs((b['date'] - a['date']).days)
            if days > 3:
                continue
            if a['co'] == b['co']:
                if a['key'] != b['key']:
                    same[a['id']] += 1
                    same[b['id']] += 1
                continue
            if not all(account_type(t['filename']).startswith('Bank') for t in (a,b)):
                continue
            cross[a['id']] += 1
            cross[b['id']] += 1
            proposed.append((a, b, days))
    pairs = sheet('Candidate Pairs', ['Pair ID', 'Outgoing ID', 'Sending company', 'Sending account', 'Out date', 'Out description', 'Incoming ID', 'Receiving company', 'Receiving account', 'In date', 'In description', 'Amount', 'Date gap days', 'Outgoing alternatives', 'Incoming alternatives', 'Same-company alternatives', 'Evidence', 'Assessment', 'Phase', 'Currency verification', 'Purpose', 'Sender account treatment', 'Receiver account treatment', 'Outgoing account hints', 'Incoming account hints', 'Reference assessment'])
    review = sheet('Review Decisions', ['Pair ID', 'Decision', 'Reviewer', 'Review date', 'Purpose', 'Sender ledger account', 'Receiver ledger account', 'Notes', 'Conflict warning', 'Outgoing ID', 'Incoming ID'])
    for a, b, days in proposed:
        pid = f'P{pairs.max_row:05}'
        alternatives = cross[a['id']] > 1 or cross[b['id']] > 1
        duplicates = max(dup[(t['co'], t['key'], t['date'], t['cents'], t['desc'])] for t in (a, b)) > 1
        own = same[a['id']] + same[b['id']]
        assessment = 'Ambiguous' if alternatives or duplicates or own else 'Unique amount/date candidate; unverified'
        phase = 'May–June development' if max(a['date'], b['date']).month <= 6 else 'July test' if max(a['date'], b['date']).month == 7 else 'August holdout'
        ah = re.findall(r'xxx(\d{4})(?!\d)', a['desc'], re.I)
        bh = re.findall(r'xxx(\d{4})(?!\d)', b['desc'], re.I)
        mismatch = (ah and b['key'] not in ah) or (bh and a['key'] not in bh)
        ref = 'Account hint conflicts with proposed counterpart' if mismatch else 'Reciprocal account hints' if ah and bh else 'One-sided account hint supports counterpart' if ah or bh else 'No explicit account hint; amount/date only'
        if mismatch:
            assessment = 'Conflicting account hint; investigate/reject'
        append(pairs, [pid, a['id'], a['co'], a['key'], a['date'], a['desc'], b['id'], b['co'], b['key'], b['date'], b['desc'], -a['cents']/100, days, cross[a['id']], cross[b['id']], own, 'Equal opposite amounts; date proximity; folder-inferred different owners', assessment, phase, 'UNVERIFIED', '', '', '', ', '.join(ah), ', '.join(bh), ref])
        append(review, [pid, 'Pending', '', '', '', '', '', '', '', a['id'], b['id']])
    for rn in range(2, review.max_row + 1):
        last = review.max_row
        counts = '+'.join(f'COUNTIFS($B$2:$B${last},"Confirmed",${col}$2:${col}${last},{key}{rn})' for col in ('J', 'K') for key in ('J', 'K'))
        review.cell(rn, 9, f'=IF(B{rn}="Confirmed",IF(({counts})>2,"CONFLICT: transaction approved elsewhere","Check source, ownership, currency and purpose"),IF(({counts})>0,"Transaction already used by confirmed pair","Pending review"))')
    class_sheet = sheet('Class Reference', ['Company', 'Class name', 'Source image', 'Status'])
    for co, names, filename in [
        ('Augusta', ['12922','15848','3824','5358','57589','Admin'], 'Augusta Classes.png'),
        ('NGASW', ['14228','26701','32394','45884','55498','62383','7776','Admin'], 'Classes.png'),
    ]:
        for name in names:
            append(class_sheet, [co, name, str((DATA / COMPANIES[co] / filename).relative_to(ROOT)), 'Visually transcribed from supplied screenshot; account mapping requires verification'])
    candidate_rule = sheet('Proposed Rules', ['Rule ID', 'Condition', 'Result', 'Control'])
    for r in [
        ['IC-01', 'Different verified company owners; opposite signs; equal absolute amount; verified same currency; <=3 calendar days', 'Suggest counterpart', 'Currency and ownership currently unverified; review required'],
        ['IC-02', 'Multiple counterparts or repeated identical source rows', 'Ambiguous', 'Never choose a counterpart silently'],
        ['IC-03', 'Same-company alternative exists', 'Possible intrabank/card transfer', 'Verify economic relationship before intercompany classification'],
        ['IC-04', 'No candidate within selected companies', 'Unmatched in pilot', 'Check missing data, date boundaries, fees, splits, JSB or Anderson'],
        ['IC-05', 'Historical category names an intercompany account', 'Purpose/counterparty lead', 'Historical coding alone is not proof of counterpart or correct treatment'],
    ]:
        append(candidate_rule, r)
    for t in raw:
        n = dup[(t['co'], t['key'], t['date'], t['cents'], t['desc'])]
        hits = ledger_index[(t['co'], t['key'], t['date'], t['cents'])]
        append(txs, [t['id'], t['co'], t['key'], t['date'], t['cents']/100, t['desc'], 'UNVERIFIED', t['sid'], t['row'], n, cross[t['id']], same[t['id']], len(hits), ', '.join(hits), cat_index[(t['co'], t['key'], t['date'])], 'Pending'])
        if n > 1:
            append(exceptions, ['Possible duplicate', t['id'], t['co'], f'{n} identical bank/date/amount/description observations', 'Compare original rows; preserve genuine repeats'])
        if not cross[t['id']] and re.search(r'transfer|checking|due to|due from|jsb|anderson|ngasw|augusta', t['desc'], re.I):
            append(exceptions, ['Transfer-like text; no pilot counterpart', t['id'], t['co'], t['desc'], 'Verify same-company transfer, external company, missing period, fees or split'])
    summary = sheet('Reconciliation Summary', ['Company', 'Raw rows', 'May', 'June', 'July', 'August', 'Rows with cross-company candidates', 'Rows without cross-company candidates', 'Rows in repeated-identity groups', 'Note'])
    for co in COMPANIES:
        ts = [t for t in raw if t['co'] == co]
        months = Counter(t['date'].month for t in ts)
        append(summary, [co, len(ts), *[months[m] for m in (5,6,7,8)], sum(bool(cross[t['id']]) for t in ts), sum(not cross[t['id']] for t in ts), sum(dup[(t['co'],t['key'],t['date'],t['cents'],t['desc'])] > 1 for t in ts), 'Counts before duplicate resolution; not accounting balance reconciliation'])
    dv = DataValidation(type='list', formula1='"Pending,Confirmed,Rejected,Needs investigation"')
    review.add_data_validation(dv)
    if review.max_row > 1:
        dv.add(f'B2:B{review.max_row}')
    for s in wb:
        s.freeze_panes = 'A2'
        s.auto_filter.ref = s.dimensions
        s.sheet_view.showGridLines = False
        for c in s[1]:
            c.fill = PatternFill('solid', fgColor='17365D')
            c.font = Font(color='FFFFFF', bold=True)
            c.alignment = Alignment(wrap_text=True)
        s.row_dimensions[1].height = 32
        for col in s.columns:
            letter = col[0].column_letter
            width = min(65, max(14, max(len(text(c.value)) for c in col[:100]) + 2))
            s.column_dimensions[letter].width = width
        for row in s.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, (datetime, __import__('datetime').date)):
                    c.number_format = 'yyyy-mm-dd'
        s.print_options.horizontalCentered = True
    path = OUT / 'Augusta_NGASW_Intercompany_Review.xlsx'
    format_review(wb)
    wb.save(path)
    # Verify serialized output and traceability, not just in-memory values.
    check = openpyxl.load_workbook(path, read_only=True, data_only=False)
    assert check['All Transactions'].max_row - 1 == 7016
    assert check['Candidate Pairs'].max_row == check['Review Decisions'].max_row
    assert len({t['id'] for t in raw}) == len(raw)
    assert all(a['co'] != b['co'] and a['cents'] == -b['cents'] and days <= 3 for a,b,days in proposed)
    assert not any(c.data_type == 'f' and not (s.title == 'Review Decisions' and c.column == 9) for s in check for row in s for c in row)
    metrics = {'source_files': len(sources), 'raw_transactions': len(raw), 'categorized_rows': len(cat_records), 'ledger_rows': ledger.max_row-1, 'candidate_pairs': len(proposed), 'exceptions': exceptions.max_row-1, 'extraction_errors': source_errors, 'sheets': {s.title:s.max_row-1 for s in check}}
    check.close()
    (OUT / 'build_validation.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    print(json.dumps(metrics, indent=2))


if __name__ == '__main__':
    run()
