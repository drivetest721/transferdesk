"""Reset operational test data without deleting the workspace configuration."""
import argparse
import base64
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import select, func, delete

# Support both `python backend/reset_test_data.py` and `python -m backend.reset_test_data`.
if __package__ in (None, ''):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = 'backend'

from .app.settings import ROOT, database_url
from .app.storage import Storage
from .app.database import metadata, runs, posting_intents

TABLES = {
    'imports', 'uploaded_files', 'runs', 'transaction_observations',
    'match_candidates', 'reviews', 'review_history', 'audit_events',
    'request_logs', 'notification_reads', 'notification_outbox',
    'pending_observation_batches', 'pending_observations', 'qbo_fetches',
    'collaboration_notes', 'mention_notifications', 'statement_transactions',
    # Bank capture mappings created from customers.json (the rows listed under
    # "Pending transactions captured by the AV extension"). They are recreated by
    # `python -m backend.manage sync-config` or a backend restart.
    'pending_bank_mappings',
}
RESTORE_HINT = ('Bank capture mappings were cleared. Before capturing again run '
                '`python -m backend.manage sync-config` (or restart the backend) to recreate them from customers.json.')


def reset(storage, apply=False):
    tables = [t for t in reversed(metadata.sorted_tables) if t.name in TABLES]
    with storage.engine.begin() as db:
        if apply and db.execute(select(func.count()).select_from(posting_intents)).scalar_one():
            raise RuntimeError('Posting plans exist. Operational reset is blocked to preserve posting identities and duplicate-prevention history.')
        if db.execute(select(func.count()).select_from(runs).where(runs.c.status.in_(['queued','running']))).scalar_one():
            raise RuntimeError('Matching is queued or running. Finish those runs before resetting.')
        counts = {t.name: db.execute(select(func.count()).select_from(t)).scalar_one() for t in tables}
        if not apply:
            return {'preview': counts}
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
            db.execute(delete(table))
        remaining={t.name:db.execute(select(func.count()).select_from(t)).scalar_one() for t in tables}
        if any(remaining.values()):
            raise RuntimeError('Reset verification failed. Changes have been rolled back; the backup is retained.')
    return {'cleared': counts, 'verified_empty':remaining,'backup': str(backup),'next_step':RESTORE_HINT}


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
