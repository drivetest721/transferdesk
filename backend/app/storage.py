"""SQLAlchemy-backed persistent storage. MySQL in production; isolated SQLite in tests."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import json
from sqlalchemy import create_engine, text, select, delete, event as sa_event
from .database import metadata, imports, runs, uploaded_files, observations, candidates, application_state


def now():
    return datetime.now(timezone.utc).isoformat()


class Rows:
    def __init__(self,result):
        self.result=result
        self.rowcount=result.rowcount
    def fetchone(self):
        row=self.result.mappings().fetchone()
        return dict(row) if row else None
    def fetchall(self):return [dict(r) for r in self.result.mappings().all()]
    def __iter__(self):return iter(self.fetchall())


class Connection:
    def __init__(self,connection):self.sa=connection
    def execute(self,statement,parameters=()):
        if not isinstance(statement,str):return self.sa.execute(statement,parameters or {})
        if isinstance(parameters,(tuple,list)):
            chunks=statement.split('?')
            if len(chunks)-1!=len(parameters):raise ValueError('SQL placeholder mismatch')
            statement=''.join(chunk+(f':p{i}' if i<len(parameters) else '') for i,chunk in enumerate(chunks))
            parameters={f'p{i}':value for i,value in enumerate(parameters)}
        return Rows(self.sa.execute(text(statement),parameters))


class Storage:
    def __init__(self,root,database_url=None):
        self.root=Path(root).resolve()
        self.database_url=database_url or 'sqlite+pysqlite:///'+str(self.root/'desk.sqlite3')
        self.registry_required=self.mysql
        self.engine=None

    @property
    def mysql(self):return self.database_url.startswith('mysql')

    def initialize(self):
        self.root.mkdir(parents=True,exist_ok=True)
        self.engine=create_engine(self.database_url,pool_pre_ping=True,
            # Request threads (40) plus nested reads must never wait on each other.
            pool_size=20,max_overflow=40,pool_timeout=15,**({'pool_recycle':1800} if self.mysql else {'connect_args':{'timeout':30,'check_same_thread':False}}))
        if not self.mysql:
            @sa_event.listens_for(self.engine,'connect')
            def sqlite_settings(dbapi_connection,record):
                dbapi_connection.execute('PRAGMA foreign_keys=ON')
                dbapi_connection.execute('PRAGMA journal_mode=WAL')
        if self.mysql:
            # Production schema changes are applied explicitly with Alembic.
            from sqlalchemy import inspect
            if not inspect(self.engine).has_table('alembic_version'):
                raise RuntimeError('MySQL schema is not initialized. Run: python -m backend.manage migrate')
        else:metadata.create_all(self.engine)
        with self.engine.begin() as db:
            if not db.execute(select(application_state.c.id).where(application_state.c.id==1)).first():
                db.execute(application_state.insert().values(id=1,version=1))

    def pending_migration(self):
        """Explain an out-of-date MySQL schema; '' when the schema is current."""
        if not self.mysql:return ''
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        config=Config();config.set_main_option('script_location',str(Path(__file__).resolve().parents[1]/'migrations'))
        latest=ScriptDirectory.from_config(config).get_current_head()
        with self.engine.connect() as db:current=db.execute(text('SELECT version_num FROM alembic_version')).scalar_one_or_none()
        return '' if current==latest else f'Database is at {current}, but this version needs {latest}. Run: python -m backend.manage migrate'

    @contextmanager
    def connection(self,immediate=False):
        if self.engine is None:self.initialize()
        with self.engine.connect() as conn:
            if immediate and not self.mysql:conn.exec_driver_sql('BEGIN IMMEDIATE')
            else:conn.begin()
            try:
                yield Connection(conn)
                conn.commit()
            except BaseException:
                conn.rollback();raise

    def lock_run(self,db,identifier):
        db.sa.execute(select(runs.c.id).where(runs.c.id==identifier).with_for_update()).first()

    def lock_admin(self,db):
        db.sa.execute(select(application_state.c.id).where(application_state.c.id==1).with_for_update()).first()

    def get_import(self,identifier):
        with self.connection() as db:
            row=db.execute('SELECT data FROM imports WHERE id=?',(identifier,)).fetchone()
        if not row:return None
        value=json.loads(row['data'])
        from .access import batch,current
        batch(value);scope=current()
        from .pending_sync import enforce_pending_scope
        enforce_pending_scope(value)
        if scope is not None and value.get('registry_snapshot'):
            snapshot=value['registry_snapshot']
            snapshot['customers']=[c for c in snapshot.get('customers',[]) if c['id'] in scope['customers']]
            snapshot['companies']=[c for c in snapshot.get('companies',[]) if c['id'] in scope['companies']]
            snapshot['accounts']=[a for a in snapshot.get('accounts',[]) if a['company_id'] in scope['companies']]
        return value

    def save_import(self,batch):
        from .audit import event
        from .database import statement_transactions
        parsed=batch.pop('_validated_transactions',[])
        with self.connection() as db:
            db.sa.execute(imports.insert().values(id=batch['id'],created=batch['created'],data=json.dumps(batch)))
            for f in batch['files']:
                db.sa.execute(uploaded_files.insert().values(id=f.get('id') or __import__('uuid').uuid4().hex,
                    import_id=batch['id'],company_id=f.get('company_id'),bank_account_id=f.get('bank_account_id'),
                    filename=f['filename'],role=f['role'],sha256=f['sha256'],byte_count=f['bytes'],
                    content=Path(f['path']).read_bytes(),details=json.dumps(f)))
            source_files={f['path']:f for f in batch['files']}
            values=[{'import_id':batch['id'],'source_id':t['id'],'company_code':t['company'],'account':t['account'],
                     'bank_account_id':source_files.get(t['file'],{}).get('bank_account_id'),'data':json.dumps(t,default=str),'created':batch['created']} for t in {t['id']:t for t in parsed}.values()]
            for offset in range(0,len(values),300):db.sa.execute(statement_transactions.insert(),values[offset:offset+300])
            event(db,'import.validated' if batch['status']=='validated' else 'import.invalid','import',batch['id'],
                  details={'files':len(batch['files']),'summary':batch.get('summary'),'errors':batch.get('errors'),'security_scans':[{'filename':f['filename'],**f['security_scan']} for f in batch['files'] if f.get('security_scan')]})

    def restore_files(self,batch):
        with self.connection() as db:
            saved=db.sa.execute(select(uploaded_files).where(uploaded_files.c.import_id==batch['id'])).mappings().all()
        by_hash={(f['filename'],f['sha256']):f for f in saved}
        for f in batch['files']:
            path=Path(f['path'])
            row=by_hash.get((f['filename'],f['sha256']))
            if not path.resolve().is_relative_to(self.root):
                if not row:raise ValueError('Stored upload content is missing')
                path=self.root/'imports'/batch['id']/(row['id']+Path(f['filename']).suffix.lower())
                f['path']=str(path)
            if not path.exists():
                if not row:raise ValueError('Stored upload content is missing')
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(row['content'])

    def get_run(self,identifier):
        with self.connection() as db:row=db.execute('SELECT * FROM runs WHERE id=?',(identifier,)).fetchone()
        if row:
            from .access import batch
            snapshot=json.loads(row['config']).get('_source_snapshot') or self.get_import(row['import_id']) or {}
            batch(snapshot)
            from .pending_sync import enforce_pending_scope
            enforce_pending_scope(snapshot)
        return row

    def result(self,run):
        from .access import batch
        if run:batch(json.loads(run['config']).get('_source_snapshot') or self.get_import(run['import_id']) or {})
        if not run or run['status']!='completed':raise ValueError('The matching run is not complete')
        payload=json.loads(run['result_data']) if run.get('result_data') else json.loads(Path(run['result_path']).read_text(encoding='utf-8'))
        if not payload.get('summary',{}).get('includes_all_bank_entries'):
            from .services.results import include_unmatched_entries
            focus=payload.get('focus_company') or payload.get('summary',{}).get('focus_company')
            with self.connection() as db:
                tx=[json.loads(data) for data in db.sa.execute(select(observations.c.data).where(
                    observations.c.run_id==run['id'],observations.c.company_code==focus,observations.c.origin=='Raw')).scalars()]
            include_unmatched_entries(payload,tx)
        from .services.posting_execution import annotate_result
        annotate_result(self,payload)
        return payload

    def save_result(self,identifier,payload,transactions):
        from .audit import event
        review_payload=payload
        if any(t.get('pending_observation') for t in transactions):
            from .bank_exceptions import flagged_result
            review_payload=flagged_result(self,payload)
        with self.connection(immediate=True) as db:
            self.lock_run(db,identifier)
            db.sa.execute(delete(observations).where(observations.c.run_id==identifier))
            db.sa.execute(delete(candidates).where(candidates.c.run_id==identifier))
            tx_values=[{'run_id':identifier,'id':t['id'],'company_code':t['company'],'account':t['account'],
                        'date':str(t['date']),'cents':t['cents'],'origin':t.get('origin','Raw'),
                        'source_system':t.get('source_system') or 'FILE_UPLOAD',
                        'data':json.dumps(t,default=str)} for t in transactions]
            for offset in range(0,len(tx_values),300):db.sa.execute(observations.insert(),tx_values[offset:offset+300])
            values=[{'run_id':identifier,'id':r['id'],'source_id':r['sourceId'],'counterpart_id':r['counterpartId'],
                     'kind':r['kind'],'status':r['matchStatus'],'score':round(r['score']*100),
                     'source_system':r.get('sourceSystem') or 'FILE_UPLOAD',
                     'data':json.dumps(r)} for r in payload['rows']]
            for offset in range(0,len(values),300):db.sa.execute(candidates.insert(),values[offset:offset+300])
            if any(t.get('pending_observation') for t in transactions):
                from .services.pending_identity import carry_reviews
                carry_reviews(db,identifier,review_payload,transactions)
            db.sa.execute(runs.update().where(runs.c.id==identifier).values(result_data=json.dumps(payload),status='completed',updated=now(),error=None,source_system=payload.get('source_system') or 'FILE_UPLOAD'))
            event(db,'run.completed','run',identifier,details=payload['summary'])

    def reviews(self,run_id):
        with self.connection() as db:
            records={r['source_id']:r for r in db.execute('SELECT * FROM reviews WHERE run_id=?',(run_id,))}
            history=db.execute('SELECT data FROM review_history WHERE run_id=? ORDER BY id DESC',(run_id,))
            seen=set()
            for item in history:
                value=json.loads(item['data']);key=value['source_id']
                if key in seen:continue
                seen.add(key)
                if key in records and value.get('version')==records[key]['version'] and value.get('candidate_id')==records[key]['candidate_id']:
                    records[key]['entry_descriptions']=value.get('entry_descriptions',{})
                    records[key]['entry_descriptions_edited']=value.get('entry_descriptions_edited',False)
            return records
