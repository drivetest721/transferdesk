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
    selected = {f['bank_account_id']: {**f, 'source_import_id': batch['id']} for f in batch['files']}
    with storage.connection() as db:
        saved = list(db.sa.execute(select(imports.c.data).order_by(imports.c.created.desc(), imports.c.id.desc())).scalars())
    for encoded in saved:
        old = json.loads(encoded)
        # Legacy imports and files that have not passed the upload scanner are not
        # silently promoted to reusable statements.
        if old['status'] != 'validated' or not old.get('registry_enforced'):
            continue
        for f in old['files']:
            bank = banks.get(f.get('bank_account_id'))
            co = companies.get(f['company'])
            if not bank or not co or bank['id'] in selected or f['role'] != 'raw':
                continue
            if f.get('security_scan', {}).get('status') != 'clean' or f.get('validation_status') != 'validated':
                continue
            if bank['version'] != f.get('account_version') or co['version'] != f.get('company_version'):
                continue
            selected[bank['id']] = {**f, 'source_import_id': old['id']}
    frozen = deepcopy(batch)
    frozen['files'] = list(selected.values())
    frozen['registry_snapshot'] = {**registry, 'companies': [c for c in registry['companies'] if c['customer_id'] == focus['customer_id']], 'accounts': [a for a in registry['accounts'] if a['customer_id'] == focus['customer_id']]}
    frozen['source_policy'] = 'Current upload plus latest validated, scanned snapshot per other active bank in this customer; replacement, not append.'
    return frozen


def restore_sources(storage, batch):
    grouped = {}
    for f in batch['files']:
        grouped.setdefault(f.get('source_import_id', batch['id']), []).append(f)
    for identifier, files in grouped.items():
        storage.restore_files({'id': identifier, 'files': files})
