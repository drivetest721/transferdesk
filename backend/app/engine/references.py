"""Shared references logic extracted from the validated notebook; no execution on import."""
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

class ReferencesMixin:

    def description_key(self, value):
        return ' '.join(str(value or '').split()).casefold()

    def account_from_reference(self, company, filename_or_name):
        parenthesized = re.findall('\\((\\d{4})\\)', str(filename_or_name))
        if parenthesized:
            return parenthesized[0]
        tokens = re.findall('(?<!\\d)(\\d{4})(?!\\d)', str(filename_or_name))
        return tokens[-1] if tokens else self.normalize_header(filename_or_name)

    def load_current_evidence(self):
        evidence = defaultdict(list)
        owners = defaultdict(set)
        metadata = {}
        inventory = []
        errors = []
        cat_records = []
        raw_index = defaultdict(list)
        raw_abs_index = defaultdict(list)
        for t in self.transactions:
            raw_index[t['company'], t['account'], t['date'], t['cents'], self.description_key(t['description'])].append(t)
            raw_abs_index[t['company'], t['account'], t['date'], abs(t['cents']), self.description_key(t['description'])].append(t)
            t['origin'] = 'Raw'
            t['direction_basis'] = 'Signed raw amount'
        for reference in [i for i in self.inputs if i.role != 'raw']:
            company, p = reference.company, reference.path
            coa = reference.role == 'coa'
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
            record_count = 0
            for sheet, values in self.tables_from_file(p):
                header_at = next((i for i, row in enumerate(values[:20]) if 'accountname' in [self.normalize_header(v) for v in row] and 'accounttype' in [self.normalize_header(v) for v in row] if coa), None) if coa else 0
                if header_at is None:
                    errors.append({'file': str(p), 'error': 'COA account-name/type headers missing'})
                    continue
                headers = [self.normalize_header(v) for v in values[header_at]]
                for rn, row in enumerate(values[header_at + 1:], header_at + 2):
                    if not any((v is not None and str(v).strip() for v in row)):
                        continue
                    r = dict(zip(headers, row))
                    record_count += 1
                    try:
                        if coa:
                            name = str(r.get('accountname') or '')
                            typ = str(r.get('accounttype') or '').lower()
                            if typ not in ('bank', 'credit card', 'creditcard'):
                                continue
                            if not re.search('\\d{4}', name):
                                continue
                            account = self.account_from_reference(company, name)
                            kind = 'Bank' if typ == 'bank' else 'Card'
                            metadata[company, account] = {'kind': kind, 'name': name, 'file': str(p), 'source_row': rn}
                            if kind == 'Bank':
                                owners[account].add(company)
                        else:
                            day = self.parse_date(r.get('date'))
                            desc = str(r.get('bankdescription', r.get('description')) or '').strip()
                            account = reference.account or self.account_from_reference(company, reference.filename)
                            spent, received = (self.parse_cents(r.get('spent')), self.parse_cents(r.get('received')))
                            amount = (received or 0) - (spent or 0) if spent is not None or received is not None else self.parse_cents(r.get('amount'))
                            if not desc or amount is None:
                                raise ValueError('Missing description/amount')
                            explicit = spent is not None or received is not None or amount < 0
                            basis = 'Explicit Spent/Received' if spent is not None or received is not None else 'Negative signed amount' if amount < 0 else 'Single amount: direction unknown'
                            if not explicit:
                                raw_options = raw_abs_index[company, account, day, abs(amount), self.description_key(desc)]
                                signs = {t['cents'] for t in raw_options}
                                if len(signs) == 1:
                                    amount = next(iter(signs))
                                    basis = 'Direction linked from exact raw identity'
                                    explicit = True
                                else:
                                    direction = set(re.findall('\\btransfer\\s+(to|from)\\b', desc, re.I))
                                    if {d.lower() for d in direction} in ({'to'}, {'from'}):
                                        amount = -abs(amount) if next(iter(direction)).lower() == 'to' else abs(amount)
                                        basis = 'Direction inferred from explicit transfer wording'
                                        explicit = True
                            if not explicit:
                                self.reference_direction_unknown += 1
                                continue
                            entry = {'company': company, 'account': account, 'date': day, 'cents': amount, 'description': desc, 'action': str(r.get('transactionposted', r.get('addedormatched')) or ''), 'payee': str(r.get('fromto', r.get('payee')) or ''), 'file': str(p), 'sheet': sheet, 'source_row': rn, 'direction_basis': basis}
                            cat_records.append(entry)
                            for t in raw_index[company, account, day, amount, self.description_key(desc)]:
                                evidence[t['id']].append(entry)
                    except (ValueError, InvalidOperation, TypeError) as exc:
                        errors.append({'file': str(p), 'row': rn, 'error': str(exc)})
            inventory.append({'company': company, 'role': 'COA' if coa else 'Categorized', 'file': str(p), 'sha256': digest, 'rows': record_count})
        if errors:
            self.OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(errors).to_csv(self.OUTPUT_ROOT / 'reference_validation_errors.csv', index=False)
            raise InputValidationError(errors)
        for registered in self.config.registered_accounts:
            if registered['account_type']!='Bank':continue
            owners[registered['account']].add(registered['company'])
            metadata.setdefault((registered['company'],registered['account']),{
                'kind':'Bank','name':'Registered bank account','file':'Administration','source_row':0,
                'verified':registered['ownership_verified']})
        for source in self.inputs:
            if source.account and source.ownership_verified and source.account_type == 'Bank':
                owners[source.account].add(source.company)
                metadata.setdefault((source.company,source.account), {'kind':'Bank','name':'Verified upload metadata','file':str(source.path),'source_row':0})
        for t in self.transactions:
            m = metadata.get((t['company'], t['account']))
            t['ownership_verified'] = bool(m and m['kind'] == 'Bank' and m.get('verified',True))
            t['ownership_basis'] = ('Explicit upload metadata' if m.get('name') in ('Verified upload metadata','Registered bank account') else 'COA') if m else 'Unverified'
            if m:
                t['account_type'] = m['kind']
        raw_months = {(t['company'], t['account'], t['date'].strftime('%Y-%m')) for t in self.transactions}
        groups = defaultdict(list)
        for r in cat_records:
            if r['company'] == self.FOCUS_COMPANY:
                continue
            if (r['company'], r['account'], r['date'].strftime('%Y-%m')) in raw_months:
                continue
            if not metadata.get((r['company'], r['account']), {}).get('kind') == 'Bank':
                continue
            if self.DATE_FROM and r['date'] < self.parse_date(self.DATE_FROM) or (self.DATE_TO and r['date'] > self.parse_date(self.DATE_TO)):
                continue
            groups[r['company'], r['account'], r['date'], r['cents'], self.description_key(r['description'])].append(r)
        supplemental = []
        if self.USE_CATEGORIZED_COUNTERPARTS_FOR_MISSING_RAW_MONTHS:
            for key, observations in groups.items():
                r = observations[0]
                tid = 'CAT-' + hashlib.sha256(json.dumps(key, default=str).encode()).hexdigest()[:20]
                t = {'id': tid, 'company': r['company'], 'account': r['account'], 'date': r['date'], 'cents': r['cents'], 'description': r['description'], 'account_type': 'Bank', 'currency': '', 'metadata_status': 'COA + categorized snapshot; raw month absent', 'file': r['file'], 'sheet': r['sheet'], 'source_row': r['source_row'], 'file_sha256': hashlib.sha256(Path(r['file']).read_bytes()).hexdigest(), 'identity': key, 'duplicate_count': len(observations), 'origin': 'Categorized-only counterpart', 'ownership_verified': True, 'direction_basis': r['direction_basis']}
                supplemental.append(t)
                evidence[tid] = observations
        return (evidence, owners, metadata, inventory, supplemental)

    def bank_transfer_references(self, description, signed_amount):
        mask = r'(?:x{2,}|\*{2,})\s*(\d{4})(?!\d)'
        hits = re.findall(r'\btransfer\s+(to|from)\b[^;\n]{0,160}?' + mask, str(description), re.I)
        refs = {number for direction, number in hits}
        refs.update(re.findall(r'\b(?:checking|savings|account|acct)\b[^;\n]{0,35}?' + mask, str(description), re.I))
        refs.update(re.findall(r'\b(?:account|acct)(?:\s+(?:number|no\.?))?\s*(?:ending\s+(?:in\s+)?|[#:]\s*)(\d{4})(?!\d)', str(description), re.I))
        hits.extend(re.findall(r'\btransfer\s+(to|from)\b[^;\n]{0,160}?\b(?:account|acct)(?:\s+(?:number|no\.?))?\s*(?:ending\s+(?:in\s+)?|[#:]\s*)(\d{4})(?!\d)', str(description), re.I))
        expected = 'to' if signed_amount < 0 else 'from'
        return (refs, any((direction.lower() != expected for direction, _ in hits)))

    def historical_targets(self, t):
        actions = ' | '.join(sorted({r['action'] for r in self.__dict__.get('categorized_evidence', {}).get(t['id'], [])}))
        accounts = set(re.findall('\\bTransfer:\\s*Bank Accounts:[^|]*?\\((\\d{4})\\)', actions, re.I))
        normalized = self.normalize_header(actions)
        companies = {co for co in self.COMPANY_INPUTS if co != t['company'] and any(('duetofrom' + self.normalize_header(alias) in normalized for alias in self.COMPANY_ALIASES.get(co, [co])))}
        return (accounts, companies)

    def transfer_evidence(self, t):
        actions = ' '.join((r['action'] for r in self.__dict__.get('categorized_evidence', {}).get(t['id'], [])))
        return bool(re.search('\\btransfer\\b|due\\s*to\\s*/\\s*from', t['description'] + ' ' + actions, re.I))

    def historical_match_support(self, a, b):
        """Corroborate an existing transfer by other account, recorded date AND amount."""
        if a['company'] != b['company']:
            return False
        pattern = '(?:Matched to|Added to):\\s*Transfer:\\s*Bank Accounts:[^|]*?\\((\\d{4})\\)[^|]*?\\b(\\d{1,2}/\\d{1,2}/\\d{4})\\s+\\$?([\\d,]+\\.\\d{2})'
        for entry in self.__dict__.get('categorized_evidence', {}).get(a['id'], []):
            for account, day, amount in re.findall(pattern, entry['action'], re.I):
                if account == b['account'] and self.parse_date(day) == b['date'] and (abs(self.parse_cents(amount)) == abs(b['cents'])):
                    return True
        return False

    def existing_qbo_match_corroborated(self, a, b):
        matched = any((re.search('\\bMatched to:\\s*Transfer:', entry['action'], re.I) for t in (a, b) for entry in self.__dict__.get('categorized_evidence', {}).get(t['id'], [])))
        return bool(matched and self.historical_pair_allowed(a, b) and self.historical_match_support(a, b) and self.historical_match_support(b, a))

    def recorded_company_action_agrees(self, t, other_company):
        """Cross-company accounting evidence: correct named party, signed bank direction, own date and amount."""
        for entry in self.__dict__.get('categorized_evidence', {}).get(t['id'], []):
            action = entry['action']
            normalized = self.normalize_header(action)
            if not any(('duetofrom' + self.normalize_header(alias) in normalized for alias in self.COMPANY_ALIASES.get(other_company, [other_company]))):
                continue
            kind = re.search('(?:Added to|Matched to):\\s*(Deposit|Expense|Check):', action, re.I)
            if not kind:
                continue
            if (kind.group(1).lower() == 'deposit') != (t['cents'] > 0):
                continue
            for day, amount in re.findall('\\b(\\d{1,2}/\\d{1,2}/\\d{4})\\s+\\$?([\\d,]+\\.\\d{2})', action):
                if self.parse_date(day) == t['date'] and abs(self.parse_cents(amount)) == abs(t['cents']):
                    return True
        return False

    def cross_company_corroborated(self, a, b):
        if a['company'] == b['company'] or not self.historical_pair_allowed(a, b):
            return False
        ar, _ = self.bank_transfer_references(a['description'], a['cents'])
        br, _ = self.bank_transfer_references(b['description'], b['cents'])
        return bool((ar or br) and self.recorded_company_action_agrees(a, b['company']) and self.recorded_company_action_agrees(b, a['company']))

    def historical_pair_allowed(self, a, b):
        aa, ac = self.historical_targets(a)
        ba, bc = self.historical_targets(b)
        return not (aa and (b['company'] != a['company'] or b['account'] not in aa) or (ba and (a['company'] != b['company'] or a['account'] not in ba)) or (ac and b['company'] not in ac) or (bc and a['company'] not in bc))

    def current_evidence_allows_pair(self, a, b):
        ar, _ = self.bank_transfer_references(a['description'], a['cents'])
        br, _ = self.bank_transfer_references(b['description'], b['cents'])
        # All amount/date-compatible entries may be suggestions. Identity acceptance
        # remains strict; an ordinary deposit/payment is never a confirmed transfer
        # merely because an opposite amount exists.
        return self.historical_pair_allowed(a, b) or bool(ar or br)

    def exact_date_transfer_support(self, a, b):
        """Strong no-reference evidence within the supported two-day window.

        Kept under its existing method name for notebook compatibility. Acceptance
        still requires the mutual unique best counterpart, not amount/date alone.
        """
        return (abs((a['date'] - b['date']).days) <= self.DATE_WINDOW_DAYS and a['cents'] != 0 and a['cents'] == -b['cents']
                and all(t.get('origin') == 'Raw' and t.get('ownership_verified')
                        and t['duplicate_count'] == 1 and self.transfer_evidence(t)
                        and 'inferred' not in t.get('direction_basis', '').lower()
                        for t in (a, b))
                and not (a['currency'] and b['currency'] and a['currency'] != b['currency'])
                and all(not any(self.bank_transfer_references(t['description'], t['cents'])) for t in (a, b))
                and self.historical_pair_allowed(a, b))

    def bank_identity_support(self, a, b):
        """Identity decision, independent of score, formatting, posting approval and currency completeness."""
        if any((t['duplicate_count'] != 1 or not t.get('ownership_verified') for t in (a, b))):
            return None
        for t, other in ((a, b), (b, a)):
            if t.get('origin') == 'Raw':
                continue
            if t.get('origin') != 'Categorized-only counterpart':
                return None
            if t.get('direction_basis') not in ('Explicit Spent/Received', 'Negative signed amount') and (not self.recorded_company_action_agrees(t, other['company'])):
                return None
        # Company + bank identifies an account. Equal last-four suffixes in
        # different companies are resolved by mutual candidate uniqueness.
        if a['cents'] != -b['cents'] or abs((a['date'] - b['date']).days) > self.DATE_WINDOW_DAYS:
            return None
        if a['currency'] and b['currency'] and (a['currency'] != b['currency']):
            return None
        ar, ad = self.bank_transfer_references(a['description'], a['cents'])
        br, bd = self.bank_transfer_references(b['description'], b['cents'])
        if ad or bd or (ar and b['account'] not in ar) or (br and a['account'] not in br):
            return None
        if ar and br:
            return 'Reciprocal bank-description references'
        if ar or br:
            return 'Explicit bank-description reference; counterpart identity must be uniquely resolved'
        if self.exact_date_transfer_support(a, b):
            return 'Date within two days and exact opposite amount; transfer evidence on both verified banks; mutual unique pairing required'
        if self.existing_qbo_match_corroborated(a, b):
            return 'Existing QBO account/date/amount corroborated on both sides'
        if self.cross_company_corroborated(a, b):
            return 'Reference bank account plus reciprocal company/date/amount/direction evidence'
        return None
