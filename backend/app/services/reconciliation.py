from pathlib import Path
import json
from ..engine.models import EngineConfig
from ..engine.runner import run_reconciliation
from .imports import engine_inputs


def process_run(storage,run):
    config=json.loads(run['config'])
    requester=config.pop('_requested_by',None)
    batch=config.pop('_source_snapshot',None) or storage.get_import(run['import_id'])
    if requester:
        from sqlalchemy import select
        from ..database import users
        from ..access import build
        with storage.connection() as db:user=db.sa.execute(select(users).where(users.c.id==requester)).mappings().first()
        if not user or user['status']!='active':raise ValueError('The requesting user no longer has an active account.')
        access=build(storage,dict(user))
        if access is not None and any(f.get('company') not in access['codes'] for f in batch['files']):
            raise ValueError('The requesting user no longer has access to this customer. Ask an administrator to assign access and run matching again.')
        details=json.loads(user.get('team_details') or '{}')
        if access is not None and batch.get('source_kind')=='pending_observations' and details.get('assignment_mode')=='selected' and any(f['company_id'] not in details.get('company_ids',[]) for f in batch['files']):
            raise ValueError('Pending-company access changed before matching started.')
    from ..registry import validate_batch_active,validate_loaded_accounts,list_registry
    validate_batch_active(storage,batch)
    from .statement_sources import restore_sources
    restore_sources(storage,batch)
    from ..company_periods import ensure_period_access
    ensure_period_access(storage,[f['company'] for f in batch['files']])
    folder=storage.root/'runs'/run['id']
    folder.mkdir(parents=True,exist_ok=True)
    # Check hashes before consuming staged files, including references.
    import hashlib
    for f in batch['files']:
        if hashlib.sha256(Path(f['path']).read_bytes()).hexdigest()!=f['sha256']:
            raise ValueError(f'Input changed after validation: {f["filename"]}')
    from ..engine.runner import ReconciliationEngine
    aliases=None
    if batch.get('registry_enforced'):
        aliases={c['code']:[x for x in [c['code'],c['name'],c.get('legal_name'),*c['aliases']] if x] for c in batch['registry_snapshot']['companies']}
    registered=[{'company':a['company_code'],'account':a['last_four'],'account_type':a['account_type'],
                 'ownership_verified':a['ownership_verified']} for a in batch.get('registry_snapshot',{}).get('accounts',[]) if a['effective_active']]
    from time import perf_counter
    processing_started=perf_counter()
    engine=ReconciliationEngine(EngineConfig(batch['focus_company'],folder,**config,registered_accounts=registered,**({'aliases':aliases} if aliases else {})),engine_inputs(batch)).load()
    validate_loaded_accounts(storage,batch,engine)
    from .posting_execution import reserve_known_observations
    reserve_known_observations(storage,engine.transactions,run['id'])
    if batch.get('source_kind')=='pending_observations':
        from ..pending_rules import rule_applied
        pending_files={str(Path(f['path'])):f for f in batch['files']}
        for transaction in engine.transactions:
            source=pending_files.get(transaction['file'])
            index=transaction['source_row']-2
            if source and 0<=index<len(source.get('pending_rows',[])):
                observation=source['pending_rows'][index]
                transaction['pending_observation']=observation
                transaction['rules_applied']=rule_applied(observation)
    ensure_period_access(storage,[t['company'] for t in engine.transactions],[(t['company'],t['date']) for t in engine.transactions])
    result=engine.match().result()
    if batch.get('source_kind')=='pending_observations':
        pending_files={str(Path(f['path'])):f for f in batch['files']}
        identities={}
        for transaction in engine.transactions:
            source=pending_files.get(transaction['file'])
            index=transaction['source_row']-2
            if source and 0<=index<len(source.get('pending_rows',[])):
                observation=source['pending_rows'][index]
                transaction['pending_observation']=observation
                identities[transaction['id']]=observation
        for row in result.rows:
            row['pendingObservation']=identities.get(row['sourceId'])
            row['otherPendingObservation']=identities.get(row.get('counterpartId'))
            row['postingApproved']=False
        rule_count=sum(bool(t.get('rules_applied')) for t in engine.focus)
        result.summary['rules_applied']=rule_count
        result.summary['without_rules']=len(engine.focus)-rule_count
    # Record where every transaction and transfer came from (e.g. AV_EXTENSION).
    from ..source_systems import for_transaction,combined
    by_id={}
    for transaction in engine.transactions:
        transaction['source_system']=by_id[transaction['id']]=for_transaction(transaction)
    for row in result.rows:
        row['sourceSystem']=by_id.get(row['sourceId'])
        row['otherSourceSystem']=by_id.get(row.get('counterpartId'))
    result.summary['timing']={'processing_seconds':round(perf_counter()-processing_started,6),'basis':'File loading, evidence checks and matching; excludes upload, virus scanning, queue wait and human review.'}
    result.summary['maximum_amount']=max((abs(t['cents']) for t in engine.focus),default=0)/100
    payload={'rows':result.rows,'summary':result.summary,'unclassified':result.unclassified,
             'source_system':combined(by_id.values()),
             'source':batch.get('source','Uploaded bank exports'),'focus_company':batch['focus_company'],
             'statement_sources':[{k:f.get(k) for k in ('company','account','filename','sha256','row_count','first_date','last_date','source_import_id')} for f in batch['files']],
             'companies':sorted({f['company'] for f in batch['files']}),
             'customer_id':next((c.get('customer_id') for c in batch.get('registry_snapshot',{}).get('companies',[]) if c['code']==batch['focus_company']),None)}
    target=folder/'result.json'
    temporary=folder/'result.tmp'
    temporary.write_text(json.dumps(payload,ensure_ascii=True),encoding='utf-8')
    temporary.replace(target)
    storage.save_result(run['id'],payload,engine.transactions)
    return target
