"""Persistent profile, alert, posting-policy and intercompany-account settings."""
from alembic import op
from backend.app.database import user_preferences,workspace_preferences
revision='0002_reference_pages'
down_revision='0001_company_administration'
branch_labels=None
depends_on=None


def upgrade():
    user_preferences.create(op.get_bind(),checkfirst=True)
    workspace_preferences.create(op.get_bind(),checkfirst=True)


def downgrade():raise RuntimeError('Restore a verified backup instead of dropping saved settings')
