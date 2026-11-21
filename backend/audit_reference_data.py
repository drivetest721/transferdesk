"""Read-only comparison of supplied raw bank exports and accountant coding.

Run from the repository root: python -m backend.audit_reference_data
Writes analysis files only; never opens or updates the application database.
"""
from collections import Counter, defaultdict
from pathlib import Path
import json
import tempfile

from .app.engine.models import EngineConfig, InputFile
from .app.engine.runner import ReconciliationEngine

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'Accu_VBO/VBO/Raw Data from QBO'
OUTPUT = ROOT / 'Documents/analysis'


def run(raw_only=False):
    inputs = []
    for folder in sorted(SOURCE.iterdir()):
        if not folder.is_dir() or folder.name == 'Bank Statements':
            continue
        company = folder.name.split('. ', 1)[1]
        for path in sorted(folder.rglob('*.csv')):
            relative = str(path.relative_to(folder)).lower()
            if 'categor' in relative:
                role = 'categorized'
            elif 'raw' in relative:
                role = 'raw'
            elif 'coa' in path.name.lower():
                role = 'coa'
            else:
                continue
            inputs.append(InputFile(company, role, path, path.name))
    if raw_only:
        inputs=[i for i in inputs if i.role!='categorized']
    report = {'source': str(SOURCE.relative_to(ROOT)), 'file_counts': dict(Counter(i.role for i in inputs)), 'companies': {}}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    prior=OUTPUT/('reference_data_audit_raw_only.json' if raw_only else 'reference_data_audit.json')
    baseline=OUTPUT/'reference_data_audit_baseline.json'
    if not raw_only and prior.exists() and not baseline.exists():
        baseline.write_bytes(prior.read_bytes())
    with tempfile.TemporaryDirectory(prefix='qbo-reference-audit-') as temporary:
        for company in ('NGASW', 'Augusta', 'Anderson', 'JSB'):
            engine = ReconciliationEngine(EngineConfig(company, Path(temporary), supplement_categorized=False), inputs).load().match()
            raw = [t for t in engine.transactions if t['origin'] == 'Raw']
            focus = [t for t in engine.focus if t['account_type'] == 'Bank']
            nodes = defaultdict(list)
            for pair in engine.all_pairs:
                nodes[pair['a']].append((pair, engine.by_id[pair['b']]))
                nodes[pair['b']].append((pair, engine.by_id[pair['a']]))
            refs = [t for t in focus if engine.bank_transfer_references(t['description'], t['cents'])[0]]
            counts = Counter()
            examples = defaultdict(list)
            for t in refs:
                options = nodes[t['id']]
                if not options:
                    label = 'no_eligible_counterpart'
                else:
                    ranks = [(engine.pair_priority(p), -p['gap']) for p, b in options]
                    best = max(ranks)
                    tied = [b for (p, b), rank in zip(options, ranks) if rank == best]
                    label = 'one_best' if len(tied) == 1 else 'tied_best'
                counts[label] += 1
                if len(options) > 1:
                    counts['multiple_eligible'] += 1
                if len(examples[label]) < 6 or (t['account'] == '5354' and t['date'].isoformat() == '2026-06-10' and t['cents'] in (90000, 95000)):
                    def detail(row):
                        return {'id': row['id'], 'company': row['company'], 'account': row['account'], 'date': str(row['date']), 'amount': row['cents']/100, 'description': row['description'], 'file': str(Path(row['file']).relative_to(ROOT)), 'row': row['source_row'], 'duplicate_count': row['duplicate_count'], 'coding': [e['action'] for e in engine.categorized_evidence.get(row['id'], [])]}
                    examples[label].append({'source': detail(t), 'candidates': [{**detail(b), 'gap': p['gap'], 'rank': engine.pair_priority(p)} for p, b in options]})
            audit = engine.export_row_audit
            primary = [a for a in audit if a['option_number'] == 1]
            result=engine.result()
            from .app.services.results import transaction_groups,status_category
            reconciled={r['groupReconciliation']['id']:r['groupReconciliation'] for r in result.rows if r.get('groupReconciliation')}
            report['companies'][company] = {
                'raw_bank_rows': len(focus),
                'date_range': [str(min(t['date'] for t in focus)), str(max(t['date'] for t in focus))],
                'rows_with_categorized_evidence': sum(bool(engine.categorized_evidence.get(t['id'])) for t in focus),
                'reference_rows': len(refs), 'reference_outcomes': dict(counts),
                'repeated_raw_identity_rows': sum(t['duplicate_count'] > 1 for t in focus),
                'ownership_unverified_rows': sum(not t.get('ownership_verified') for t in focus),
                'primary_engine_states': dict(Counter(a['mapping_status'] for a in primary)),
                'queue_counts':dict(Counter(status_category(g['source']) for g in transaction_groups({'rows':result.rows}))),
                'balanced_groups':list(reconciled.values()),
                'reference_examples': dict(examples),
            }
            print(company, json.dumps({k:v for k,v in report['companies'][company].items() if k not in ('reference_examples','balanced_groups')}), flush=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    target = prior
    target.write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding='utf-8')
    print('Evidence:', target.relative_to(ROOT))


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw-only',action='store_true',help='Exclude accountant coding to check raw-only matching with COA ownership.')
    run(parser.parse_args().raw_only)
