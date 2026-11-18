"""Persist notes and user-specific in-app mentions independently of email rules."""
from alembic import op
from backend.app.database import collaboration_notes,mention_notifications
revision='0012_collaboration_notes'
down_revision='0011_user_password_lifecycle'
branch_labels=None
depends_on=None

def upgrade():
    collaboration_notes.create(op.get_bind(),checkfirst=True)
    mention_notifications.create(op.get_bind(),checkfirst=True)

def downgrade():
    mention_notifications.drop(op.get_bind(),checkfirst=True)
    collaboration_notes.drop(op.get_bind(),checkfirst=True)
