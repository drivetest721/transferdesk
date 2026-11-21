"""Durable read-only QBO posting plans and future operation/attempt records."""
from alembic import op
from backend.app.database import posting_intents,posting_operations,posting_source_links,posting_attempts

revision='0014_qbo_posting_plans'
down_revision='0013_statement_transactions'
branch_labels=None
depends_on=None

def upgrade():
    for table in (posting_intents,posting_operations,posting_source_links,posting_attempts):
        table.create(op.get_bind(),checkfirst=True)

def downgrade():
    for table in (posting_attempts,posting_source_links,posting_operations,posting_intents):
        table.drop(op.get_bind(),checkfirst=True)
