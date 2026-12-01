"""One isolated engine instance per run; shared by notebook and API worker."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import pandas as pd
from .loaders import LoadersMixin
from .references import ReferencesMixin
from .matching import MatchingMixin
from .scoring import ScoringMixin
from .excel import ExcelMixin
from .models import EngineConfig, InputFile, ReconciliationResult
from .validation import validate_result

FIELDS = ['date','transaction','company','account','description','amount','otherCompany',
          'otherAccount','otherDate','otherDescription','otherAmount','score','status','reason','coding']


class ReconciliationEngine(LoadersMixin, ReferencesMixin, MatchingMixin, ScoringMixin, ExcelMixin):
    def __init__(self, config: EngineConfig, inputs: list[InputFile]):
        self.config = config
        self.inputs = inputs
        self.DATE_FROM, self.DATE_TO = config.date_from, config.date_to
        self.DATE_WINDOW_DAYS = config.date_window_days
        if config.date_window_days != 2:
            raise ValueError('This review workflow requires an inclusive ±2-day window')
        self.FOCUS_COMPANY = config.focus_company
        self.OUTPUT_ROOT = Path(config.output_root)
        self.COMPANY_INPUTS = defaultdict(list)
        self.ACCOUNT_OVERRIDES = {}
        self.input_metadata = {str(i.path.resolve()): i for i in inputs}
        for i in inputs:
            if i.role == 'raw':
                self.COMPANY_INPUTS[i.company].append(i.path)
                if i.account:
                    self.ACCOUNT_OVERRIDES[(i.company, i.path.name)] = {
                        'account': i.account, 'account_type': i.account_type}
                    if i.currency:
                        self.ACCOUNT_OVERRIDES[(i.company, i.path.name)]['currency']=i.currency
        if not self.COMPANY_INPUTS.get(config.focus_company):
            raise ValueError('Provide raw transactions for the focus company')
        self.COMPANY_REFERENCE_ROOTS = {}
        self.COMPANY_ALIASES = config.aliases
        self.USE_CATEGORIZED_COUNTERPARTS_FOR_MISSING_RAW_MONTHS = config.supplement_categorized
        self.EVIDENCE_RULES = [{'name':'Transfer wording','pattern':r'transfer|due\s*(?:to|from)',
                              'note':'Description contains transfer wording; verify both sides.'}]
        self.REVIEWED_DECISIONS_FILE = None
        self.categorized_evidence = defaultdict(list)
        self.verified_bank_owners = defaultdict(set)
        self.export_row_audit = []
        self.source_review_audit = []
        self.reference_direction_unknown = 0

    def load(self):
        self.transactions, self.source_inventory, self.date_exclusions = self.load_transactions(self.COMPANY_INPUTS)
        self.raw_transaction_count = len(self.transactions)
        self.focus = [t for t in self.transactions if t['company'] == self.FOCUS_COMPANY]
        (self.categorized_evidence, self.verified_bank_owners, self.coa_metadata,
         self.reference_inventory, self.supplemental_counterparts) = self.load_current_evidence()
        self.transactions.extend(self.supplemental_counterparts)
        self.by_id = {t['id']: t for t in self.transactions}
        return self

    def match(self):
        # Retain rule rows for source totals/registers, but never offer them as
        # either side of an interbank/intercompany candidate.
        received,focus=self.transactions,self.focus
        self.transactions=[t for t in received if not t.get('rules_applied')]
        self.focus=[t for t in focus if not t.get('rules_applied')]
        self.interbank_pairs = self.possible_pairs(self.transactions,self.FOCUS_COMPANY,'Interbank',2)
        # Human reviews are never imported as posting approvals.
        self.apply_decisions(self.interbank_pairs,{})
        self.intercompany_pairs = self.possible_pairs(self.transactions,self.FOCUS_COMPANY,'Intercompany',2)
        self.apply_decisions(self.intercompany_pairs,{})
        self.all_pairs = self.interbank_pairs + self.intercompany_pairs
        self.tables, self.unclassified = self.build_review_tables()
        self.transactions,self.focus=received,focus
        return self

    def result(self):
        rows = []
        for audit in self.export_row_audit:
            values = self.tables[audit['sheet']].iloc[audit['excel_row']-2].tolist()
            values = [None if pd.isna(v) else v.isoformat() if hasattr(v,'isoformat') else v for v in values]
            row = dict(zip(FIELDS, values))
            source_id = audit['focus_id']
            other_id = audit.get('proposal_id')
            row.update(id=hashlib.sha256(f'{audit["sheet"]}|{source_id}|{other_id or "missing"}'.encode()).hexdigest()[:24],
                       sourceId=source_id, counterpartId=other_id, kind=audit['sheet'],
                       matchStatus='matched' if audit['bank_pair_identified'] else 'suggested' if audit.get('is_suggestion')
                       else 'account_identified_missing_transaction' if audit.get('is_account_only') else 'unresolved',
                       existingMapped=bool(audit.get('existing_recorded_match_id')),
                       postingApproved=False,
                       provenance={side:self.provenance(self.by_id[tid]) for side,tid in [('source',source_id),('counterpart',other_id)] if tid})
            rows.append(row)
        summary = self.import_summary()
        summary.update(focus_company=self.FOCUS_COMPANY, focus_rows=len(self.focus),
                       rows=len(rows), transactions=len({r['sourceId'] for r in rows}),
                       statuses=dict(Counter(r['matchStatus'] for r in rows)),
                       unclassified_count=len(self.unclassified), posting_approvals=0)
        from ..services.results import include_unmatched_entries
        include_unmatched_entries({'rows':rows,'summary':summary,'unclassified':self.unclassified,'focus_company':self.FOCUS_COMPANY},self.transactions)
        from .groups import reconcile_groups
        groups = reconcile_groups(self, rows)
        grouped_ids = {key for group in groups for key in group['memberIds']}
        self.unclassified[:] = [r for r in self.unclassified if r['id'] not in grouped_ids]
        summary.update(reconciled_groups=len(groups), rows=len(rows),
                       unclassified_count=len(self.unclassified),
                       statuses=dict(Counter(r['matchStatus'] for r in rows)))
        result = ReconciliationResult(rows,summary,self.unclassified,self.tables,self.export_row_audit)
        validate_result(result, self)
        return result

    def provenance(self,t):
        meta = self.input_metadata.get(str(Path(t['file']).resolve()))
        references,bad=self.bank_transfer_references(t['description'],t['cents'])
        return {'filename':meta.filename if meta else Path(t['file']).name,'sheet':t['sheet'],
                'row':t['source_row'],'sha256':t['file_sha256'],'origin':t.get('origin'),
                'direction_basis':t.get('direction_basis'),'ownership_verified':t.get('ownership_verified',False),
                'duplicate_count':t.get('duplicate_count'),'bank_references':sorted(references),
                'reference_direction_conflict':bad,'currency':t.get('currency',''),
                'categorized_evidence':bool(self.categorized_evidence.get(t['id'])),
                'transfer_evidence':bool(self.transfer_evidence(t))}

    def import_summary(self):
        coverage=[]
        raw = [t for t in self.transactions if t.get('origin') == 'Raw']
        for co,account in sorted({(t['company'],t['account']) for t in raw}):
            ts=[t for t in raw if t['company']==co and t['account']==account]
            coverage.append({'company':co,'account':account,'rows':len(ts),'first_date':str(min(t['date'] for t in ts)),
                             'last_date':str(max(t['date'] for t in ts)),
                             'months':dict(Counter(t['date'].strftime('%Y-%m') for t in ts))})
        warnings=['Currency missing on some entries; verify before accounting approval.'] if any(not t['currency'] for t in raw) else []
        if self.reference_direction_unknown:
            warnings.append(f'{self.reference_direction_unknown} categorized rows have unknown direction and cannot support matching. Raw rows are retained.')
        return {'imported_rows':len(raw),'rejected_rows':0,'duplicate_rows':sum(t['duplicate_count']>1 for t in raw),
                'equal_looking_distinct_rows':sum(t.get('repeated_identity_count',1)>1 and t['duplicate_count']==1 for t in raw),
                'date_excluded_rows':len(self.date_exclusions),'coverage':coverage,
                'supplemental_rows':len(self.supplemental_counterparts),
                'ownership_unverified_rows':sum(not t.get('ownership_verified') for t in raw),
                'warnings':warnings}


def run_reconciliation(config: EngineConfig, inputs: list[InputFile]):
    return ReconciliationEngine(config, inputs).load().match().result()
