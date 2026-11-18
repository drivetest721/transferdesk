"""Populate the raw register from already validated DB uploads; never run matching."""
import json
from sqlalchemy import select
from ..database import imports,statement_transactions
from .imports import validate_batch

def backfill(storage):
    with storage.connection() as db:
        batches=list(db.sa.execute(select(imports)).mappings())
        known=set(db.sa.execute(select(statement_transactions.c.import_id)).scalars())
    populated=0;skipped=[]
    for record in batches:
        batch=json.loads(record['data'])
        if record['id'] in known or batch.get('status')!='validated':continue
        if batch.get('source_kind')=='pending_observations':continue
        try:
            storage.restore_files(batch)
            validate_batch(batch,storage.root,storage=None)
            files={f['path']:f for f in batch['files']}
            parsed=batch.pop('_validated_transactions',[])
            values=[{'import_id':record['id'],'source_id':t['id'],'company_code':t['company'],'account':t['account'],
                     'bank_account_id':files.get(t['file'],{}).get('bank_account_id'),'data':json.dumps(t,default=str),'created':record['created']} for t in {t['id']:t for t in parsed}.values()]
            with storage.connection() as db:
                for offset in range(0,len(values),300):db.sa.execute(statement_transactions.insert(),values[offset:offset+300])
            populated+=len(values)
        except (ValueError,OSError,KeyError):skipped.append(record['id'])
    return {'populated':populated,'skipped_imports':skipped}
