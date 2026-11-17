"""Idempotent local source import. No QuickBooks calls or notification delivery.

Run: python -m backend.bootstrap_real_data [--apply]
Reads supplied COA/raw CSVs, preserves original files and existing user records.
"""
import argparse
import csv
import hashlib
import json
import re
import uuid
from collections import defaultdict
from pathlib import Path
from sqlalchemy import select
from .app.settings import ROOT, database_url
from .app.storage import Storage, now
from .app.database import accounts, companies, uploaded_files, imports, runs, observations, candidates, reviews, review_history, workspace_preferences
from .app.registry import list_registry
from .app.audit import event
from .app.engine.models import EngineConfig, InputFile
from .app.engine.runner import ReconciliationEngine
from .app.engine.references import ReferencesMixin
from .app.services.imports import validate_batch
from .app.upload_security import scan_uploaded_file


def discover(root):
    ledger = []
    raw = []
    helper = ReferencesMixin()
    helper.normalize_header = lambda s: re.sub('[^a-z0-9]', '', str(s).lower())
    for directory in sorted(root.iterdir()):
        if not directory.is_dir() or not re.match(r'^\d{2}\. ', directory.name):
            continue
        company = directory.name.split('. ', 1)[1]
        for path in directory.glob('*.csv'):
            if 'coa' not in path.name.lower():
                continue
            for line, row in enumerate(csv.DictReader(path.open(encoding='utf-8-sig')), 2):
                name, kind = row.get('Account name', ''), row.get('Account type', '')
                suffix = helper.account_from_reference(company, name)
                ledger.append({'company': company, 'name': name, 'type': kind, 'suffix': suffix if re.fullmatch(r'\d{4}', suffix) else None, 'file': str(path), 'row': line})
        for directory_raw in directory.iterdir():
            if directory_raw.is_dir() and 'raw' in directory_raw.name.lower():
                raw.extend((company, p) for p in sorted(directory_raw.rglob('*.csv')))
    return ledger, raw


def sync_registry(storage, ledger):
    """COA proves ownership, not currency, bank-feed status or a full bank number."""
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        cos = {c['code']: dict(c) for c in db.sa.execute(select(companies)).mappings()}
        for item in ledger:
            if item['type'].lower() != 'bank' or not item['suffix']:
                continue
            co = cos.get(item['company'])
            if not co:
                raise ValueError('Create the real customer and company first: ' + item['company'])
            old = db.sa.execute(select(accounts).where(accounts.c.company_id == co['id'], accounts.c.last_four == item['suffix'])).mappings().first()
            provenance = f"COA source: {Path(item['file']).name}; row {item['row']}"
            if old:
                changes = {}
                if old['name'] in ('Verified upload metadata', 'Imported account ' + item['suffix']):
                    changes['name'] = item['name']
                if not old['ownership_verified']:
                    changes['ownership_verified'] = True
                details = json.loads(old['details'] or '{}')
                if provenance not in details.get('notes', ''):
                    details['notes'] = (details.get('notes', '') + '\n' + provenance).strip()
                    changes['details'] = json.dumps(details)
                if changes:
                    changes.update(updated=now(), version=old['version'] + 1)
                    db.sa.execute(accounts.update().where(accounts.c.id == old['id']).values(**changes))
                    event(db, 'bank_account.source_reconciled', 'bank_account', old['id'], before=dict(old), after={**dict(old), **changes})
            else:
                record = dict(id=uuid.uuid4().hex, company_id=co['id'], name=item['name'], bank_name='', pseudoname='', details=json.dumps({'notes': provenance}), last_four=item['suffix'], account_type='Bank', currency=None, ownership_verified=True, status='active', version=1, created=now(), updated=now())
                db.sa.execute(accounts.insert().values(**record))
                event(db, 'bank_account.created_from_coa', 'bank_account', record['id'], after=record)


def remove_known_fixtures(storage):
    """Remove only the exact two-line synthetic fixture, never filename heuristics."""
    fixture = {'Bank_5354.csv': 'Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx0143,-200.00\n', 'Bank_0143.csv': 'Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx5354,200.00\n'}
    removed = []
    with storage.connection(immediate=True) as db:
        for batch in db.sa.execute(select(imports)).mappings().all():
            files = db.sa.execute(select(uploaded_files).where(uploaded_files.c.import_id == batch['id'])).mappings().all()
            if len(files) != 2 or {f['filename'] for f in files} != set(fixture):
                continue
            if not all(bytes(f['content']).decode('utf-8-sig').replace('\r\n', '\n').strip() == fixture[f['filename']].strip() for f in files):
                continue
            ids = list(db.sa.execute(select(runs.c.id).where(runs.c.import_id == batch['id'])).scalars())
            for table in (review_history, reviews, candidates, observations):
                if ids: db.sa.execute(table.delete().where(table.c.run_id.in_(ids)))
            db.sa.execute(runs.delete().where(runs.c.import_id == batch['id']))
            db.sa.execute(uploaded_files.delete().where(uploaded_files.c.import_id == batch['id']))
            db.sa.execute(imports.delete().where(imports.c.id == batch['id']))
            event(db, 'demo.exact_fixture_removed', 'import', batch['id'], details={'run_ids': ids, 'reason': 'Exact synthetic two-line fixture; real imports and original audit history retained.'})
            removed.append(batch['id'])
    return len(removed)


def sync_intercompany_accounts(storage, ledger):
    """Use unique explicit Due To/From COA names, preserving any user mappings."""
    normalize = lambda value: re.sub('[^a-z0-9]', '', value.lower())
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        cos = list(db.sa.execute(select(companies).order_by(companies.c.code)).mappings())
        old = db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key == 'intercompany_accounts')).mappings().first()
        pairs = json.loads(old['data']) if old else []
        before = json.loads(json.dumps(pairs))
        for index, a in enumerate(cos):
            for b in cos[index + 1:]:
                if a['customer_id'] != b['customer_id']:
                    continue
                pair = next((p for p in pairs if {p['company_a'], p['company_b']} == {a['id'], b['id']}), None)
                if pair is None:
                    pair = {'company_a': a['id'], 'company_b': b['id'], 'account_a': '', 'account_b': ''}
                    pairs.append(pair)
                for source, target in ((a, b), (b, a)):
                    names = {r['name'] for r in ledger if r['company'] == source['code'] and normalize(r['name']).startswith('duetofrom') and normalize(target['code']) in normalize(r['name'])}
                    key = 'account_a' if pair['company_a'] == source['id'] else 'account_b'
                    if not pair.get(key) and len(names) == 1:
                        pair[key] = next(iter(names))
        if pairs != before:
            values = dict(key='intercompany_accounts', data=json.dumps(pairs), version=(old['version'] if old else 0) + 1, updated=now())
            if old:
                db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key == values['key']).values(**values))
            else:
                db.sa.execute(workspace_preferences.insert().values(**values))
            event(db, 'settings.intercompany_accounts.imported_from_coa', 'settings', 'intercompany_accounts', before=before, after=pairs)


def import_statements(storage, ledger, raw):
    registry = list_registry(storage)
    cos = {c['code']: c for c in registry['companies']}
    banks = {(a['company_code'], a['last_four']): a for a in registry['accounts'] if a['account_type'] == 'Bank'}
    bank_inputs, skipped = [], []
    # Use the established filename parser only during this explicit source import;
    # subsequent browser uploads always use the selected bank ID.
    from .app.engine.loaders import LoadersMixin
    loader = LoadersMixin()
    for company, path in raw:
        suffix, kind = loader.inferred_account(company, path.name)
        if (company, suffix) not in banks or kind != 'Bank':
            skipped.append({'company': company, 'filename': path.name, 'reason': 'Not a verified four-digit bank account (card, ambiguous or absent in COA).'})
            continue
        bank_inputs.append(InputFile(company=company, role='raw', path=path, filename=path.name, account=suffix, account_type='Bank', ownership_verified=True))
    source_hash = hashlib.sha256(''.join(f.company + f.account + hashlib.sha256(f.path.read_bytes()).hexdigest() for f in bank_inputs).encode()).hexdigest()
    existing_batch = None
    with storage.connection() as db:
        for encoded in db.sa.execute(select(imports.c.data)).scalars():
            old = json.loads(encoded)
            if old.get('source_dataset_hash') == source_hash:
                existing_batch = old
                break
    # Preserve supplied documents as DB blobs independently of the normalized
    # bank snapshots. Reference bundles are never treated as pending bank data.
    with storage.connection() as db:
        archived = any(json.loads(value).get('source_archive_hash') == source_hash for value in db.sa.execute(select(imports.c.data)).scalars())
    if not archived:
        original_files = []
        originals = {(co, path, 'raw') for co, path in raw}
        originals.update((r['company'], Path(r['file']), 'coa') for r in ledger)
        for co, path, role in sorted(originals, key=lambda value: str(value[1])):
            scan = scan_uploaded_file(path)
            original_files.append(dict(company=co, company_id=cos[co]['id'], role=role, filename=path.name, path=str(path), sha256=scan['sha256'], bytes=path.stat().st_size, security_scan=scan))
        storage.save_import(dict(id=uuid.uuid4().hex, created=now(), focus_company='NGASW', status='reference', registry_enforced=False, source_archive_hash=source_hash, files=original_files, summary={'purpose': 'Original supplied COA and raw documents; archival evidence, not runnable statements.', 'ledger_accounts': ledger}))
    if existing_batch:
        return existing_batch, skipped
    engine = ReconciliationEngine(EngineConfig('NGASW', storage.root/'source-validation'), bank_inputs).load()
    groups = defaultdict(list)
    for row in engine.transactions:
        groups[row['company'], row['account']].append(row)
    identifier = uuid.uuid4().hex
    folder = storage.root/'imports'/identifier
    folder.mkdir(parents=True)
    batch = dict(id=identifier, created=now(), focus_company='NGASW', status='validating', registry_enforced=True, registry_snapshot=registry, source_dataset_hash=source_hash, files=[], errors=[], source='Supplied real raw CSV dataset')
    for (company, suffix), rows in sorted(groups.items()):
        bank, co = banks[company, suffix], cos[company]
        path = folder/f'{company}_{suffix}.csv'
        with path.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['Date', 'Description', 'Amount'])
            writer.writerows((str(t['date']), t['description'], f"{t['cents']/100:.2f}") for t in rows)
        scan = scan_uploaded_file(path)
        batch['files'].append(dict(company=company, company_id=co['id'], company_version=co['version'], bank_account_id=bank['id'], account_version=bank['version'], account=suffix, account_type='Bank', currency=bank['currency'] or '', ownership_verified=bank['ownership_verified'], role='raw', filename=path.name, path=str(path), bytes=path.stat().st_size, sha256=scan['sha256'], security_scan=scan, source_files=[{'filename': f.filename, 'sha256': hashlib.sha256(f.path.read_bytes()).hexdigest()} for f in bank_inputs if f.company == company and f.account == suffix]))
    batch['summary'] = validate_batch(batch, folder/'validation', storage)
    batch['status'] = 'validated'
    storage.save_import(batch)
    return batch, skipped


from contextlib import contextmanager


@contextmanager
def bootstrap_lock(storage):
    # Share the worker's named MySQL lock to avoid concurrent consumption of
    # bootstrap jobs. Explicitly release it before returning a pooled connection.
    from sqlalchemy import text
    storage.initialize()
    name = 'transfer_desk_' + hashlib.sha256(str(storage.engine.url.database).encode()).hexdigest()[:24]
    with storage.engine.connect() as connection:
        if connection.execute(text('SELECT GET_LOCK(:name,0)'), {'name': name}).scalar_one() != 1:
            raise SystemExit('Stop the backend worker before applying the source bootstrap, then restart it after completion.')
        try:
            yield
        finally:
            connection.execute(text('SELECT RELEASE_LOCK(:name)'), {'name': name})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    ledger, raw = discover(ROOT/'Accu_VBO/VBO/Raw Data from QBO')
    print(json.dumps({'coa_rows': len(ledger), 'raw_source_files': len(raw), 'banks': {co: len({r['suffix'] for r in ledger if r['company'] == co and r['type'].lower() == 'bank' and r['suffix']}) for co in sorted({r['company'] for r in ledger})}}))
    if not args.apply:
        return
    storage = Storage(ROOT/'backend/data/service', database_url())
    if not storage.mysql:
        raise SystemExit('Configure the real MySQL database first.')
    with bootstrap_lock(storage):
        sync_registry(storage, ledger)
        sync_intercompany_accounts(storage, ledger)
        removed = remove_known_fixtures(storage)
        batch, skipped = import_statements(storage, ledger, raw)
        # Each company receives its own matching result over the same saved bank set.
        from .app.schemas import RunRequest
        from .app.services.jobs import enqueue
        from .app.services.reconciliation import process_run
        completed = []
        for company in sorted({f['company'] for f in batch['files']}):
            with storage.connection() as db:
                prior = db.sa.execute(select(runs).where(runs.c.status == 'completed')).mappings().all()
            if any(json.loads(r['config']).get('_source_snapshot', {}).get('source_dataset_hash') == batch['source_dataset_hash'] and json.loads(r['config'])['_source_snapshot']['focus_company'] == company for r in prior):
                continue
            if company == batch['focus_company']:
                focus_batch = batch
            else:
                focus_batch = {**batch, 'id': uuid.uuid4().hex, 'focus_company': company, 'created': now()}
                storage.save_import(focus_batch)
            run = enqueue(storage, RunRequest(import_id=focus_batch['id']))
            try:
                process_run(storage, run)
                completed.append({'company': company, 'run_id': run['id']})
            except Exception as exc:
                with storage.connection() as db:
                    db.sa.execute(runs.update().where(runs.c.id == run['id']).values(status='failed', updated=now(), error=str(exc)))
                raise
        report = {'removed_exact_fixture_imports': removed, 'bank_files': len(batch['files']), 'source_rows': sum(f['row_count'] for f in batch['files']), 'completed': completed, 'excluded_files': skipped}
        (storage.root/'real-data-bootstrap-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report))


if __name__ == '__main__':
    main()
