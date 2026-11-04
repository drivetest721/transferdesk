"""Per-user notification archive state."""
from alembic import op
import sqlalchemy as sa
revision='0008_notification_archive'
down_revision='0007_record_notes'
branch_labels=None
depends_on=None

def upgrade():
    if 'archived_at' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('notification_reads')}:
        op.add_column('notification_reads',sa.Column('archived_at',sa.String(40),nullable=True))

def downgrade():op.drop_column('notification_reads','archived_at')
