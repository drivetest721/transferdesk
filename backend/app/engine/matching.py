"""Shared matching logic extracted from the validated notebook; no execution on import."""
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

class MatchingMixin:

    def possible_pairs(self, rows, focus_company, phase, window, eliminated=None):
        eliminated = eliminated or set()
        by_amount = defaultdict(list)
        for t in rows:
            if t['account_type'] == 'Bank' and t['id'] not in eliminated and not t.get('posting_reserved'):
                by_amount[t['cents']].append(t)
        pairs = []
        for a in rows:
            if a['company'] != focus_company or a['account_type'] != 'Bank' or a['id'] in eliminated or a.get('posting_reserved'):
                continue
            for b in by_amount[-a['cents']]:
                if abs((a['date'] - b['date']).days) > window:
                    continue
                if phase == 'Interbank' and (not (a['cents'] < 0 and b['company'] == focus_company and (a['account'] != b['account']))):
                    continue
                if phase == 'Intercompany' and b['company'] == focus_company:
                    continue
                if a['currency'] and b['currency'] and (a['currency'] != b['currency']):
                    continue
                ah, ad = self.bank_transfer_references(a['description'], a['cents'])
                bh, bd = self.bank_transfer_references(b['description'], b['cents'])
                if ad or bd or (ah and b['account'] not in ah) or (bh and a['account'] not in bh):
                    continue
                if not self.current_evidence_allows_pair(a, b):
                    continue
                hint = 'Reciprocal account references' if ah and bh else 'One-sided account reference' if ah or bh else 'No account reference'
                annotations = [rule['name'] + ': ' + rule['note'] for rule in self.EVIDENCE_RULES if re.search(rule['pattern'], a['description'] + ' ' + b['description'], re.I)]
                pid = phase[:2].upper() + '-' + hashlib.sha256((phase + '|' + a['id'] + '|' + b['id']).encode()).hexdigest()[:18]
                pairs.append({'pair_id': pid, 'stage': phase, 'a': a['id'], 'b': b['id'], 'gap': abs((a['date'] - b['date']).days), 'hint': hint, 'rules': '; '.join(annotations), 'decision': 'Pending', 'status': 'Suggestion', 'currency_check': 'Same declared currency' if a['currency'] and b['currency'] else 'Currency unknown - verify'})
        degree = Counter((tid for p in pairs for tid in (p['a'], p['b'])))
        for p in pairs:
            p['a_options'] = degree[p['a']]
            p['b_options'] = degree[p['b']]
            p['ambiguity'] = 'Multiple options' if max(p['a_options'], p['b_options']) > 1 else 'Single option'
        return pairs

    def load_reviewed_decisions(self, path):
        if not path:
            return {}
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(path)
        frames = [pd.read_csv(path, dtype=str).fillna('')] if path.suffix.lower() == '.csv' else list(pd.read_excel(path, sheet_name=['Step 1 Interbank', 'Step 2 Intercompany'], dtype=str).values())
        decisions = {}
        for frame in frames:
            frame = frame.fillna('')
            frame.columns = [self.normalize_header(c) for c in frame.columns]
            if not {'pairid', 'decision'}.issubset(frame.columns):
                raise ValueError('Decision inputs require Pair ID and Decision columns')
            for _, r in frame.iterrows():
                decision = r['decision'].strip() or 'Pending'
                if decision not in ('Pending', 'Confirmed', 'Rejected', 'Needs investigation'):
                    raise ValueError(f'Invalid decision {decision!r}')
                pid = r['pairid']
                if pid in decisions and decisions[pid] != decision:
                    raise ValueError(f'Conflicting decisions for {pid}')
                decisions[pid] = decision
        return decisions

    def apply_decisions(self, pairs, decisions, blocked=None, cross_stage=None):
        blocked = blocked or set()
        cross_stage = cross_stage or set()
        for p in pairs:
            p['decision'] = decisions.get(p['pair_id'], 'Pending')
        confirmed_degree = Counter((tid for p in pairs if p['decision'] == 'Confirmed' for tid in (p['a'], p['b'])))
        eliminated = set()
        for p in pairs:
            if p['decision'] == 'Rejected':
                p['status'] = 'Rejected'
            elif p['decision'] == 'Confirmed':
                if any((confirmed_degree[x] > 1 for x in (p['a'], p['b']))):
                    p['status'] = 'CONFLICT - transaction reused'
                elif any((x in cross_stage for x in (p['a'], p['b']))):
                    p['status'] = 'CONFLICT - confirmed in both stages'
                elif any((self.by_id[x]['duplicate_count'] > 1 for x in (p['a'], p['b']))):
                    p['status'] = 'CONFLICT - repeated source identity'
                elif p['a'] in blocked:
                    p['status'] = 'CONFLICT - resolve interbank options first'
                else:
                    p['status'] = 'Confirmed'
                    eliminated.update((p['a'], p['b']))
            else:
                p['status'] = 'Suggestion - ' + p['ambiguity'].lower()
        for p in pairs:
            if p['decision'] not in ('Confirmed', 'Rejected'):
                if any((x in eliminated for x in (p['a'], p['b']))):
                    p['status'] = 'Eliminated by another confirmed pair'
                elif p['a'] in blocked:
                    p['status'] = 'Hold - resolve interbank options first'
        return eliminated

    def pair_table(self, pairs):
        columns = ['Pair ID', 'Stage', 'Focus ID', 'Focus company', 'Focus account', 'Focus date', 'Focus description', 'Focus amount', 'Other ID', 'Other company', 'Other account', 'Other date', 'Other description', 'Other amount', 'Date gap', 'Focus options', 'Other options', 'Decision', 'Status', 'Account hints', 'Currency check', 'Evidence rules', 'Reviewer notes']
        out = []
        for p in pairs:
            a, b = (self.by_id[p['a']], self.by_id[p['b']])
            out.append([p['pair_id'], p['stage'], a['id'], a['company'], a['account'], a['date'], a['description'], a['cents'] / 100, b['id'], b['company'], b['account'], b['date'], b['description'], b['cents'] / 100, p['gap'], p['a_options'], p['b_options'], p['decision'], p['status'], p['hint'], p['currency_check'], p['rules'], ''])
        return pd.DataFrame(out, columns=columns)

    def pair_priority(self, p):
        a, b = (self.by_id[p['a']], self.by_id[p['b']])
        ar, _ = self.bank_transfer_references(a['description'], a['cents'])
        br, _ = self.bank_transfer_references(b['description'], b['cents'])
        historical = any((self.historical_targets(t)[0] or self.historical_targets(t)[1] for t in (a, b)))
        if self.existing_qbo_match_corroborated(a, b):
            return 100
        if self.cross_company_corroborated(a, b):
            return 90
        base = 50 if ar and br else 30 if ar or br else 20 if historical else 10
        if ar and br and self.historical_pair_allowed(a, b):
            base += int(self.historical_match_support(a, b)) + int(self.historical_match_support(b, a))
        return base

    def build_candidate_review(self):
        columns = ['Date', 'Transaction', 'Account Number', 'Description', 'Amount', 'Mapped To']
        owners = defaultdict(set)
        for account, companies in self.verified_bank_owners.items():
            owners[account].update(companies)
        for t in self.transactions:
            if t['account_type'] == 'Bank' and (not owners[t['account']]):
                owners[t['account']].add(t['company'])
        nodes = defaultdict(list)
        for p in self.all_pairs:
            if p['decision'] == 'Rejected' or p['status'].startswith('Eliminated'):
                continue
            priority = self.pair_priority(p)
            nodes[p['a']].append((priority, self.by_id[p['b']], p))
            nodes[p['b']].append((priority, self.by_id[p['a']], p))

        def best(tid, blocked=None):
            options = [x for x in nodes[tid] if not blocked or x[1]['id'] not in blocked]
            # Bank-reference evidence wins before dates. Within the same evidence
            # tier, prefer the closest posting date; never break an exact tie by ID.
            rank=lambda option:(option[0],-option[2]['gap'])
            if not options:
                return []
            highest=max(map(rank,options))
            return [x for x in options if rank(x)==highest]
        resolved = {}
        reserved = {}
        # Saved accountant selections reserve only the exact still-eligible pair.
        # New equal-amount rows cannot absorb those bank legs into another pair.
        for left,right in getattr(self,'pending_approved_pairs',[]):
            pair=next((p for p in self.all_pairs if {p['a'],p['b']}=={left,right}),None)
            if not pair or any(t in reserved and reserved[t]!=other for t,other in ((left,right),(right,left))):continue
            for tid,other in ((left,right),(right,left)):
                reserved[tid]=other
                self.by_id[tid]['review_reserved_partner']=other
                if self.by_id[tid]['company']==self.FOCUS_COMPANY:resolved[tid]=(self.by_id[other],pair)
        changed = True
        while changed:
            changed = False
            for a in self.focus:
                if a['id'] in resolved:
                    continue
                blocked = {tid for tid, partner in reserved.items() if partner != a['id']}
                options = best(a['id'], blocked)
                if len(options) != 1 or a['duplicate_count'] > 1:
                    continue
                _, b, p = options[0]
                if not self.bank_identity_support(a, b):
                    continue
                back = best(b['id'], {tid for tid, partner in reserved.items() if partner != b['id']})
                if len(back) == 1 and back[0][1]['id'] == a['id']:
                    resolved[a['id']] = (b, p)
                    reserved[a['id']] = b['id']
                    reserved[b['id']] = a['id']
                    changed = True
        frames = {'Interbank': [], 'Intercompany': []}
        audit = []
        omitted = []
        for a in sorted(self.focus, key=lambda t: (not bool(self.bank_transfer_references(t['description'], t['cents'])[0]), t['date'], t['account'], t['source_row'])):
            if a['account_type'] != 'Bank':
                continue
            refs, bad = self.bank_transfer_references(a['description'], a['cents'])
            historical_accounts, historical_companies = self.historical_targets(a)
            if not self.transfer_evidence(a) and not refs and not nodes[a['id']]:
                continue
            if a['id'] in resolved:
                b, p = resolved[a['id']]
                options = [(self.pair_priority(p), b, p)]
            else:
                blocked = {tid for tid, partner in reserved.items() if partner != a['id']}
                options = best(a['id'], blocked)
            total_options=len(options)
            options=sorted(options,key=lambda x:(-x[0],x[2]['gap'],x[1]['id']))[:4]
            companies = set().union(*(owners[acct] for acct in refs)) if refs else historical_companies or ({a['company']} if historical_accounts else {b['company'] for priority, b, p in options})
            if refs and (not companies) and historical_companies:
                companies = historical_companies
            if options:
                # Actual eligible company identities outrank a globally ambiguous suffix.
                companies = {candidate['company'] for _, candidate, _ in options}
            if companies == {self.FOCUS_COMPANY}:
                sheet = 'Interbank'
            elif companies and self.FOCUS_COMPANY not in companies:
                sheet = 'Intercompany'
            else:
                omitted.append({'id': a['id'], 'account': a['account'], 'date': str(a['date']), 'description': a['description'], 'amount': a['cents'] / 100, 'reason': 'Counter-account ownership/classification unavailable; not forced into a sheet'})
                if not options:continue
                sheet='Unclassified'
                frames.setdefault(sheet,[])
            account_ids = refs or historical_accounts
            known = ' / '.join((f'{co} account {acct}' for acct in sorted(account_ids) for co in sorted(owners[acct]) if co in companies))
            if not known:
                known = ', '.join(sorted(companies)) + (' account ' + ', '.join(sorted(account_ids)) if account_ids else '')
            counterpart_details = []
            scores = []
            all_reasons = []
            candidate_ids = []
            unique = a['id'] in resolved
            for priority, b, p in options:
                score, reasons = self.pair_confidence(a, b, unique)
                if p['status'].startswith('CONFLICT'):
                    score = 0
                    reasons.append(p['status'])
                scores.append(score)
                all_reasons.extend(reasons)
                candidate_ids.append(b['id'])
                counterpart_details.append(f"{b['company']} account {b['account']} | {b['date']:%m/%d/%Y} | {b['cents'] / 100:,.2f} | Candidate score {score}%\n{b['description']}" + (f"\nSource: {b['origin']}; {b['direction_basis']}" if b.get('origin', 'Raw') != 'Raw' else ''))
            score = max(scores) if scores else 0
            if not options:
                reason = 'Account identified, but no valid opposite transfer within date window; inspect raw coverage and categorized evidence'
                mapped = f'{known} | Confidence {score}%\n{reason}'
            else:
                label = 'Reference-supported transaction (review)' if unique else 'Counterpart transaction options (review)'
                reason = '; '.join(dict.fromkeys(all_reasons))
                if total_options>len(options):reason += f'; Showing {len(options)} of {total_options} equally ranked candidates; no automatic identity chosen'
                mapped = f'{known} | Confidence {score}% | {label}\n' + '\nOR\n'.join(counterpart_details) + '\nWhy: ' + reason
            if bad:
                mapped += '\nDirection contradicts signed amount; review'
                score = 0
            if len(mapped) > 32767:
                raise ValueError('Too many counterpart details for one Excel cell; tighten verified account mappings before exporting')
            row = [a['date'], 'Money out' if a['cents'] < 0 else 'Money in', a['account'], a['description'], a['cents'] / 100, mapped]
            frames[sheet].append(row)
            audit.append({'sheet': sheet, 'excel_row': len(frames[sheet]) + 1, 'focus_id': a['id'], 'account': a['account'], 'date': str(a['date']), 'description_references': sorted(refs), 'identified_companies': sorted(companies), 'counterpart_ids': candidate_ids, 'unique_supported_match': unique, 'confidence': score, 'colour': self.confidence_colour(score), 'reasons': reason, 'source_file': a['file'], 'source_row': a['source_row'], 'comment': 'Evidence score, NOT measured match probability. No automatic approval.\nFocus source: ' + a['file'] + ':' + str(a['source_row']) + '\nFocus historical actions: ' + ' | '.join((r['action'] for r in self.categorized_evidence.get(a['id'], []))) + '\n' + '\n'.join(('Counterpart source: ' + self.by_id[tid]['file'] + ':' + str(self.by_id[tid]['source_row']) + '\nHistorical actions: ' + ' | '.join((r['action'] for r in self.categorized_evidence.get(tid, []))) for tid in candidate_ids))})
        # Keep the engine's selected identity intact, but retain lower-ranked
        # eligible pairs for the accountant to compare. Never relax pair checks.
        for record in audit:
            source = self.by_id[record['focus_id']]
            selected_ids = set(record['counterpart_ids'])
            alternatives = sorted(nodes[source['id']], key=lambda x: (-x[0], x[2]['gap'], x[1]['id']))
            record['alternative_ids'] = list(dict.fromkeys(b['id'] for _, b, p in alternatives
                if b['id'] not in selected_ids and p['stage'] == record['sheet']))[:3]
        self.__dict__['export_row_audit'] = audit
        return ({name: pd.DataFrame(values, columns=columns) for name, values in frames.items()}, omitted)

    def build_review_tables(self):
        """Show every valid candidate; label suggestions distinctly from accepted bank-pair identities."""
        candidate_frames, omitted = self.build_candidate_review()
        columns = ['Date', 'Transaction', 'Source Company', 'Source Account', 'Source Description', 'Source Amount', 'Counterpart Company', 'Counterpart Account', 'Counterpart Date', 'Counterpart Description', 'Counterpart Amount', 'Evidence Score', 'Mapping Status', 'Reason', 'Coding Review']
        base_audits = {(a['sheet'], a['excel_row']): a for a in self.export_row_audit}
        frames = {}
        expanded_audits = []
        source_audits = []
        for name, frame in candidate_frames.items():
            values = []
            for rn, _ in enumerate(frame.itertuples(index=False, name=None), 2):
                base = dict(base_audits[name, rn])
                a = self.by_id[base['focus_id']]
                options = [self.by_id[tid] for tid in base['counterpart_ids']]
                strong = bool(base['unique_supported_match'] and len(options) == 1 and self.bank_identity_support(a, options[0]))
                source_record = dict(base)
                source_record['bank_pair_identified'] = strong
                source_record['strict_checks_passed'] = strong
                source_record['mapped_counterpart_ids'] = [options[0]['id']] if strong else []
                source_record['proposal_id'] = options[0]['id'] if options else None
                source_record['mapping_status'] = 'Suggestions available - not confirmed' if options and (not strong) else 'Not mapped - no valid counterpart'
                primary_strong = strong
                primary_id = options[0]['id'] if options else None
                options.extend(self.by_id[tid] for tid in base.get('alternative_ids', []))
                options=options[:4]
                for option_index, b in enumerate(options or [None], 1):
                    strong = bool(primary_strong and b and b['id'] == primary_id)
                    suggestion = bool(b and (not strong))
                    existing = bool(strong and self.existing_qbo_match_corroborated(a, b))
                    currencies = bool(b and a['currency'] and b['currency'] and (a['currency'] == b['currency']))
                    reviewed = bool(b and any((p['decision'] == 'Confirmed' and p['status'] == 'Confirmed' and ({p['a'], p['b']} == {a['id'], b['id']}) for p in self.all_pairs)))
                    approved = bool(strong and currencies and reviewed)
                    coding_conflict = bool(b and (not self.historical_pair_allowed(a, b)))
                    score, reasons = self.pair_confidence(a, b, strong) if b else (0, ['No account-consistent opposite transfer within the configured date window'])
                    if existing:
                        status = 'Existing QBO match corroborated'
                    elif approved:
                        status = 'Mapped - reviewed and validated'
                    elif strong and any((t.get('origin') != 'Raw' for t in (a, b))):
                        status = 'Bank transfer matched - categorized counterpart'
                    elif strong:
                        status = 'Bank transfer matched'
                    elif suggestion and (a['duplicate_count'] > 1 or b['duplicate_count'] > 1):
                        status = 'Suggested - repeated rows; not confirmed'
                    elif suggestion and coding_conflict:
                        status = 'Suggested - coding conflict; not confirmed'
                    elif suggestion and len(options) > 1:
                        status = 'Suggested - multiple options; not confirmed'
                    elif suggestion:
                        status = 'Suggested - not confirmed'
                    else:
                        status = 'No valid suggestion - counterpart missing'
                    account_only = None
                    if not b:
                        reference_accounts = set(base['description_references']) or self.historical_targets(a)[0]
                        identified = [(company, acct) for acct in reference_accounts for company in self.verified_bank_owners.get(acct, set())]
                        if len(identified) == 1:
                            account_only = identified[0]
                            status = 'Account identified - counterpart transaction missing'
                    refs = ', '.join(base['description_references'])
                    reason = ('Description names account ' + refs + '. ' if refs else '') + '; '.join(reasons)
                    if suggestion:
                        reason = f'Option {option_index} of {len(options)}. Suggested counterpart for review, NOT a confirmed mapping. ' + reason
                    elif existing:
                        reason += '; Recognizes an existing QBO match; no new posting or approval.'
                    elif strong:
                        reason += '; Bank pair identified; no accounting entry is posted or approved.'
                    if account_only:
                        reason += f"; Description/ownership identifies {account_only[0]} account {account_only[1]}. Expected opposite amount {-a['cents'] / 100:,.2f} within ±{self.DATE_WINDOW_DAYS} days was not found. Counterpart date/description/amount are unknown, not invented."
                    values.append([a['date'], 'Money out' if a['cents'] < 0 else 'Money in', a['company'], a['account'], a['description'], a['cents'] / 100, b['company'] if b else account_only[0] if account_only else None, b['account'] if b else account_only[1] if account_only else None, b['date'] if b else None, b['description'] if b else None, b['cents'] / 100 if b else None, score / 100, status, reason, 'Conflict: historical QBO coding differs from this counterpart' if coding_conflict else 'No coding conflict detected' if b else 'No counterpart available'])
                    audit = dict(base)
                    audit.update(excel_row=len(values) + 1, confidence=score, colour=self.confidence_colour(score), proposal_id=b['id'] if b else None, counterpart_ids=[b['id']] if b else [], existing_recorded_match_id=b['id'] if existing else None, mapping_status=status, mapped_counterpart_ids=[b['id']] if strong else [], posting_approved=approved, bank_pair_identified=strong, coding_conflict=coding_conflict, strict_checks_passed=strong, is_suggestion=suggestion, is_account_only=bool(account_only), option_number=option_index, option_count=len(options), reasons=reason)
                    audit['comment'] = 'This row is a SUGGESTION, not confirmed.\n' if suggestion else 'Bank-pair evidence; no posting approval.\n'
                    audit['comment'] += 'Source: ' + a['file'] + ':' + str(a['source_row'])
                    if b:
                        audit['comment'] += '\nCounterpart: ' + b['file'] + ':' + str(b['source_row']) + '\nHistorical action: ' + ' | '.join((x['action'] for x in self.categorized_evidence.get(b['id'], [])))
                    expanded_audits.append(audit)
                    if strong:
                        source_record.update(mapping_status=status, posting_approved=approved, coding_conflict=coding_conflict, existing_recorded_match_id=b['id'] if existing else None)
                    elif not b:
                        source_record['mapping_status'] = status
                source_audits.append(source_record)
            frames[name] = pd.DataFrame(values, columns=columns)
        self.__dict__['source_review_audit'] = source_audits
        self.__dict__['export_row_audit'] = expanded_audits
        return (frames, omitted)
