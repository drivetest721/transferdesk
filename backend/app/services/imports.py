from pathlib import Path
from collections import Counter
import hashlib
import json
from ..engine.models import EngineConfig, InputFile, InputValidationError
from ..engine.runner import ReconciliationEngine
from ..storage import now

MAX_FILE_BYTES=30*1024*1024
MAX_BATCH_BYTES=150*1024*1024


def engine_inputs(batch):
    return [InputFile(company=f['company'],role=f['role'],path=Path(f['path']),filename=f['filename'],
                      account=f.get('account'),account_type=f.get('account_type','Bank'),currency=f.get('currency',''),
                      ownership_verified=f.get('ownership_verified',False),
                      excluded_date_ranges=tuple(tuple(r) for r in f.get('excluded_date_ranges',[]))) for f in batch['files']]


def validate_batch(batch,root,storage=None):
    errors=[]
    for item in batch['files']:
        if item['role']=='coa':continue
        # Safe uploaded filenames carry no inference. Require explicit account metadata
        # or an account column; known original QBO filename formats remain supported.
        engine=ReconciliationEngine(EngineConfig(batch['focus_company'],root),engine_inputs(batch))
        inferred,inferred_kind=engine.inferred_account(item['company'],item['filename'])
        if inferred_kind!='Bank' or item.get('account_type') in ('Card','Unknown'):
            continue
        if not item.get('account') and not (len(inferred)==4 and inferred.isdigit()):
            found=False
            for sheet,table in engine.tables_from_file(Path(item['path'])):
                for values in table[:20]:
                    if {'date'} <= {engine.normalize_header(x) for x in values}:
                        found=any(engine.normalize_header(x) in ('account','bankcode') for x in values)
                        break
            if item['role']=='categorized' or not found:
                errors.append({'filename':item['filename'],'row':0,'field':'account','error':'Enter the four-digit bank account for this file'})
    if errors:raise InputValidationError(errors)
    engine=ReconciliationEngine(EngineConfig(batch['focus_company'],root),engine_inputs(batch)).load()
    if storage:
        from ..registry import validate_loaded_accounts
        validate_loaded_accounts(storage,batch,engine)
    for item in batch['files']:
        transactions=[t for t in engine.transactions if t.get('origin')=='Raw' and t['file']==item['path']]
        inventory=next((r for r in engine.source_inventory if r['file']==item['path']),{})
        item.update(row_count=inventory.get('included_rows',len(transactions)),extension=Path(item['filename']).suffix.lower(),
                    first_date=str(min(t['date'] for t in transactions)) if transactions else None,
                    last_date=str(max(t['date'] for t in transactions)) if transactions else None,
                    validation_status='validated')
    summary=engine.import_summary()
    if batch.get('source_kind')!='pending_observations':
        batch['_validated_transactions']=[t for t in engine.transactions if t.get('origin')=='Raw']
    summary['files']=len(batch['files'])
    summary['warnings'] += ['No COA supplied. Ownership is unverified unless explicitly confirmed in upload metadata.'] if not any(f['role']=='coa' for f in batch['files']) else []
    return summary


def public_batch(batch):
    return {**batch,'files':[{k:v for k,v in f.items() if k!='path'} for f in batch['files']]}


def readable_errors(errors,batch):
    names={f['path']:f['filename'] for f in batch['files']}
    return [{'filename':e.get('filename') or names.get(e.get('file'),Path(e.get('file','')).name),
             'row':e.get('row',0),'sheet':e.get('sheet',''),'field':e.get('field','transaction'),
             'error':e['error']} for e in errors]
