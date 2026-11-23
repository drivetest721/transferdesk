"""Stable source aliases, verified receipts and durable realm execution leases."""
from alembic import op
from backend.app.database import posting_identities,posting_aliases,posting_receipts,posting_realm_locks
revision='0015_qbo_execution'
down_revision='0014_qbo_posting_plans'
branch_labels=None
depends_on=None
def upgrade():
    for table in (posting_identities,posting_aliases,posting_receipts,posting_realm_locks):table.create(op.get_bind(),checkfirst=True)
def downgrade():
    for table in (posting_realm_locks,posting_receipts,posting_aliases,posting_identities):table.drop(op.get_bind(),checkfirst=True)
