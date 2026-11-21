"""Shared scoring logic extracted from the validated notebook; no execution on import."""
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

class ScoringMixin:

    def pair_confidence(self, a, b, unique):
        """Transparent evidence score; not an estimated probability of correctness."""
        ar, ad = self.bank_transfer_references(a['description'], a['cents'])
        br, bd = self.bank_transfer_references(b['description'], b['cents'])
        if ad or bd or (ar and b['account'] not in ar) or (br and a['account'] not in br):
            return (0, ['Conflicting account reference'])
        days = abs((a['date'] - b['date']).days)
        if a['cents'] != -b['cents'] or days > self.DATE_WINDOW_DAYS:
            return (0, ['Amount/date rule failed'])
        ownership = all(t.get('ownership_verified', False) for t in (a, b))
        exact_transfer = unique and self.exact_date_transfer_support(a, b)
        history_a = bool(self.categorized_evidence.get(a['id']))
        history_b = bool(self.categorized_evidence.get(b['id']))
        score = 25 + (15 if days == 0 else 12 if days == 1 else 10) + (10 if ownership else 5)
        score += 30 if ar and br else 20 if ar or br else 15 if any((self.historical_targets(t)[0] or self.historical_targets(t)[1] for t in (a, b))) else 0
        score += 5 * history_a + 5 * history_b + 5 * (self.transfer_evidence(a) and self.transfer_evidence(b)) + 5 * unique
        reasons = ['Opposite amount', f'Date gap {days}d', ('Account ownership verified from supplied metadata' if any(t.get('ownership_basis')=='Explicit upload metadata' for t in (a,b)) else 'COA ownership checked') if ownership else 'Ownership not fully verified', 'Reciprocal bank references' if ar and br else 'One-sided bank reference' if ar or br else 'No description bank reference']
        if not exact_transfer and not (ar and br) and (not self.existing_qbo_match_corroborated(a, b)) and (not self.cross_company_corroborated(a, b)):
            score = min(score, 85)
        if not ownership:
            score = min(score, 75)
        if not exact_transfer and not (ar or br) and not any(self.transfer_evidence(t) for t in (a,b)) and (not any((self.historical_targets(t)[0] or self.historical_targets(t)[1] for t in (a, b)))):
            score = min(score, 49)
        if exact_transfer:
            score = max(score, 95)
            reasons.append('95% evidence rule: dates within two days, exact opposite amount, transfer evidence on both verified banks and mutual unique best candidate')
        reference_supported = unique and bool(ar or br) and self.bank_identity_support(a,b) and all(
            t.get('origin')=='Raw' and 'inferred' not in t.get('direction_basis','').lower() for t in (a,b))
        if reference_supported:
            score=99
            reasons.append('Unique verified bank-reference pair; explicit account evidence takes priority')
        candidate_support = all(t.get('origin')=='Raw' and t.get('ownership_verified') and
                                t['duplicate_count']==1 and 'inferred' not in t.get('direction_basis','').lower()
                                for t in (a,b))
        if not unique and candidate_support:
            if ar or br or all(self.transfer_evidence(t) for t in (a,b)):
                score=max(score,85-2*days)
                reasons.append('Strong compatible transfer candidate; individual identity still needs review')
            elif any(self.transfer_evidence(t) for t in (a,b)):
                score=max(score,75)
                reasons.append('Exact opposite amount and date-window support with one-sided transfer evidence; review required')
        if not unique:
            score = min(score, 85)
            reasons.append('Pair identity is not uniquely established; review the available evidence and candidates')
        if not self.transfer_evidence(a) or not self.transfer_evidence(b):
            reasons.append('Transfer evidence is present on one bank only; compare the other bank description manually')
        if any((t['duplicate_count'] > 1 for t in (a, b))):
            score = min(score, 49)
            reasons.append('Repeated source observations')
        if any((t.get('origin', 'Raw') != 'Raw' for t in (a, b))):
            score = min(score, 75)
            reasons.append('Categorized-only counterpart; raw month absent')
        if any(('inferred' in t.get('direction_basis', '').lower() for t in (a, b))):
            score = min(score, 60)
            reasons.append('Direction inferred; verify')
        if not (a['currency'] and b['currency']):
            score = min(score, 99 if reference_supported else 95)
            reasons.append('Currency not supplied; verify')
        if not self.historical_pair_allowed(a, b):
            reasons.append('Bank pair evidence agrees; historical QBO coding needs separate correction')
        elif self.existing_qbo_match_corroborated(a, b):
            reasons.append('Existing QBO match corroborated by other account, recorded date and amount on both sides')
        elif self.cross_company_corroborated(a, b):
            reasons.append('Referenced bank plus reciprocal company/date/amount/direction accounting evidence')
        return (int(score), reasons)

    def confidence_colour(self, score):
        return 'C6EFCE' if score >= 95 else 'FFC7CE' if score < 75 else 'FFEB9C'
