"""Require managed temporary passwords to be changed; preserve all existing users."""
from alembic import op
import sqlalchemy as sa
revision='0011_user_password_lifecycle'
down_revision='0010_pending_bridge'
branch_labels=None
depends_on=None
def upgrade():
    if 'must_change_password' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('users')}:
        op.add_column('users',sa.Column('must_change_password',sa.Boolean(),nullable=False,server_default=sa.text('0')))
def downgrade():
    if 'must_change_password' in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('users')}:
        op.drop_column('users','must_change_password')
