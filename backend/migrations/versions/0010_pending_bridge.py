"""Add scoped fixture-only pending staging; existing tables/data are unchanged."""
from alembic import op
from backend.app.database import pending_mappings,pending_tokens,pending_batches,pending_observations
revision='0010_pending_bridge'
down_revision='0009_qbo_connections'
branch_labels=None
depends_on=None

def upgrade():
    for table in (pending_mappings,pending_tokens,pending_batches,pending_observations):
        table.create(op.get_bind(),checkfirst=True)

def downgrade():
    for table in (pending_observations,pending_batches,pending_tokens,pending_mappings):
        table.drop(op.get_bind())
