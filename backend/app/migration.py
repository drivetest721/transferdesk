"""Explicit, repeatable copy from the old local SQLite store. Never deletes the source."""
from pathlib import Path
import hashlib
import json
import sqlite3
import uuid
from sqlalchemy import select,func
from .database import companies,accounts,imports,runs,reviews,review_history,uploaded_files,candidates,observations
from .storage import now
from .audit import event


def import_legacy(storage,path):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError('The existing SQLite database was not found')
    source=sqlite3.connect('file:'+path.as_posix()+'?mode=ro',uri=True);source.row_factory=sqlite3.Row
    try:
        batches=[json.loads(r['data']) for r in source.execute('SELECT * FROM imports')]
        old_runs=[dict(r) for r in source.execute('SELECT * FROM runs')]
        old_reviews=[dict(r) for r in source.execute('SELECT * FROM reviews')]
        old_history=[dict(r) for r in source.execute('SELECT * FROM review_history ORDER BY id')]
    finally:source.close()
    # Preflight all required files/results before starting the destination transaction.
    contents={};results={};registry={};normalized={}
    for batch in batches:
        for f in batch['files']:
            location=Path(f['path'])
            if not location.is_file():raise ValueError(f'Restore the old upload before migrating: {f["filename"]}')
            data=location.read_bytes()
            if hashlib.sha256(data).hexdigest()!=f['sha256']:raise ValueError(f'Old upload hash changed: {f["filename"]}')
            contents[(batch['id'],f['path'])]=data
            registry.setdefault(f['company'],{})
        if batch['status']=='validated':
            from .engine.runner import ReconciliationEngine
            from .engine.models import EngineConfig
            from .services.imports import engine_inputs
            engine=ReconciliationEngine(EngineConfig(batch['focus_company'],storage.root/'migration-validation'),engine_inputs(batch)).load()
            normalized[batch['id']]=engine.transactions
            for t in engine.transactions:
                suffix=t['account']
                if len(suffix)==4 and suffix.isdigit() and t['account_type'] in ('Bank','Card'):
                    meta=engine.coa_metadata.get((t['company'],suffix),{})
                    registry.setdefault(t['company'],{})[suffix]={'account_type':t['account_type'],'currency':t['currency'] or None,
                        'ownership_verified':t.get('ownership_verified',False),'name':meta.get('name') or 'Imported account '+suffix}
    for run in old_runs:
        if run['status']=='completed':
            payload=json.loads(Path(run['result_path']).read_text(encoding='utf-8'));results[run['id']]=payload
            for row in payload['rows']:
                for co_key,account_key in [('company','account'),('otherCompany','otherAccount')]:
                    co,account=row.get(co_key),row.get(account_key)
                    if co and account and len(account)==4 and account.isdigit():registry.setdefault(co,{}).setdefault(account,{'account_type':'Bank','currency':None,'ownership_verified':False,'name':'Imported account '+account})
    counts={'companies':0,'accounts':0,'imports':0,'runs':0,'reviews':0,'history':0}
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        if db.sa.execute(select(func.count()).select_from(imports)).scalar_one():
            raise ValueError('Destination already contains imports. Use a fresh database for the one-time migration; nothing was overwritten.')
        company_ids={}
        from .registry import resolve_customer
        customer_id=resolve_customer(db)
        for code,banks in registry.items():
            existing=db.sa.execute(select(companies).where(companies.c.code==code)).mappings().first()
            identifier=existing['id'] if existing else uuid.uuid4().hex;company_ids[code]=identifier
            if not existing:
                from .engine.models import EngineConfig
                aliases=EngineConfig(code,storage.root).aliases.get(code,[])
                db.sa.execute(companies.insert().values(id=identifier,code=code,name=code,customer_id=customer_id,legal_name=None,aliases=json.dumps(aliases),status='active',pause_reason=None,version=1,created=now(),updated=now()));counts['companies']+=1
            for suffix,details in banks.items():
                exists=db.sa.execute(select(accounts.c.id).where(accounts.c.company_id==identifier,accounts.c.last_four==suffix)).first()
                if not exists:
                    db.sa.execute(accounts.insert().values(id=uuid.uuid4().hex,company_id=identifier,name=details['name'],bank_name='Not specified',last_four=suffix,
                        account_type=details['account_type'],currency=details['currency'],ownership_verified=details['ownership_verified'],status='active',pause_reason=None,version=1,created=now(),updated=now()));counts['accounts']+=1
        for batch in batches:
            batch['registry_enforced']=False # Historical batch, not a new registry-approved upload.
            db.sa.execute(imports.insert().values(id=batch['id'],created=batch['created'],data=json.dumps(batch)));counts['imports']+=1
            for f in batch['files']:
                db.sa.execute(uploaded_files.insert().values(id=uuid.uuid4().hex,import_id=batch['id'],company_id=company_ids[f['company']],bank_account_id=None,
                    filename=f['filename'],role=f['role'],sha256=f['sha256'],byte_count=len(contents[(batch['id'],f['path'])]),content=contents[(batch['id'],f['path'])],details=json.dumps(f)))
        for run in old_runs:
            values={k:run.get(k) for k in ('id','import_id','status','created','updated','config','error','result_path','attempts')}
            if values['status']=='running':values['status']='queued'
            values['result_data']=json.dumps(results[run['id']]) if run['id'] in results else None
            db.sa.execute(runs.insert().values(**values));counts['runs']+=1
            tx=[{'run_id':run['id'],'id':t['id'],'company_code':t['company'],'account':t['account'],'date':str(t['date']),
                 'cents':t['cents'],'origin':t.get('origin','Raw'),'data':json.dumps(t,default=str)} for t in normalized.get(run['import_id'],[])]
            for offset in range(0,len(tx),300):db.sa.execute(observations.insert(),tx[offset:offset+300])
            for r in results.get(run['id'],{}).get('rows',[]):
                db.sa.execute(candidates.insert().values(run_id=run['id'],id=r['id'],source_id=r['sourceId'],counterpart_id=r['counterpartId'],kind=r['kind'],status=r['matchStatus'],score=round(r['score']*100),data=json.dumps(r)))
        for review in old_reviews:db.sa.execute(reviews.insert().values(**review));counts['reviews']+=1
        for record in old_history:
            record.pop('id',None);db.sa.execute(review_history.insert().values(**record));counts['history']+=1
        event(db,'database.legacy_imported','database','legacy-sqlite',details=counts)
    return counts
