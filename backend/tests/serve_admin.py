"""Isolated MySQL browser-test server. Never serves or resets the application database."""
from pathlib import Path
import sys
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from alembic.config import Config
from alembic import command
from backend.app.settings import database_url
from backend.app.database import metadata
from backend.app.main import create_app
import uvicorn

if __name__=='__main__':
    url=make_url(database_url()).set(database='qbo_transfer_desk_test').render_as_string(hide_password=False)
    assert make_url(url).database=='qbo_transfer_desk_test'
    if '--reset' in sys.argv:
        engine=create_engine(url);metadata.drop_all(engine)
        with engine.begin() as db:db.execute(text('DROP TABLE IF EXISTS alembic_version'))
        config=Config('backend/alembic.ini');config.attributes['database_url']=url;command.upgrade(config,'head')
    uvicorn.run(create_app(Path('backend/data/admin-ui'),database_url=url),host='127.0.0.1',port=8012)
