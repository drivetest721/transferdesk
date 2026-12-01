"""Database administration; passwords are read interactively, never in CLI arguments."""
import argparse
from getpass import getpass
from pathlib import Path
import re
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from alembic.config import Config
from alembic import command
from .app.settings import database_url,ROOT
from .app.storage import Storage


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['migrate','create-admin','create-developer','import-legacy','schema','check-config','sync-config','sync-qbo-tokens'])
    parser.add_argument('--company',help='Company code to import configured OAuth tokens for')
    args=parser.parse_args()
    url=database_url()
    if args.action=='schema':
        from sqlalchemy.schema import CreateTable,CreateIndex
        from sqlalchemy.dialects.mysql import dialect
        from .app.database import metadata
        script='-- Transfer Desk MySQL schema; apply versioned migrations for the application.\n'
        for table in metadata.sorted_tables:
            script+=str(CreateTable(table).compile(dialect=dialect()))+';\n'
            for index in table.indexes:script+=str(CreateIndex(index).compile(dialect=dialect()))+';\n'
        (ROOT/'backend/schema.sql').write_text(script,encoding='utf-8');return
    if not url:raise SystemExit('Configure QBO_DATABASE_URL in backend/.env first')
    if args.action=='migrate':
        parsed=make_url(url)
        if parsed.drivername!='mysql+pymysql':raise SystemExit('Use a mysql+pymysql URL')
        if not re.fullmatch(r'[A-Za-z0-9_]+',parsed.database or ''):raise SystemExit('Use a database name with letters, digits and underscores')
        server=create_engine(parsed._replace(database=None))
        with server.begin() as db:db.execute(text(f'CREATE DATABASE IF NOT EXISTS `{parsed.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci'))
        config=Config(str(ROOT/'backend/alembic.ini'));config.attributes['database_url']=url
        command.upgrade(config,'head');print('MySQL database and migrations are ready.')
        storage=Storage(ROOT/'backend/data/service',url);storage.initialize()
        from .app.services.backfill_transactions import backfill
        print('Raw transaction register:',backfill(storage));storage.engine.dispose();return
    storage=Storage(ROOT/'backend/data/service',url);storage.initialize()
    if args.action=='sync-qbo-tokens':
        from .app import customer_config
        from .app.database import companies
        from .app.services.qbo_token_sync import import_tokens
        from fastapi import HTTPException
        from sqlalchemy import select
        customer_config.STORAGE=storage
        if not args.company:raise SystemExit('Specify --company COMPANY_CODE. Tokens are imported separately for each company.')
        with storage.connection() as db:co=db.sa.execute(select(companies).where(companies.c.code==args.company)).mappings().first()
        if not co:raise SystemExit('Company code was not found.')
        try:
            result=import_tokens(storage,co['id'])
            print('Authorization:',result['connection']['status'],'/','imported' if result['imported'] else 'existing encrypted authorization retained')
        except HTTPException as exc:raise SystemExit(exc.detail)
        finally:storage.engine.dispose()
        return
    if args.action in ('create-admin','create-developer'):
        from .app.auth import create_user
        username=input('Admin username: ').strip();display_name=input('Display name: ').strip()
        password=getpass('Password (at least 12 characters): ')
        if password!=getpass('Confirm password: '):raise SystemExit('Passwords did not match')
        create_user(storage,username,display_name,password,role='developer' if args.action=='create-developer' else 'manager');print('User created.');return
    if args.action in ('check-config','sync-config'):
        from .app.customer_config import sync
        report=sync(storage,actor='manage.py',dry_run=args.action=='check-config')
        print('Customer configuration:',report['file'] or '(not set)')
        print('Mode:','check only, nothing written' if args.action=='check-config' else 'applied')
        for label in report['applied']:print('  NEW   ',label)
        for label in report['unchanged']:print('  OK    ',label)
        for problem in report['errors']:print('  ISSUE ',problem)
        storage.engine.dispose()
        if any('not verified' not in problem for problem in report['errors']):raise SystemExit(1)
        return
    if args.action=='import-legacy':
        from .app.migration import import_legacy
        print(import_legacy(storage,Path(input('Existing desk.sqlite3 path: ').strip())))


if __name__=='__main__':main()
