"""Reset operational test data without deleting the workspace configuration."""
import argparse
import base64
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import select, func, delete, false

# Support both `python backend/reset_test_data.py` and `python -m backend.reset_test_data`.
if __package__ in (None, ''):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = 'backend'

from .app.settings import ROOT, database_url
from .app.storage import Storage
from .app.database import metadata, runs, posting_intents, posting_operations, workspace_preferences, application_state

# Only transfers (and the data they are built from) and logs are cleared.
# Workspace configuration is preserved: customers, companies, banks, users, preferences,
# QBO connections, bank capture mappings (realm / QBO bank IDs), QBO bank links,
# notification rules, extension bank mappings and posting history. Active
# extension capture sessions expire at the reset marker and must be paired again.
TRANSFER_TABLES = {
    'imports', 'uploaded_files', 'statement_transactions',          # uploaded bank files
    'pending_observation_batches', 'pending_observations',          # rows captured by the AV extension
    'qbo_fetches',                                                  # old QBO API fetches
    'runs', 'transaction_observations', 'match_candidates',         # matching runs and transfers
    'reviews', 'review_history', 'collaboration_notes',             # transfer approvals and notes
}
LOG_TABLES = {
    'audit_events', 'request_logs',
    'notification_reads', 'notification_outbox', 'mention_notifications',
}
TABLES = TRANSFER_TABLES | LOG_TABLES
POSTING_TABLES={t.name for t in metadata.sorted_tables if t.name.startswith('qbo_posting_')}


def transaction_files(storage):
    root=storage.root.resolve()
    paths=[root/name for name in ('imports','runs','reset-backups','migration-validation') if (root/name).exists()]
    for name in ('application.log','worker.log','worker-events.log'):
        paths.extend(path for path in root.glob(name+'*') if path.is_file() and (path.name==name or path.name.startswith(name+'.') and path.name[len(name)+1:].isdigit()))
    for path in paths:
        if path.is_symlink() or getattr(path,'is_junction',lambda:False)() or not path.resolve().is_relative_to(root) or path.resolve()==root:
            raise RuntimeError('Refusing to remove a transaction path outside the service data directory: '+str(path))
    return paths


def reset(storage, apply=False, include_posting_history=False, fresh_start=False):
    include_posting_history=include_posting_history or fresh_start
    files=transaction_files(storage) if fresh_start else []
    selected=TABLES|POSTING_TABLES if include_posting_history else TABLES
    tables = [t for t in reversed(metadata.sorted_tables) if t.name in selected]
    with storage.engine.begin() as db:
        db.execute(select(application_state.c.id).where(application_state.c.id==1).with_for_update()).first()
        if include_posting_history and db.execute(select(func.count()).select_from(posting_operations).where(posting_operations.c.status.in_(['executing','uncertain']))).scalar_one():
            raise RuntimeError('A QBO posting is executing or uncertain. Resolve it before deleting local posting history.')
        protected_runs=set() if include_posting_history else set(db.execute(select(posting_intents.c.run_id)).scalars())
        protected_imports=set(db.execute(select(runs.c.import_id).where(runs.c.id.in_(protected_runs))).scalars()) if protected_runs else set()
        # Posting recovery needs its original run, approval and audit evidence.
        # Keep those records rather than erasing the duplicate-prevention ledger.
        def removable(table):
            if protected_runs:
                if table.name in LOG_TABLES or table.name=='collaboration_notes':
                    return false()  # retain all history
                if table.name=='runs':return ~table.c.id.in_(protected_runs)
                if 'run_id' in table.c:return ~table.c.run_id.in_(protected_runs)
                if table.name=='imports':return ~table.c.id.in_(protected_imports)
                if 'import_id' in table.c:return ~table.c.import_id.in_(protected_imports)
            return True
        if db.execute(select(func.count()).select_from(runs).where(runs.c.status.in_(['queued','running']))).scalar_one():
            raise RuntimeError('Matching is queued or running. Finish those runs before resetting.')
        totals={t.name:db.execute(select(func.count()).select_from(t)).scalar_one() for t in tables}
        counts = {t.name: db.execute(select(func.count()).select_from(t).where(removable(t))).scalar_one() for t in tables}
        preserved={name:totals[name]-counts[name] for name in totals}
        from .app.current_data import RESET_KEY
        marker=db.execute(select(workspace_preferences.c.data).where(workspace_preferences.c.key==RESET_KEY)).scalar_one_or_none()
        if not apply:
            return {'preview':counts,'remaining_total':totals,'preserved_counts':preserved,
                    'include_posting_history':include_posting_history,
                    'fresh_start':fresh_start,'transaction_paths_to_clear':[str(path) for path in files],
                    'warning':('All local transaction files, backups and posting history will be permanently deleted without a new backup. QuickBooks entries are not undone.' if fresh_start else 'Local posting receipts and duplicate-prevention history will be deleted; QuickBooks entries are not undone.') if include_posting_history else None,
                    'current_data_reset_at':json.loads(marker)['reset_at'] if marker else None,
                    'preserved_posting_runs':sorted(protected_runs)}
        backup=None
        # Include original uploaded bytes as well as results and history.
        def encode(value):
            if isinstance(value, bytes):
                return {'base64': base64.b64encode(value).decode('ascii')}
            raise TypeError(type(value).__name__)
        if not fresh_start:
            backup = storage.root / 'reset-backups' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            backup.mkdir(parents=True, exist_ok=False)
            payload = {t.name: [dict(r) for r in db.execute(select(t)).mappings()] for t in tables}
            (backup / 'operational-data.json').write_text(json.dumps(payload, default=encode), encoding='utf-8')
        for table in tables:
            db.execute(delete(table).where(removable(table)))
        remaining={t.name:db.execute(select(func.count()).select_from(t).where(removable(t))).scalar_one() for t in tables}
        if any(remaining.values()):
            raise RuntimeError('Reset verification failed. Changes have been rolled back; the backup is retained.')
        remaining_total={t.name:db.execute(select(func.count()).select_from(t)).scalar_one() for t in tables}
        # A retained recovery run must not become the "latest" visible data after
        # captures are cleared. Advance current-data visibility atomically.
        from .app.storage import now
        stamp=now()
        previous=db.execute(select(workspace_preferences.c.version).where(workspace_preferences.c.key==RESET_KEY)).scalar_one_or_none()
        value={'data':json.dumps({'reset_at':stamp}),'version':(previous or 0)+1,'updated':stamp}
        if previous is None:db.execute(workspace_preferences.insert().values(key=RESET_KEY,**value))
        else:db.execute(workspace_preferences.update().where(workspace_preferences.c.key==RESET_KEY).values(**value))
        if fresh_start:
            for row in db.execute(select(workspace_preferences)).mappings():
                if row['key'].startswith('pending_processing_') and not json.loads(row['data']).get('automatic'):
                    db.execute(workspace_preferences.update().where(workspace_preferences.c.key==row['key']).values(data=json.dumps({'automatic':True}),version=row['version']+1,updated=stamp))
    cleared_paths=[]
    for path in files:
        # Recheck absolute targets immediately before recursive removal.
        if path.is_symlink() or getattr(path,'is_junction',lambda:False)() or not path.resolve().is_relative_to(storage.root.resolve()):
            raise RuntimeError('Database reset completed, but a transaction path changed. File cleanup stopped: '+str(path))
        try:
            if path.is_dir():shutil.rmtree(path)
            elif path.exists():path.write_bytes(b'')
        except OSError as exc:
            raise RuntimeError('Database reset completed, but file cleanup failed. Stop the service and rerun --fresh-start: '+str(path)) from exc
        cleared_paths.append(str(path))
    return {'cleared':counts,'verified_empty':remaining,'verified_removable_empty':remaining,
            'verification_scope':'All selected operational and posting-history tables are verified empty.' if include_posting_history else 'Only removable records are verified empty; posting recovery history is retained.',
            'include_posting_history':include_posting_history,
            'fresh_start':fresh_start,'cleared_transaction_paths':cleared_paths,
            'remaining_total':remaining_total,'preserved_counts':preserved,'current_data_reset_at':stamp,
            'preserved_posting_runs':sorted(protected_runs),'backup':str(backup) if backup else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Back up and clear operational data; otherwise only show counts.')
    parser.add_argument('--include-posting-history',action='store_true',help='Full local reset: also delete posting receipts and duplicate-prevention history. Does not undo entries already created in QuickBooks.')
    parser.add_argument('--fresh-start',action='store_true',help='Irreversible fresh start: remove ALL local transaction/posting history, stored transaction files, old reset backups and logs. Keep company/bank configuration and login access, and enable automatic matching. Creates no backup. Stop the service first.')
    args = parser.parse_args()
    url = database_url()
    if not url:
        raise SystemExit('Configure backend/.env first. No database was changed.')
    storage = Storage(os.environ.get('QBO_DATA_DIR', ROOT/'backend/data/service'), url)
    storage.initialize()
    try:
        print(json.dumps(reset(storage,args.apply,include_posting_history=args.include_posting_history,fresh_start=args.fresh_start),indent=2))
    except RuntimeError as error:
        raise SystemExit(str(error))
    finally:
        storage.engine.dispose()


if __name__ == '__main__':
    main()
