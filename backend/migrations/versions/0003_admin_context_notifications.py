"""Customer context, company/bank details and durable notification delivery."""
from alembic import op
from sqlalchemy import inspect,Column,String,Text,select
from backend.app.database import customers,companies,notification_rules,notification_outbox,longtext
revision='0003_admin_context_notifications'
down_revision='0002_reference_pages'
branch_labels=None
depends_on=None
DEFAULT_CUSTOMER='00000000000000000000000000000001'


def upgrade():
    bind=op.get_bind();customers.create(bind,checkfirst=True)
    additions={'companies':[Column('customer_id',String(32)),Column('pseudoname',String(80),nullable=False,server_default=''),Column('details',longtext)],
               'bank_accounts':[Column('pseudoname',String(80),nullable=False,server_default=''),Column('details',longtext),Column('account_number_encrypted',longtext)]}
    for table,columns in additions.items():
        existing={c['name'] for c in inspect(bind).get_columns(table)}
        for column in columns:
            if column.name not in existing:op.add_column(table,column)
    if bind.dialect.name=='mysql' and not any(fk['referred_table']=='customers' for fk in inspect(bind).get_foreign_keys('companies')):
        op.create_foreign_key('fk_company_customer','companies','customers',['customer_id'],['id'])
    from backend.app.storage import now
    if bind.execute(select(companies.c.id).limit(1)).first():
        if not bind.execute(select(customers.c.id).where(customers.c.id==DEFAULT_CUSTOMER)).first():
            bind.execute(customers.insert().values(id=DEFAULT_CUSTOMER,name='Existing customer',pseudoname='',status='active',version=1,created=now(),updated=now()))
        bind.execute(companies.update().where(companies.c.customer_id==None).values(customer_id=DEFAULT_CUSTOMER))
    notification_rules.create(bind,checkfirst=True);notification_outbox.create(bind,checkfirst=True)


def downgrade():raise RuntimeError('Restore a verified backup instead of dropping customer and notification history')
