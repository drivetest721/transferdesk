"""Reset operational test data without deleting the workspace configuration."""
import argparse
import base64
import json
import os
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
from .app.database import metadata, runs, posting_intents, workspace_preferences

# Only transfers (and the data they are built from) and logs are cleared.
# Settings are never touched: customers, companies, banks, users, preferences,
# QBO connections, bank capture mappings (realm / QBO bank IDs), QBO bank links,
# notification rules, extension pairing and posting history.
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


def reset(storage, apply=False):
    tables = [t for t in reversed(metadata.sorted_tables) if t.name in TABLES]
    with storage.engine.begin() as db:
        protected_runs=set(db.execute(select(posting_intents.c.run_id)).scalars())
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
                    'current_data_reset_at':json.loads(marker)['reset_at'] if marker else None,
                    'preserved_posting_runs':sorted(protected_runs)}
        backup = storage.root / 'reset-backups' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        backup.mkdir(parents=True, exist_ok=False)
        # Include original uploaded bytes as well as results and history.
        def encode(value):
            if isinstance(value, bytes):
                return {'base64': base64.b64encode(value).decode('ascii')}
            raise TypeError(type(value).__name__)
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
    return {'cleared':counts,'verified_empty':remaining,'verified_removable_empty':remaining,
            'verification_scope':'Only removable records are verified empty; posting recovery history is retained.',
            'remaining_total':remaining_total,'preserved_counts':preserved,'current_data_reset_at':stamp,
            'preserved_posting_runs':sorted(protected_runs),'backup':str(backup)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='Back up and clear operational data; otherwise only show counts.')
    args = parser.parse_args()
    url = database_url()
    if not url:
        raise SystemExit('Configure backend/.env first. No database was changed.')
    storage = Storage(os.environ.get('QBO_DATA_DIR', ROOT/'backend/data/service'), url)
    storage.initialize()
    try:
        print(json.dumps(reset(storage, args.apply), indent=2))
    except RuntimeError as error:
        raise SystemExit(str(error))
    finally:
        storage.engine.dispose()


if __name__ == '__main__':
    main()
