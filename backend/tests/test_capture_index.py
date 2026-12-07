import importlib
import json
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine,text,inspect


def test_capture_index_migration_backfills_utc_and_is_repeatable(tmp_path):
    engine=create_engine('sqlite+pysqlite:///'+str(tmp_path/'migration.sqlite3'))
    migration=importlib.import_module('backend.migrations.versions.0017_pending_capture_index')
    with engine.begin() as db:
        db.execute(text('CREATE TABLE pending_observation_batches (id VARCHAR(64) PRIMARY KEY, mapping_id VARCHAR(32), data TEXT, created VARCHAR(40))'))
        for identifier,stamp in [('a','2026-12-07T11:00:00+05:30'),('b','2026-12-07T06:00:00+00:00')]:
            db.execute(text('INSERT INTO pending_observation_batches VALUES (:id,:mapping,:data,:created)'),{'id':identifier,'mapping':'bank','data':json.dumps({'captured_at':stamp}),'created':stamp})
        with Operations.context(MigrationContext.configure(db)):
            migration.upgrade()
            migration.upgrade()
        assert db.execute(text('SELECT id FROM pending_observation_batches ORDER BY captured_at DESC LIMIT 1')).scalar_one()=='b'
        assert 'ix_pending_latest_capture' in {i['name'] for i in inspect(db).get_indexes('pending_observation_batches')}
    engine.dispose()
