# %% Imports
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import csv
import hashlib
import json
import re
import sqlite3
import sys
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from IPython.display import display, Markdown, FileLink

pd.set_option('display.max_rows', 12)
pd.set_option('display.max_colwidth', 65)

# %% Parameters
# Edit this cell for a different company, set of exports, or output folder.
PROJECT_ROOT = next((p for p in [Path.cwd(), *Path.cwd().parents]
                     if (p / 'Accu_VBO').exists()), Path.cwd())
DATA_ROOT = PROJECT_ROOT / 'Accu_VBO' / 'VBO' / 'Raw Data from QBO'
FOCUS_COMPANY = 'NGASW'
COMPANY_INPUTS = {
    'NGASW': [DATA_ROOT / '02. NGASW' / 'NGASW - Raw Entries'],
    'Augusta': [DATA_ROOT / '01. Augusta' / 'Raw Transactions'],
    'Anderson': [DATA_ROOT / '03. Anderson' / 'Raw Transactions'],
    'JSB': [DATA_ROOT / '04. JSB' / 'Raw Transactions'],
}
DATE_WINDOW_DAYS = 2
OUTPUT_ROOT = PROJECT_ROOT / 'excel_pilot' / 'output' / 'notebook_runs'
REVIEWED_DECISIONS_FILE = None  # e.g. PROJECT_ROOT / 'reviewed_copy.xlsx'
# Optional date boundaries. None preserves all supplied dates, including coverage gaps.
DATE_FROM = None  # '2026-05-01'
DATE_TO = None    # '2026-08-31'
# Prefer explicit metadata. Keys are (company, filename), including extension.
# Example: ('NGASW', 'SMALL_BUSINESS_CHECKING_5354_5.csv'):
#          {'account': '5354', 'account_type': 'Bank', 'currency': 'USD'}
ACCOUNT_OVERRIDES = {}
# Evidence rules annotate candidates. They NEVER approve, select or remove a pair.
EVIDENCE_RULES = [
    {'name': 'Transfer wording', 'pattern': r'transfer|due\s*(?:to|from)',
     'note': 'Description contains transfer wording; verify both sides.'},
]
assert isinstance(DATE_WINDOW_DAYS, int) and 0 <= DATE_WINDOW_DAYS <= 31
assert FOCUS_COMPANY in COMPANY_INPUTS and len(COMPANY_INPUTS) >= 2
for rule in EVIDENCE_RULES:
    re.compile(rule['pattern'], re.I)
print(f'Focus: {FOCUS_COMPANY}; other companies: {", ".join(c for c in COMPANY_INPUTS if c != FOCUS_COMPANY)}')
print(f'Exact opposite amounts; date window: ±{DATE_WINDOW_DAYS} calendar days')

# %% Input helpers
def normalize_header(value):
    return re.sub(r'[^a-z0-9]', '', str(value or '').lower())


def parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if hasattr(value, 'year') and hasattr(value, 'month'):
        return value
    for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%m/%d/%y'):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f'Unrecognized date {value!r}; expected ISO or US month/day/year')


def parse_cents(value):
    s = str(value or '').strip().replace('$', '').replace(',', '')
    if not s:
        return None
    if s.startswith('(') and s.endswith(')'):
        s = '-' + s[1:-1]
    amount = Decimal(s)
    scaled = amount * 100
    if not amount.is_finite() or abs(scaled-scaled.to_integral_value()) > Decimal('0.00001'):
        raise ValueError('Amount is not finite or has more than two decimal places')
    return int(scaled.to_integral_value())


def inferred_account(company, filename):
    stem = re.sub(r'^(RUN1_MayJunJul_|RUN2_Aug_|SepOct_)', '', Path(filename).stem, flags=re.I)
    parenthesized = re.findall(r'\((\d{4})\)', stem)
    store = re.search(r'STORE_\d+_(\d{4})_', stem, re.I)
    tokens = re.findall(r'(?<!\d)(\d{4})(?!\d)', stem)
    account = (parenthesized[0] if parenthesized else store.group(1) if store else
               tokens[-1] if company in ('JSB','Anderson') and tokens else
               tokens[0] if tokens else normalize_header(stem))
    kind = 'Card' if re.search(r'amex|bonvoy|delta|credit.card', stem, re.I) else 'Unknown' if 'COHEE' in stem.upper() else 'Bank'
    return account, kind


def tables_from_file(path):
    if path.suffix.lower() == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as handle:
            yield 'CSV', list(csv.reader(handle))
    elif path.suffix.lower() in ('.xlsx','.xls'):
        for title, frame in pd.read_excel(path, sheet_name=None, header=None, dtype=object).items():
            yield title, frame.where(frame.notna(), None).values.tolist()
    else:
        raise ValueError('Only normalized raw CSV/XLSX/XLS exports are accepted, not PDFs or ZIP files')


# %% Input discovery and validation
def discover_files(inputs):
    found, owners = [], {}
    for company, locations in inputs.items():
        for location in locations:
            p = Path(location).expanduser().resolve()
            if not p.exists():
                raise FileNotFoundError(f'Missing input for {company}: {p}')
            paths = sorted(x for x in p.rglob('*') if x.suffix.lower() in ('.csv','.xlsx','.xls')) if p.is_dir() else [p]
            for f in paths:
                if f.name.startswith(('~$', '.~')):
                    continue
                if f in owners and owners[f] != company:
                    raise ValueError(f'Same input assigned to multiple companies: {f}')
                if f not in owners:
                    owners[f] = company
                    found.append((company, f))
    if set(inputs) != {c for c,p in found}:
        raise ValueError('Every configured company must have at least one readable input file')
    return found


def load_transactions(inputs):
    rows, inventory, errors, excluded = [], [], [], []
    start = parse_date(DATE_FROM) if DATE_FROM else None
    end = parse_date(DATE_TO) if DATE_TO else None
    if start and end and start > end:
        raise ValueError('DATE_FROM must be before DATE_TO')
    for company, path in discover_files(inputs):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        imported = 0
        for sheet, data in tables_from_file(path):
            header_index = next((i for i,r in enumerate(data[:20]) if
                'date' in [normalize_header(x) for x in r] and
                any(normalize_header(x) in ('description','bankdescription') for x in r)), None)
            if header_index is None:
                errors.append({'file':str(path),'sheet':sheet,'row':0,'error':'No raw-transaction header found'})
                continue
            headers = [normalize_header(x) for x in data[header_index]]
            nonempty = [h for h in headers if h]
            if len(nonempty) != len(set(nonempty)):
                errors.append({'file':str(path),'sheet':sheet,'row':header_index+1,'error':'Duplicate column names'})
                continue
            for source_row, values in enumerate(data[header_index+1:], header_index+2):
                if not any(v is not None and str(v).strip() for v in values):
                    continue
                try:
                    r = dict(zip(headers, values))
                    day = parse_date(r.get('date'))
                    amount = parse_cents(r.get('amount')) if 'amount' in r else (parse_cents(r.get('received')) or 0)-(parse_cents(r.get('spent')) or 0)
                    if amount is None or amount == 0:
                        raise ValueError('A nonzero signed amount is required')
                    description = str(r.get('description',r.get('bankdescription')) or '').strip()
                    if not description:
                        raise ValueError('Description is empty')
                    inferred, kind = inferred_account(company,path.name)
                    override = ACCOUNT_OVERRIDES.get((company,path.name),{})
                    account = str(override.get('account',r.get('bankcode') or r.get('account') or inferred))
                    kind = override.get('account_type',r.get('accounttype') or kind)
                    if kind not in ('Bank','Card','Unknown'):
                        raise ValueError('Account type must be Bank, Card or Unknown')
                    currency = str(override.get('currency',r.get('currency') or '')).strip().upper()
                    identity = [company,account,str(day),amount,description]
                    # Content identity plus file/sheet/row keeps genuine identical rows visible.
                    tid = hashlib.sha256(json.dumps([identity,path.name,sheet,source_row],sort_keys=True).encode()).hexdigest()[:20]
                    t = {'id':tid,'company':company,'account':account,'date':day,'cents':amount,'description':description,
                         'account_type':kind,'currency':currency,'metadata_status':'Explicit override' if override else 'Inferred/read from source; verify',
                         'file':str(path),'sheet':sheet,'source_row':source_row,'file_sha256':digest,'identity':tuple(identity)}
                    if (start and day < start) or (end and day > end):
                        excluded.append({'id':tid,'company':company,'reason':'Outside configured date range'})
                    else:
                        rows.append(t); imported += 1
                except (ValueError,InvalidOperation,TypeError) as exc:
                    errors.append({'file':str(path),'sheet':sheet,'row':source_row,'error':str(exc)})
        inventory.append({'company':company,'file':str(path),'sha256':digest,'included_rows':imported})
    if errors:
        OUTPUT_ROOT.mkdir(parents=True,exist_ok=True)
        error_file = OUTPUT_ROOT / 'input_validation_errors.csv'
        pd.DataFrame(errors).to_csv(error_file,index=False)
        raise ValueError(f'{len(errors)} input errors; no matching run exported. See {error_file}')
    if not rows or not any(t['company']==FOCUS_COMPANY for t in rows):
        raise ValueError('No focus-company transactions remain after filtering')
    if len({t['id'] for t in rows}) != len(rows):
        raise ValueError('Transaction identity collision; use distinct filenames or explicit account identifiers')
    counts = Counter(t['identity'] for t in rows)
    for t in rows:
        t['duplicate_count'] = counts[t['identity']]
    return rows, inventory, excluded

# %% Load and profile
transactions, source_inventory, date_exclusions = load_transactions(COMPANY_INPUTS)
by_id = {t['id']:t for t in transactions}
focus = [t for t in transactions if t['company']==FOCUS_COMPANY]
profile = pd.DataFrame([{'Company':c,'Rows':len(ts),'First date':min(t['date'] for t in ts),'Last date':max(t['date'] for t in ts),
                         'Bank accounts':len({t['account'] for t in ts if t['account_type']=='Bank'}),
                         'Rows with repeated identity':sum(t['duplicate_count']>1 for t in ts),
                         'Rows with unknown currency':sum(not t['currency'] for t in ts)}
                        for c in COMPANY_INPUTS if (ts:=[t for t in transactions if t['company']==c])])
display(profile)
print(f'{len(source_inventory)} input files; {len(focus):,} focus-company rows; {len(date_exclusions):,} rows excluded by date.')

# %% Matching rules
def possible_pairs(rows, focus_company, phase, window, eliminated=None):
    eliminated = eliminated or set()
    by_amount = defaultdict(list)
    for t in rows:
        if t['account_type']=='Bank' and t['id'] not in eliminated:
            by_amount[t['cents']].append(t)
    pairs = []
    for a in rows:
        if a['company']!=focus_company or a['account_type']!='Bank' or a['id'] in eliminated:
            continue
        for b in by_amount[-a['cents']]:
            if abs((a['date']-b['date']).days)>window:
                continue
            if phase=='Interbank' and not (a['cents']<0 and b['company']==focus_company and a['account']!=b['account']):
                continue
            if phase=='Intercompany' and b['company']==focus_company:
                continue
            if a['currency'] and b['currency'] and a['currency']!=b['currency']:
                continue
            ah=re.findall(r'(?<!x)xxx(\d{4})(?!\d)',a['description'],re.I)
            bh=re.findall(r'(?<!x)xxx(\d{4})(?!\d)',b['description'],re.I)
            hint='Conflicting account hint' if (ah and b['account'] not in ah) or (bh and a['account'] not in bh) else 'Reciprocal account hints' if ah and bh else 'One-sided account hint' if ah or bh else 'No account hint'
            annotations=[rule['name']+': '+rule['note'] for rule in EVIDENCE_RULES if re.search(rule['pattern'],a['description']+' '+b['description'],re.I)]
            pid=phase[:2].upper()+'-'+hashlib.sha256((phase+'|'+a['id']+'|'+b['id']).encode()).hexdigest()[:18]
            pairs.append({'pair_id':pid,'stage':phase,'a':a['id'],'b':b['id'],'gap':abs((a['date']-b['date']).days),
                          'hint':hint,'rules':'; '.join(annotations),'decision':'Pending','status':'Suggestion',
                          'currency_check':'Same declared currency' if a['currency'] and b['currency'] else 'Currency unknown - verify'})
    degree=Counter(tid for p in pairs for tid in (p['a'],p['b']))
    for p in pairs:
        p['a_options']=degree[p['a']];p['b_options']=degree[p['b']]
        p['ambiguity']='Multiple options' if max(p['a_options'],p['b_options'])>1 else 'Single option'
    return pairs


def load_reviewed_decisions(path):
    if not path:
        return {}
    path=Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    frames=[pd.read_csv(path,dtype=str).fillna('')] if path.suffix.lower()=='.csv' else list(pd.read_excel(path,sheet_name=['Step 1 Interbank','Step 2 Intercompany'],dtype=str).values())
    decisions={}
    for frame in frames:
        frame=frame.fillna('');frame.columns=[normalize_header(c) for c in frame.columns]
        if not {'pairid','decision'}.issubset(frame.columns):
            raise ValueError('Decision inputs require Pair ID and Decision columns')
        for _,r in frame.iterrows():
            decision=r['decision'].strip() or 'Pending'
            if decision not in ('Pending','Confirmed','Rejected','Needs investigation'):
                raise ValueError(f'Invalid decision {decision!r}')
            pid=r['pairid']
            if pid in decisions and decisions[pid]!=decision:
                raise ValueError(f'Conflicting decisions for {pid}')
            decisions[pid]=decision
    return decisions


def apply_decisions(pairs, decisions, blocked=None, cross_stage=None):
    blocked=blocked or set()
    cross_stage=cross_stage or set()
    for p in pairs:p['decision']=decisions.get(p['pair_id'],'Pending')
    confirmed_degree=Counter(tid for p in pairs if p['decision']=='Confirmed' for tid in (p['a'],p['b']))
    eliminated=set()
    for p in pairs:
        if p['decision']=='Rejected':p['status']='Rejected'
        elif p['decision']=='Confirmed':
            if any(confirmed_degree[x]>1 for x in (p['a'],p['b'])):p['status']='CONFLICT - transaction reused'
            elif any(x in cross_stage for x in (p['a'],p['b'])):p['status']='CONFLICT - confirmed in both stages'
            elif any(by_id[x]['duplicate_count']>1 for x in (p['a'],p['b'])):p['status']='CONFLICT - repeated source identity'
            elif p['a'] in blocked:p['status']='CONFLICT - resolve interbank options first'
            else:
                p['status']='Confirmed'
                eliminated.update((p['a'],p['b']))
        else:p['status']='Suggestion - '+p['ambiguity'].lower()
    for p in pairs:
        if p['decision'] not in ('Confirmed','Rejected'):
            if any(x in eliminated for x in (p['a'],p['b'])):p['status']='Eliminated by another confirmed pair'
            elif p['a'] in blocked:p['status']='Hold - resolve interbank options first'
    return eliminated

reviewed_decisions=load_reviewed_decisions(REVIEWED_DECISIONS_FILE)

# %% Stage 1
interbank_pairs=possible_pairs(transactions,FOCUS_COMPANY,'Interbank',DATE_WINDOW_DAYS)
stage2_audit_pairs=possible_pairs(transactions,FOCUS_COMPANY,'Intercompany',DATE_WINDOW_DAYS)
reviewed_intercompany_ids={tid for p in stage2_audit_pairs if reviewed_decisions.get(p['pair_id'])=='Confirmed' for tid in (p['a'],p['b'])}
eliminated_interbank=apply_decisions(interbank_pairs,reviewed_decisions,cross_stage=reviewed_intercompany_ids)
unresolved_interbank_ids={tid for p in interbank_pairs if p['decision']!='Rejected' and p['status'] not in ('Confirmed','Eliminated by another confirmed pair')
                         for tid in (p['a'],p['b']) if tid not in eliminated_interbank}
display(pd.DataFrame(Counter(p['status'] for p in interbank_pairs).items(),columns=['Interbank status','Candidate pairs']))
print(f'{len(interbank_pairs):,} interbank options; {len(eliminated_interbank):,} transaction legs eliminated by valid reviewed confirmations.')

# %% Stage 2
intercompany_pairs=possible_pairs(transactions,FOCUS_COMPANY,'Intercompany',DATE_WINDOW_DAYS,eliminated_interbank)
eliminated_intercompany=apply_decisions(intercompany_pairs,reviewed_decisions,unresolved_interbank_ids)
all_pairs=interbank_pairs+intercompany_pairs
current_pair_ids={p['pair_id'] for p in all_pairs}
orphan_decisions=[{'Pair ID':pid,'Decision':decision,'Issue':'Pair is absent under the current inputs, filters, or earlier-stage eliminations'}
                  for pid,decision in reviewed_decisions.items() if pid not in current_pair_ids and decision!='Pending']
display(pd.DataFrame(Counter(by_id[p['b']]['company'] for p in intercompany_pairs).items(),columns=['Counterpart company','Candidate pairs']))
display(pd.DataFrame(Counter(p['status'] for p in intercompany_pairs).items(),columns=['Intercompany status','Candidate pairs']))

# %% Review tables
def pair_table(pairs):
    columns=['Pair ID','Stage','Focus ID','Focus company','Focus account','Focus date','Focus description','Focus amount',
             'Other ID','Other company','Other account','Other date','Other description','Other amount','Date gap',
             'Focus options','Other options','Decision','Status','Account hints','Currency check','Evidence rules','Reviewer notes']
    out=[]
    for p in pairs:
        a,b=by_id[p['a']],by_id[p['b']]
        out.append([p['pair_id'],p['stage'],a['id'],a['company'],a['account'],a['date'],a['description'],a['cents']/100,
                    b['id'],b['company'],b['account'],b['date'],b['description'],b['cents']/100,p['gap'],p['a_options'],p['b_options'],
                    p['decision'],p['status'],p['hint'],p['currency_check'],p['rules'],''])
    return pd.DataFrame(out,columns=columns)

ib_table,ic_table=pair_table(interbank_pairs),pair_table(intercompany_pairs)
options_ib=Counter(tid for p in interbank_pairs for tid in (p['a'],p['b']))
options_ic=Counter(p['a'] for p in intercompany_pairs)
conflicts={tid for p in all_pairs if p['status'].startswith('CONFLICT') for tid in (p['a'],p['b'])}
review_rows=[]
for t in focus:
    tid=t['id']
    queue=('CONFLICT - review decisions' if tid in conflicts else 'Resolved - interbank confirmed' if tid in eliminated_interbank else
           'Resolved - intercompany confirmed' if tid in eliminated_intercompany else 'Resolve repeated source rows' if t['duplicate_count']>1 else
           'Card or account type review' if t['account_type']!='Bank' else 'Step 1 - review interbank' if tid in unresolved_interbank_ids else
           'Step 2 - review intercompany' if any(p['a']==tid and p['status'].startswith(('Suggestion','Hold')) for p in intercompany_pairs) else 'No remaining counterpart - investigate')
    review_rows.append({'Transaction ID':tid,'Company':t['company'],'Account':t['account'],'Date':t['date'],
                        'Description':t['description'],'Signed amount':t['cents']/100,'Interbank options':options_ib[tid],
                        'Intercompany options':options_ic[tid],'Queue':queue,'Repeated identity rows':t['duplicate_count'],
                        'Account type':t['account_type'],'Currency':t['currency'] or 'Unknown','Source file':t['file'],'Source row':t['source_row']})
review_table=pd.DataFrame(review_rows)
display(review_table.groupby('Queue',dropna=False).size().rename('Focus transaction rows').to_frame())
display(review_table[['Transaction ID','Account','Date','Signed amount','Queue']].head(8))

# %% Edge cases
def validate_edge_cases():
    global by_id
    saved=by_id
    def t(tid,co,account,day,amount,currency='USD',duplicate_count=1):
        return {'id':tid,'company':co,'account':account,'date':parse_date(day),'cents':amount,
                'description':'Transfer','account_type':'Bank','currency':currency,'duplicate_count':duplicate_count}
    sample=[t('a','Focus','A','2026-01-10',-10000),t('b','Focus','B','2026-01-08',10000),
            t('c','Focus','C','2026-01-12',10000),t('d','Focus','D','2026-01-13',10000),
            t('x','Other','X','2026-01-10',10000),t('eur','Other','E','2026-01-10',10000,'EUR')]
    try:
        by_id={x['id']:x for x in sample}
        ib=possible_pairs(sample,'Focus','Interbank',2)
        assert {(p['a'],p['b']) for p in ib}=={('a','b'),('a','c')}, 'Keep both ±2 boundaries and exclude day 3'
        assert all(p['ambiguity']=='Multiple options' for p in ib), 'Ties must stay ambiguous'
        ic=possible_pairs(sample,'Focus','Intercompany',2)
        assert len(ic)==1 and ic[0]['b']=='x', 'Known currency mismatch must not pair'
        assert not apply_decisions(ib,{}), 'Suggestions must never eliminate transactions'
        assert not apply_decisions(ib,{p['pair_id']:'Confirmed' for p in ib}), 'Reused source must not be approved twice'
        assert all(p['status'].startswith('CONFLICT') for p in ib)
        assert not apply_decisions(ic,{ic[0]['pair_id']:'Confirmed'},blocked={'a'}), 'Interbank-first gate required'
        assert not apply_decisions(ib,{ib[0]['pair_id']:'Confirmed'},cross_stage={'a'}), 'Cross-stage confirmations must conflict'
        by_id['a']['duplicate_count']=2
        assert not apply_decisions(ib,{ib[0]['pair_id']:'Confirmed'}), 'Repeated source observations need review'
        by_id['a']['duplicate_count']=1
        eliminated=apply_decisions(ib,{ib[0]['pair_id']:'Confirmed'})
        assert eliminated=={'a','b'}
        assert not possible_pairs(sample,'Focus','Intercompany',2,eliminated), 'Confirmed interbank leg must not enter stage 2'
        apply_decisions(ib,{p['pair_id']:'Rejected' for p in ib})
        assert all(p['status']=='Rejected' for p in ib)
    finally:
        by_id=saved
    return 'PASS: ±2 boundaries, ties, currency mismatch, no auto-elimination, reuse, stage order, duplicate sources and rejection'

print(validate_edge_cases())

# %% Independent checks
# SQLite reconstructs the complete amount/date predicate independently of possible_pairs.
db=sqlite3.connect(':memory:')
db.execute('CREATE TABLE tx(id TEXT,co TEXT,account TEXT,dt TEXT,cents INTEGER,bank INTEGER,currency TEXT)')
db.executemany('INSERT INTO tx VALUES(?,?,?,?,?,?,?)',[(t['id'],t['company'],t['account'],str(t['date']),t['cents'],t['account_type']=='Bank',t['currency']) for t in transactions])
db.execute('CREATE INDEX amount_date ON tx(cents,dt)')
db.execute('CREATE TABLE eliminated(id TEXT PRIMARY KEY)')
db.executemany('INSERT INTO eliminated VALUES(?)',[(tid,) for tid in eliminated_interbank])
predicate="SELECT a.id,b.id FROM tx a JOIN tx b ON a.cents=-b.cents AND b.dt BETWEEN date(a.dt,?) AND date(a.dt,?) WHERE a.co=? AND a.bank=1 AND b.bank=1 AND (a.currency='' OR b.currency='' OR a.currency=b.currency)"
parameters=(f'-{DATE_WINDOW_DAYS} days',f'+{DATE_WINDOW_DAYS} days',FOCUS_COMPANY)
expected_ib=set(db.execute(predicate+' AND a.cents<0 AND b.co=a.co AND a.account<>b.account',parameters))
expected_ic=set(db.execute(predicate+' AND b.co<>a.co AND a.id NOT IN (SELECT id FROM eliminated) AND b.id NOT IN (SELECT id FROM eliminated)',parameters))
assert expected_ib=={(p['a'],p['b']) for p in interbank_pairs}
assert expected_ic=={(p['a'],p['b']) for p in intercompany_pairs}
assert len(review_table)==len(focus) and review_table['Transaction ID'].is_unique
assert not (eliminated_interbank & {p['a'] for p in intercompany_pairs})
assert all(p['gap']<=DATE_WINDOW_DAYS and by_id[p['a']]['cents']==-by_id[p['b']]['cents'] for p in all_pairs)
assert len(current_pair_ids)==len(all_pairs)
db.close()
print('PASS: independent SQL pair sets, complete focus population, date/amount checks, unique pair IDs and staged elimination.')

# %% Export helpers
def excel_safe(value):
    return value.isoformat() if hasattr(value,'isoformat') and not isinstance(value,str) else value


def export_workbook(path, tables):
    book=openpyxl.Workbook();book.remove(book.active)
    for title,frame in tables.items():
        s=book.create_sheet(title);s.append(list(frame.columns))
        for values in frame.itertuples(index=False,name=None):
            s.append([excel_safe(v) if not (isinstance(v,float) and pd.isna(v)) else None for v in values])
            for col in range(1,len(values)+1):
                cell=s.cell(s._current_row,col)
                if cell.data_type=='f':cell.data_type='s'
        s.freeze_panes='D2' if title in ('Step 1 Interbank','Step 2 Intercompany') else 'A2'
        s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=False;s.sheet_view.zoomScale=85
        s.row_dimensions[1].height=40
        for cell in s[1]:cell.fill=PatternFill('solid',fgColor='17365D');cell.font=Font(color='FFFFFF',bold=True);cell.alignment=Alignment(wrap_text=True)
        for col in s.columns:
            heading=col[0].value
            width=48 if any(k in str(heading).lower() for k in ('description','note','explanation','status','meaning','instruction')) else 23
            s.column_dimensions[col[0].column_letter].width=width
            if heading in ('Focus amount','Other amount','Signed amount'):
                for cell in col[1:]:cell.number_format='#,##0.00;[Red](#,##0.00)'
        if 'Decision' in frame.columns:
            column=list(frame.columns).index('Decision')+1
            validation=DataValidation(type='list',formula1='"Pending,Confirmed,Rejected,Needs investigation"')
            s.add_data_validation(validation)
            if len(frame):validation.add(f'{openpyxl.utils.get_column_letter(column)}2:{openpyxl.utils.get_column_letter(column)}{len(frame)+1}')
            for rn in range(2,len(frame)+2):s.cell(rn,column).fill=PatternFill('solid',fgColor='FFF2CC')
        if title in ('All Transactions','Source Inventory','Account Registry','Decision Audit'):
            s.sheet_state='hidden'
    book.save(path)
    saved=openpyxl.load_workbook(path,read_only=True)
    assert saved['Company Review'].max_row-1==len(focus)
    assert saved['Step 1 Interbank'].max_row-1==len(interbank_pairs)
    assert saved['Step 2 Intercompany'].max_row-1==len(intercompany_pairs)
    saved.close()

# %% Write output
run_time=datetime.now(timezone.utc)
run_folder=OUTPUT_ROOT/run_time.strftime('run_%Y%m%dT%H%M%S_%fZ')
run_folder.mkdir(parents=True,exist_ok=False)
workbook_path=run_folder/f'{FOCUS_COMPANY}_Interbank_Intercompany_Review.xlsx'
registry=pd.DataFrame([{k:t[k] for k in ('company','account','account_type','currency','metadata_status')} for t in transactions]).drop_duplicates()
normalized=pd.DataFrame([{k:v for k,v in t.items() if k!='identity'} for t in transactions])
exceptions=[]
for t in focus:
    if t['duplicate_count']>1:exceptions.append({'Company':t['company'],'Reference':t['id'],'Issue':'Repeated source identity; not deleted'})
    if t['account_type']!='Bank':exceptions.append({'Company':t['company'],'Reference':t['id'],'Issue':'Excluded from bank-to-bank pairing: '+t['account_type']})
for row in registry.to_dict('records'):
    if not row['currency']:exceptions.append({'Company':row['company'],'Reference':row['account'],'Issue':'Currency unknown; verify'})
exceptions += [{'Company':FOCUS_COMPANY,'Reference':x['Pair ID'],'Issue':x['Issue']} for x in orphan_decisions]
guide=pd.DataFrame([
    ['1','Company Review contains every focus-company raw row. Follow its Queue to Stage 1 or Stage 2.'],
    ['2','Stage 1 checks different bank accounts within the focus company. Stage 2 checks the other companies.'],
    ['3','Equal opposite signed amounts and the configured inclusive date window define every candidate. All ties remain suggestions.'],
    ['4','Description rules and account hints annotate evidence; no pair is approved automatically.'],
    ['5','Edit Decision in the two stage sheets, save a separate copy, set REVIEWED_DECISIONS_FILE in the notebook and rerun.'],
    ['6','This workbook is a snapshot: queues do not recalculate while editing Excel. Rerun the notebook to apply decisions.'],
    ['7','Valid confirmed interbank pairs are eliminated before Stage 2. Pending interbank options hold Stage 2 for that transaction.'],
    ['8','Reused transactions, repeated source identities and premature Stage-2 confirmations are flagged rather than eliminated.'],
    ['9','Raw CSV/XLSX/XLS exports are inputs. Do not combine ledger reports or categorized snapshots as new raw transactions.'],
    ['10','PDF statements and ZIP files need a separate verified conversion. No statement balance reconciliation or QBO posting is performed.'],
    ['11','Currency, ownership, transfer purpose and existing bookkeeping require verification before confirming.'],
    ['12','Empty months are not proof of no activity. Check Source Coverage against expected statement/account periods.'],
],columns=['Step','Instruction'])
coverage_months=[str(p) for p in pd.period_range(DATE_FROM or min(t['date'] for t in transactions),DATE_TO or max(t['date'] for t in transactions),freq='M')]
coverage=pd.DataFrame([{'Company':co,'Account':account,'Month':month,'Raw rows':sum(t['company']==co and t['account']==account and t['date'].strftime('%Y-%m')==month for t in transactions)}
                       for co,account in sorted({(t['company'],t['account']) for t in transactions})
                       for month in coverage_months])
summary=pd.DataFrame([
    ['Focus company',FOCUS_COMPANY],['Focus transaction rows',len(focus)],['All input rows',len(transactions)],
    ['Interbank candidate pairs',len(interbank_pairs)],['Intercompany candidate pairs',len(intercompany_pairs)],
    ['Focus legs resolved by interbank',len(eliminated_interbank)],
    ['Focus legs resolved by intercompany',sum(t['id'] in eliminated_intercompany for t in focus)],
    ['Inclusive date window',f'±{DATE_WINDOW_DAYS} calendar days'],['Automatic approvals',0],
    ['Validation','Independent SQL pair sets and exported row counts passed'],
    ['Statement balances','Not reconciled'],['Excel decision changes','Require notebook rerun; snapshot output'],
],columns=['Metric','Value'])
tables={'Summary':summary,'Guide':guide,'Company Review':review_table,'Step 1 Interbank':ib_table,'Step 2 Intercompany':ic_table,
        'Exceptions':pd.DataFrame(exceptions,columns=['Company','Reference','Issue']),'Source Coverage':coverage,
        'All Transactions':normalized,'Source Inventory':pd.DataFrame(source_inventory),'Account Registry':registry,
        'Applied Rules':pd.DataFrame([
            {'name':'Exact opposite signed amount','pattern':'a.cents == -b.cents','note':'Mandatory; no tolerance, splits or FX'},
            {'name':'Inclusive date window','pattern':f'abs(date_a-date_b) <= {DATE_WINDOW_DAYS}','note':'All tied options retained'},
            {'name':'Interbank first','pattern':'Same company, different Bank accounts','note':'Only valid reviewed confirmations eliminate'},
            {'name':'Intercompany second','pattern':'Focus company versus other configured companies','note':'Unresolved interbank options hold Stage 2'},
            *EVIDENCE_RULES]),'Decision Audit':pd.DataFrame(orphan_decisions,columns=['Pair ID','Decision','Issue'])}
export_workbook(workbook_path,tables)
manifest={'focus_company':FOCUS_COMPANY,'date_window_days':DATE_WINDOW_DAYS,'date_from':DATE_FROM,'date_to':DATE_TO,
          'run_utc':run_time.isoformat(),'input_files':source_inventory,'focus_rows':len(focus),'all_rows':len(transactions),
          'interbank_pairs':len(interbank_pairs),'intercompany_pairs':len(intercompany_pairs),'evidence_rules':EVIDENCE_RULES,
          'reviewed_decisions_file':str(REVIEWED_DECISIONS_FILE) if REVIEWED_DECISIONS_FILE else None,
          'validation':'Passed independent SQL and workbook serialization checks','python':sys.version,'pandas':pd.__version__}
(run_folder/'run_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
readout=f'''# {FOCUS_COMPANY} matching run\n\nFocus rows: {len(focus):,}. All input rows: {len(transactions):,}.\n\nStage 1: {len(interbank_pairs):,} interbank candidate pairs. Stage 2: {len(intercompany_pairs):,} intercompany candidate pairs.\n\nRule: equal opposite signed amount, then ±{DATE_WINDOW_DAYS} calendar days. Alternatives are retained, not auto-approved.\n\nExcel decisions are snapshots: save reviewed decisions and rerun this notebook. Currency, ownership and purpose still require verification. Statement balances are not reconciled.\n'''
(run_folder/'RUN_README.md').write_text(readout,encoding='utf-8')
display(summary)
display(FileLink(str(workbook_path)))
print(f'Excel, manifest and readout saved in: {run_folder}')

# %% Interpretation
display(Markdown(f'''## Run complete

The notebook processed **{len(focus):,} {FOCUS_COMPANY} rows** and searched **{len(transactions):,} raw rows** across the configured companies.

- Stage 1 produced **{len(interbank_pairs):,} interbank options**.
- Stage 2 produced **{len(intercompany_pairs):,} intercompany options** after applying valid reviewed Stage-1 eliminations.
- Both option sets passed an independent SQLite reconstruction.

Open **Summary → Company Review → Step 1 Interbank → Step 2 Intercompany** in the exported workbook.
Multiple candidates—including the same date and amount—remain suggestions. Confirmations are your reviewed decisions, not model predictions.

To apply reviewed decisions, save a separate Excel copy, set `REVIEWED_DECISIONS_FILE`, and **Restart Kernel → Run All**.
This run does not establish accounting purpose, matching accuracy, complete coverage, or reconciled statement balances.
'''))
