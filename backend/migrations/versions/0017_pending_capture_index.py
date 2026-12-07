"""Index the latest capture instead of decoding every historical bank payload."""
import json
from datetime import datetime,timezone
from alembic import op
import sqlalchemy as sa

revision='0017_pending_capture_index'
down_revision='0016_source_system'
branch_labels=None
depends_on=None
TABLE='pending_observation_batches'
INDEX='ix_pending_latest_capture'


def upgrade():
    bind=op.get_bind()
    if 'captured_at' not in {c['name'] for c in sa.inspect(bind).get_columns(TABLE)}:
        op.add_column(TABLE,sa.Column('captured_at',sa.String(40),nullable=False,server_default=''))
    # Page through old payloads so deployment memory does not scale with history.
    after=''
    while True:
        rows=bind.execute(sa.text(f'SELECT id,data FROM {TABLE} WHERE id>:after AND captured_at=:empty ORDER BY id LIMIT 100'),{'after':after,'empty':''}).all()
        if not rows:break
        for identifier,data in rows:
            stamp=datetime.fromisoformat(json.loads(data)['captured_at']).astimezone(timezone.utc).isoformat()
            bind.execute(sa.text(f'UPDATE {TABLE} SET captured_at=:stamp WHERE id=:id'),{'stamp':stamp,'id':identifier})
        after=rows[-1][0]
    if INDEX not in {i['name'] for i in sa.inspect(bind).get_indexes(TABLE)}:
        op.create_index(INDEX,TABLE,['mapping_id','captured_at','created'])


def downgrade():
    op.drop_index(INDEX,table_name=TABLE)
    op.drop_column(TABLE,'captured_at')
