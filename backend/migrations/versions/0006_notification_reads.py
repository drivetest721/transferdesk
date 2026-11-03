"""Per-user notification inbox read receipts."""
from alembic import op
from backend.app.database import notification_reads
revision='0006_notification_reads'
down_revision='0005_team_details'
branch_labels=None
depends_on=None

def upgrade():notification_reads.create(op.get_bind(),checkfirst=True)
def downgrade():raise RuntimeError('Restore a backup to reverse notification read receipts')
