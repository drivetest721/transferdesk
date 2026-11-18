"""Retain validated raw entries before matching, for the read-only register."""
from alembic import op
from backend.app.database import statement_transactions
revision='0013_statement_transactions'
down_revision='0012_collaboration_notes'
branch_labels=None
depends_on=None
def upgrade():statement_transactions.create(op.get_bind(),checkfirst=True)
def downgrade():statement_transactions.drop(op.get_bind(),checkfirst=True)
