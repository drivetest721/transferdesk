"""Team contact details, company responsibilities and future posting preferences."""
import json
from alembic import op
from sqlalchemy import Column,String,inspect,select
from backend.app.database import users,user_preferences,longtext
revision='0005_team_details'
down_revision='0004_workspace_roles'
branch_labels=None
depends_on=None


def upgrade():
    bind=op.get_bind();existing={c['name'] for c in inspect(bind).get_columns('users')}
    if 'email' not in existing:op.add_column('users',Column('email',String(254),nullable=False,server_default=''))
    if 'team_details' not in existing:op.add_column('users',Column('team_details',longtext))
    for row in bind.execute(select(user_preferences)).mappings():
        email=json.loads(row['data']).get('profile',{}).get('email','')
        if email:bind.execute(users.update().where(users.c.id==row['user_id'],users.c.email=='').values(email=email))


def downgrade():raise RuntimeError('Restore a backup to reverse team metadata changes')
