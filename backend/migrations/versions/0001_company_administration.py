"""Company administration, durable reconciliation records, auth and audit logs."""
from alembic import op
from backend.app.database import metadata
revision='0001_company_administration'
down_revision=None
branch_labels=None
depends_on=None


def upgrade():metadata.create_all(op.get_bind())


def downgrade():
    raise RuntimeError('Destructive downgrade is disabled. Restore a verified database backup instead.')
