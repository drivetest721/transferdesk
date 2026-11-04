"""Store customer and notification descriptions."""
from alembic import op
import sqlalchemy as sa
revision='0007_record_notes'
down_revision='0006_notification_reads'
branch_labels=None
depends_on=None

def upgrade():
    for table in ('customers','notification_rules'):
        if 'notes' not in {column['name'] for column in sa.inspect(op.get_bind()).get_columns(table)}:
            op.add_column(table,sa.Column('notes',sa.Text(),nullable=True))

def downgrade():
    for table in ('notification_rules','customers'):
        op.drop_column(table,'notes')
