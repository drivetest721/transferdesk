"""Encrypted QBO OAuth connections and read-only fetch snapshots."""
from alembic import op
from backend.app.database import qbo_connections,qbo_oauth_states,qbo_bank_links,qbo_fetches
revision='0009_qbo_connections'
down_revision='0008_notification_archive'
branch_labels=None
depends_on=None
def upgrade():
    for table in (qbo_connections,qbo_oauth_states,qbo_bank_links,qbo_fetches):table.create(op.get_bind(),checkfirst=True)
def downgrade():
    for table in (qbo_fetches,qbo_bank_links,qbo_oauth_states,qbo_connections):table.drop(op.get_bind())
