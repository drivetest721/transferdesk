"""Freeze bank snapshots from validated, scanned DB uploads for reproducible runs."""
from copy import deepcopy
import json
from sqlalchemy import select
from ..database import imports
from ..registry import list_registry


def freeze_sources(storage, batch):
    if batch.get('source_kind')=='pending_observations':
        return deepcopy(batch)  # Pending and uploaded statement snapshots never mix.
    if not batch.get('registry_enforced'):
        return batch
    registry = list_registry(storage)
    focus = next(c for c in registry['companies'] if c['code'] == batch['focus_company'])
    banks = {a['id']: a for a in registry['accounts'] if a['customer_id'] == focus['customer_id'] and a['effective_active'] and a['account_type'] == 'Bank'}
    companies = {c['code']: c for c in registry['companies']}
    selected = [{**f, 'source_import_id': batch['id']} for f in batch['files']]
    coverage = {}
    for f in selected:
        coverage.setdefault(f['bank_account_id'], []).append((f.get('first_date'), f.get('last_date')))
    from ..current_data import reset_cutoff
    cutoff=reset_cutoff(storage)
    with storage.connection() as db:
        saved = list(db.sa.execute(select(imports.c.data).where(imports.c.created>=cutoff).order_by(imports.c.created.desc(), imports.c.id.desc())).scalars())
    for encoded in saved:
        old = json.loads(encoded)
        # Legacy imports and files that have not passed the upload scanner are not
        # silently promoted to reusable statements.
        if old['status'] != 'validated' or not old.get('registry_enforced') or old.get('source_kind')=='pending_observations':
            continue
        for f in old['files']:
            bank = banks.get(f.get('bank_account_id'))
            co = companies.get(f['company'])
            if not bank or not co or f['role'] != 'raw':
                continue
            if f.get('security_scan', {}).get('status') != 'clean' or f.get('validation_status') != 'validated':
                continue
            if bank['company_code'] != f['company'] or bank['last_four'] != f.get('account'):
                continue
            intervals=coverage.get(bank['id'], [])
            first,last=f.get('first_date'),f.get('last_date')
            if intervals and (not first or not last or any(not a or not b for a,b in intervals)):
                continue  # Unknown old coverage must not silently overlap newer data.
            if first and last:
                # Check union coverage, not just one newer interval.
                from datetime import date,timedelta
                cursor=date.fromisoformat(first);end=date.fromisoformat(last)
                for a,b in sorted(intervals):
                    if date.fromisoformat(a)>cursor:break
                    cursor=max(cursor,date.fromisoformat(b)+timedelta(days=1))
                if cursor>end:continue
            selected.append({**f, 'source_import_id': old['id'],
                             'excluded_date_ranges':[[a,b] for a,b in intervals if a and b],
                             'account_version':bank['version'], 'company_version':co['version'],
                             'currency':bank.get('currency',''), 'ownership_verified':bank.get('ownership_verified',False)})
            coverage.setdefault(bank['id'], []).append((first,last))
    frozen = deepcopy(batch)
    frozen['files'] = selected
    frozen['registry_snapshot'] = {**registry, 'companies': [c for c in registry['companies'] if c['customer_id'] == focus['customer_id']], 'accounts': [a for a in registry['accounts'] if a['customer_id'] == focus['customer_id']]}
    frozen['source_policy'] = 'Current upload plus validated scanned date coverage for active banks in this customer. Newer coverage replaces overlapping dates; earlier nonoverlapping months remain available.'
    return frozen


def restore_sources(storage, batch):
    grouped = {}
    for f in batch['files']:
        grouped.setdefault(f.get('source_import_id', batch['id']), []).append(f)
    for identifier, files in grouped.items():
        storage.restore_files({'id': identifier, 'files': files})
