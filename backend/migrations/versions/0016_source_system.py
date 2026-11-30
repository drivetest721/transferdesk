"""Record where runs, transactions and transfers came from (e.g. AV_EXTENSION).

Additive: one column on runs, transaction_observations and match_candidates.
Existing rows default to FILE_UPLOAD; runs built from captured pending
observations are relabelled from the capture method saved in their config.
"""
import json
from alembic import op
import sqlalchemy as sa

revision='0016_source_system'
down_revision='0015_qbo_execution'
branch_labels=None
depends_on=None
TABLES=('runs','transaction_observations','match_candidates')
BY_CAPTURE_METHOD={'PASSIVE_QBO_BROWSER':'AV_EXTENSION','USER_SUPPLIED_QBO_JSON':'QBO_JSON_IMPORT','MOCK_BROWSER':'MOCK_BROWSER'}


def upgrade():
    bind=op.get_bind()
    for table in TABLES:
        if 'source_system' not in {c['name'] for c in sa.inspect(bind).get_columns(table)}:
            op.add_column(table,sa.Column('source_system',sa.String(40),nullable=False,server_default='FILE_UPLOAD'))
    # Relabel runs that were built from pending observations.
    for run_id,config in bind.execute(sa.text("SELECT id,config FROM runs WHERE config LIKE '%pending_observations%'")).all():
        try:batch=json.loads(config).get('_source_snapshot',{})
        except ValueError:continue
        if batch.get('source_kind')!='pending_observations':continue
        values={BY_CAPTURE_METHOD.get(r.get('capture_method'),'QBO_JSON_IMPORT') for f in batch.get('files',[]) for r in f.get('pending_rows',[])}
        if not values:continue
        source=values.pop() if len(values)==1 else 'MIXED'
        for table,column in (('runs','id'),('transaction_observations','run_id'),('match_candidates','run_id')):
            bind.execute(sa.text(f'UPDATE {table} SET source_system=:s WHERE {column}=:r'),{'s':source,'r':run_id})


def downgrade():
    for table in TABLES:
        if 'source_system' in {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}:
            op.drop_column(table,'source_system')
