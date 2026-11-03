"""Replace legacy roles without changing user identities or review history."""
from alembic import op
from sqlalchemy import text
revision='0004_workspace_roles'
down_revision='0003_admin_context_notifications'
branch_labels=None
depends_on=None


def upgrade():
    bind=op.get_bind()
    bind.execute(text("UPDATE users SET role='manager',version=version+1 WHERE role='admin'"))
    bind.execute(text("UPDATE users SET role='reviewer',version=version+1 WHERE role='accountant'"))


def downgrade():raise RuntimeError('Restore a backup to reverse user permission changes')
