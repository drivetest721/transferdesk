"""Shared loaders logic extracted from the validated notebook; no execution on import."""
from .models import InputValidationError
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
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill, Alignment

class LoadersMixin:

    def normalize_header(self, value):
        return re.sub('[^a-z0-9]', '', str(value or '').lower())

    def parse_date(self, value):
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

    def parse_cents(self, value):
        s = str(value or '').strip().replace('$', '').replace(',', '')
        if not s:
            return None
        if s.startswith('(') and s.endswith(')'):
            s = '-' + s[1:-1]
        amount = Decimal(s)
        scaled = amount * 100
        if not amount.is_finite() or abs(scaled - scaled.to_integral_value()) > Decimal('0.00001'):
            raise ValueError('Amount is not finite or has more than two decimal places')
        return int(scaled.to_integral_value())

    def inferred_account(self, company, filename):
        stem = re.sub('^(RUN1_MayJunJul_|RUN2_Aug_|SepOct_)', '', Path(filename).stem, flags=re.I)
        parenthesized = re.findall('\\((\\d{4})\\)', stem)
        store = re.search('STORE_\\d+_(\\d{4})_', stem, re.I)
        tokens = re.findall('(?<!\\d)(\\d{4})(?!\\d)', stem)
        account = parenthesized[0] if parenthesized else store.group(1) if store else tokens[-1] if company in ('JSB', 'Anderson') and tokens else tokens[0] if tokens else self.normalize_header(stem)
        kind = 'Card' if re.search('amex|bonvoy|delta|credit.card', stem, re.I) else 'Unknown' if 'COHEE' in stem.upper() else 'Bank'
        return (account, kind)

    def tables_from_file(self, path):
        if path.suffix.lower() == '.csv':
            with path.open(encoding='utf-8-sig', newline='') as handle:
                yield ('CSV', list(csv.reader(handle)))
        elif path.suffix.lower() in ('.xlsx', '.xls'):
            for title, frame in pd.read_excel(path, sheet_name=None, header=None, dtype=object).items():
                yield (title, frame.where(frame.notna(), None).values.tolist())
        else:
            raise ValueError('Only normalized raw CSV/XLSX/XLS exports are accepted, not PDFs or ZIP files')

    def discover_files(self, inputs):
        found, owners = ([], {})
        for company, locations in inputs.items():
            for location in locations:
                p = Path(location).expanduser().resolve()
                if not p.exists():
                    raise FileNotFoundError(f'Missing input for {company}: {p}')
                paths = sorted((x for x in p.rglob('*') if x.suffix.lower() in ('.csv', '.xlsx', '.xls'))) if p.is_dir() else [p]
                for f in paths:
                    if f.name.startswith(('~$', '.~')):
                        continue
                    if f in owners and owners[f] != company:
                        raise ValueError(f'Same input assigned to multiple companies: {f}')
                    if f not in owners:
                        owners[f] = company
                        found.append((company, f))
        if set(inputs) != {c for c, p in found}:
            raise ValueError('Every configured company must have at least one readable input file')
        return found

    def load_transactions(self, inputs):
        rows, inventory, errors, excluded = ([], [], [], [])
        start = self.parse_date(self.DATE_FROM) if self.DATE_FROM else None
        end = self.parse_date(self.DATE_TO) if self.DATE_TO else None
        if start and end and (start > end):
            raise ValueError('DATE_FROM must be before DATE_TO')
        for company, path in self.discover_files(inputs):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            imported = 0
            for sheet, data in self.tables_from_file(path):
                header_index = next((i for i, r in enumerate(data[:20]) if 'date' in [self.normalize_header(x) for x in r] and any((self.normalize_header(x) in ('description', 'bankdescription') for x in r))), None)
                if header_index is None:
                    errors.append({'file': str(path), 'sheet': sheet, 'row': 0, 'error': 'No raw-transaction header found'})
                    continue
                headers = [self.normalize_header(x) for x in data[header_index]]
                if 'amount' not in headers and not {'spent','received'}.intersection(headers):
                    errors.append({'file':str(path),'sheet':sheet,'row':header_index+1,'field':'amount','error':'Provide a signed Amount column or Spent/Received columns'})
                    continue
                nonempty = [h for h in headers if h]
                if len(nonempty) != len(set(nonempty)):
                    errors.append({'file': str(path), 'sheet': sheet, 'row': header_index + 1, 'error': 'Duplicate column names'})
                    continue
                for source_row, values in enumerate(data[header_index + 1:], header_index + 2):
                    if not any((v is not None and str(v).strip() for v in values)):
                        continue
                    try:
                        r = dict(zip(headers, values))
                        field = 'date'
                        day = self.parse_date(r.get('date'))
                        source = self.input_metadata[str(path.resolve())]
                        if any(self.parse_date(first) <= day <= self.parse_date(last) for first, last in source.excluded_date_ranges):
                            excluded.append({'company':company,'file':str(path),'row':source_row,'reason':'Superseded date coverage from a newer bank statement'})
                            continue
                        field = 'amount'
                        amount = self.parse_cents(r.get('amount')) if 'amount' in r else (self.parse_cents(r.get('received')) or 0) - (self.parse_cents(r.get('spent')) or 0)
                        if amount is None or amount == 0:
                            raise ValueError('A nonzero signed amount is required')
                        field = 'description'
                        description = str(r.get('description', r.get('bankdescription')) or '').strip()
                        if not description:
                            raise ValueError('Description is empty')
                        inferred, kind = self.inferred_account(company, self.input_metadata[str(path.resolve())].filename)
                        field = 'account'
                        override = self.ACCOUNT_OVERRIDES.get((company, path.name), {})
                        declared_account=r.get('bankcode') or r.get('account')
                        if override.get('account') and declared_account and str(declared_account).strip()!=override['account']:
                            raise ValueError('Account in this row differs from the selected registered bank account')
                        account = str(override.get('account', r.get('bankcode') or r.get('account') or inferred))
                        kind = override.get('account_type', r.get('accounttype') or kind)
                        if kind == 'Bank' and not re.fullmatch(r'\d{4}', account):
                            raise ValueError('Bank account must be four digits; supply explicit bank account metadata')
                        if kind not in ('Bank', 'Card', 'Unknown'):
                            raise ValueError('Account type must be Bank, Card or Unknown')
                        currency = str(override.get('currency', r.get('currency') or '')).strip().upper()
                        field = 'currency'
                        if override.get('currency') and r.get('currency') and str(r['currency']).strip().upper()!=currency:
                            raise ValueError('Currency in this row conflicts with the supplied file metadata')
                        identity = [company, account, str(day), amount, description]
                        tid = hashlib.sha256(json.dumps([identity, digest, sheet, source_row], sort_keys=True).encode()).hexdigest()[:20]
                        t = {'id': tid, 'company': company, 'account': account, 'date': day, 'cents': amount, 'description': description, 'account_type': kind, 'currency': currency, 'metadata_status': 'Explicit override' if override else 'Inferred/read from source; verify', 'file': str(path), 'sheet': sheet, 'source_row': source_row, 'file_sha256': digest, 'identity': tuple(identity)}
                        bank_reference=str(r.get('transactionid') or r.get('bankreference') or r.get('sourceid') or '').strip()
                        if bank_reference:
                            if len(bank_reference)>200:raise ValueError('Bank transaction reference exceeds 200 characters')
                            t['bank_reference']=bank_reference
                        if start and day < start or (end and day > end):
                            excluded.append({'id': tid, 'company': company, 'reason': 'Outside configured date range'})
                        else:
                            rows.append(t)
                            imported += 1
                    except (ValueError, InvalidOperation, TypeError) as exc:
                        errors.append({'file': str(path), 'sheet': sheet, 'row': source_row, 'field':field, 'error': str(exc)})
            inventory.append({'company': company, 'file': str(path), 'sha256': digest, 'included_rows': imported})
        if errors:
            self.OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
            error_file = self.OUTPUT_ROOT / 'input_validation_errors.csv'
            pd.DataFrame(errors).to_csv(error_file, index=False)
            raise InputValidationError(errors)
        if not rows or not any((t['company'] == self.FOCUS_COMPANY for t in rows)):
            raise ValueError('No focus-company transactions remain after filtering')
        if len({t['id'] for t in rows}) != len(rows):
            raise ValueError('Transaction identity collision; use distinct filenames or explicit account identifiers')
        counts = Counter((t['identity'] for t in rows))
        references=[(t['company'],t['account'],t['bank_reference']) for t in rows if t.get('bank_reference')]
        if len(set(references))!=len(references):raise ValueError('A bank transaction reference occurs more than once in the imported bank data')
        sources = defaultdict(set)
        for t in rows:
            sources[t['identity']].add((t['file_sha256'], t['sheet']))
        for t in rows:
            # Equal-looking lines within one export can be separate bank entries.
            # Overlapping exports remain uncertain until a stable bank ID proves identity.
            t['repeated_identity_count'] = counts[t['identity']]
            t['duplicate_count'] = len(sources[t['identity']])
        return (rows, inventory, excluded)
