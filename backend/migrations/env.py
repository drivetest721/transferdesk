from alembic import context
from sqlalchemy import create_engine
from backend.app.database import metadata
from backend.app.settings import database_url

url=context.config.attributes.get('database_url') or database_url()
if not url:raise RuntimeError('Configure QBO_DATABASE_URL in backend/.env')
engine=create_engine(url,pool_pre_ping=True)
with engine.connect() as connection:
    context.configure(connection=connection,target_metadata=metadata)
    with context.begin_transaction():context.run_migrations()
