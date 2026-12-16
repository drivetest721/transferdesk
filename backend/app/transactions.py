"""Read-only raw transaction register, open tracking and workspace storage figures."""
import json
from pathlib import Path
from fastapi import APIRouter,Request,HTTPException,Query
from pydantic import BaseModel,ConfigDict
from sqlalchemy import select,func,text
from .database import statement_transactions as raw,imports,observations,audit_events,reviews,candidates,qbo_fetches,runs
from .registry import list_registry
from .audit import event
from .services.results import amount_text
router=APIRouter(prefix='/api')

def flags(storage):
    with storage.connection() as db:
        opened=set(db.sa.execute(select(audit_events.c.entity_id).where(audit_events.c.action=='transaction.opened')).scalars())
        records=list(db.sa.execute(select(reviews,candidates.c.data.label('candidate_data')).outerjoin(
            candidates,(reviews.c.run_id==candidates.c.run_id)&(reviews.c.candidate_id==candidates.c.id))
            .order_by(reviews.c.time.desc())).mappings())
    approved={}
    for r in records:
        group=(json.loads(r['candidate_data']) if r['candidate_data'] else {}).get('groupReconciliation')
        for identifier in group['memberIds'] if group else (r['source_id'],r['counterpart_id']):
            if identifier and identifier not in approved:approved[identifier]=r['decision']=='Reviewed'
    return opened,approved

def decorate_groups(storage,groups):
    opened,approved=flags(storage)
    for group in groups:
        for r in group['options']:
            r['isNew']=r['sourceId'] not in opened
            r['approvalFlag']='AV_ done transfer' if approved.get(r['sourceId']) else None
        group['source']={**group['source'],'isNew':group['source']['sourceId'] not in opened,
                         'approvalFlag':'AV_ done transfer' if approved.get(group['source']['sourceId']) else None}
    return groups

def register(storage,customer_id,company='',capture_state=None):
    from .access import customer,company as require_company
    customer(customer_id)
    if company:require_company(company)
    registry=list_registry(storage)
    allowed={c['code'] for c in registry['companies'] if c['customer_id']==customer_id and (not company or c['code']==company)}
    from .current_data import reset_cutoff,statement_coverage
    cutoff=reset_cutoff(storage)
    active_pending_runs={c['run_id'] for c in (capture_state or {}).values() if c.get('status')=='completed' and c.get('run_id')}
    opened,approved=flags(storage);items={}
    with storage.connection() as db:
        records=list(db.sa.execute(select(raw).where(raw.c.company_code.in_(allowed),raw.c.created>=cutoff).order_by(raw.c.created.desc())).mappings())
        batch_ids={r['import_id'] for r in records}
        batches={r['id']:json.loads(r['data']) for r in db.sa.execute(select(imports.c.id,imports.c.data).where(imports.c.id.in_(batch_ids)).order_by(imports.c.created.desc(),imports.c.id.desc())).mappings()}
        file_maps={identifier:{f.get('path'):f for f in batch.get('files',[])} for identifier,batch in batches.items()}
        coverage=statement_coverage(batches)
        indexed_banks={(r['company_code'],r['account']) for r in records}
        for r in records:
            if r['source_id'] in items:continue
            t=json.loads(r['data']);batch=batches[r['import_id']]
            if batch.get('source_kind')=='pending_observations':
                from .pending_sync import enforce_pending_scope
                try:enforce_pending_scope(batch)
                except HTTPException:continue
            if t['id'] in items:continue
            f=file_maps[r['import_id']].get(t.get('file'),{})
            excluded=coverage.get((r['import_id'],t.get('file')),[])
            if excluded is None or any(a and b and a<=str(t['date'])<=b for a,b in excluded):continue
            items[t['id']]={'id':t['id'],'company':t['company'],'account':t['account'],'date':str(t['date']),
                           'description':t.get('description',''),'bank_reference':t.get('bank_reference'),'amount':t['cents']/100,'currency':t.get('currency',''),
                           'filename':f.get('filename',''),'uploaded':r['created'],'isNew':t['id'] not in opened,
                           'flag':'AV_ done transfer' if approved.get(t['id']) else ''}
        # Previously saved completed runs remain visible without reparsing source files.
        legacy=db.sa.execute(select(observations).join(runs, runs.c.id==observations.c.run_id).where(observations.c.company_code.in_(allowed),observations.c.origin=='Raw',runs.c.created>=cutoff).order_by(observations.c.run_id)).mappings()
        legacy=list(legacy);permitted_runs={}
        from .run_facts import run_facts
        legacy_facts=run_facts(storage,db,{r['run_id'] for r in legacy})
        for r in legacy:
            # The indexed statement register owns this bank's current coverage.
            # Falling back per ID resurrects rows superseded by newer exports.
            if (r['company_code'],r['account']) in indexed_banks:continue
            if capture_state and r['source_system']!='FILE_UPLOAD' and r['run_id'] not in active_pending_runs:continue
            if r['id'] in items:continue
            if r['run_id'] not in permitted_runs:
                from .pending_sync import enforce_pending_scope
                try:
                    from .access import batch as require_batch
                    sources=legacy_facts[r['run_id']]['sources'];require_batch(sources);enforce_pending_scope(sources);permitted_runs[r['run_id']]=True
                except HTTPException:permitted_runs[r['run_id']]=False
            if not permitted_runs[r['run_id']]:continue
            if r['id'] in items:continue
            t=json.loads(r['data']);items[r['id']]={'id':r['id'],'company':r['company_code'],'account':r['account'],'date':r['date'],'description':t.get('description',''),'bank_reference':t.get('bank_reference'),'amount':r['cents']/100,'currency':t.get('currency',''),'filename':Path(t.get('file','')).name,'uploaded':None,'isNew':r['id'] not in opened,'flag':'AV_ done transfer' if approved.get(r['id']) else ''}
        company_lookup={c['id']:c['code'] for c in registry['companies'] if c['code'] in allowed}
        fetches=db.sa.execute(select(qbo_fetches).where(qbo_fetches.c.company_id.in_(company_lookup),qbo_fetches.c.status=='completed',qbo_fetches.c.created>=cutoff).order_by(qbo_fetches.c.created.desc())).mappings()
        for fetch in fetches:
            for row in json.loads(fetch['details']).get('rows',[]):
                if row['id'] in items:continue
                items[row['id']]={'id':row['id'],'company':company_lookup[fetch['company_id']],'account':row.get('account',''),'date':row['date'],'description':row.get('description',''),'amount':float(row['amount']),'currency':row.get('currency',''),'filename':'QuickBooks recorded books: '+row.get('entity_type',''),'uploaded':fetch['created'],'isNew':row['id'] not in opened,'flag':'Recorded in QuickBooks'}
    from .services.posting_execution import annotations
    posted=annotations(storage,list(items));company_ids={c['code']:c['id'] for c in registry['companies']}
    unique={}
    for row in items.values():
        posting=posted.get((company_ids.get(row['company']),row['id']))
        if posting:
            row['qboPosting']=posting
            if posting['source_status']=='posted':row['flag']='Verified QBO posting'
            elif posting['source_status']=='linked':row['flag']='Verified existing QBO entry'
            elif posting['status'] in ('partial','uncertain','executing'):row['flag']='QBO posting needs recovery'
        identity=('verified',row['company'],posting['identity_id']) if posting else (row['company'],row['account'],row.get('bank_reference')) if row.get('bank_reference') else (row['company'],row['id'])
        if identity not in unique:unique[identity]=row
    return sorted(unique.values(),key=lambda r:(r['date'],r['id']),reverse=True)

@router.get('/transactions')
def all_transactions(request:Request,customer_id:str,company:str='',page:int=Query(1,ge=1),page_size:int=Query(250,ge=1,le=500),
                     query:str=Query('',max_length=200),column:str='',value:str=Query('',max_length=200),sort:str='date',descending:bool=True):
    fields={'date','company','account','description','direction','amount','flag','filename','uploaded'}
    if sort not in fields or column and column not in fields:raise HTTPException(422,'Choose a valid transaction column')
    from .transfer_desk import current_captures
    items=register(request.app.state.storage,customer_id,company,current_captures(request,customer_id));unfiltered=len(items)
    def display(row,key):
        if key=='direction':return 'Money out' if row['amount']<0 else 'Money in'
        if key=='flag':return (row['flag']+' '+('New' if row['isNew'] else '')).strip()
        value=row.get(key)
        return '' if value is None else value
    def searchable(row,key):
        # Search what the screen shows as well as what is stored.
        shown=display(row,key)
        if key=='amount':return amount_text(shown)
        if key in ('date','uploaded') and len(str(shown))>=10 and str(shown)[4]=='-':
            year,month,day=str(shown)[:10].split('-');return f'{shown} {month}/{day}/{year} {day}/{month}/{year}'
        return str(shown)
    if query:items=[r for r in items if query.strip().casefold() in ' '.join(searchable(r,k) for k in sorted(fields)).casefold()]
    if column and value:items=[r for r in items if value.casefold() in searchable(r,column).casefold()]
    items.sort(key=lambda r:(display(r,sort) if sort=='amount' else str(display(r,sort)).casefold(),r['id']),reverse=descending)
    return {'items':items[(page-1)*page_size:page*page_size],'total':len(items),'unfiltered_total':unfiltered}


class OpenRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    run_id:str
    candidate_id:str


@router.get('/runs/{run_id}/transactions/{source_id}/similar-history')
def similar_transactions(run_id:str,source_id:str,request:Request,candidate_id:str|None=None):
    from .services.similar_history import similar_history
    return similar_history(request.app.state.storage,run_id,source_id,candidate_id)

@router.post('/transactions/{source_id}/opened')
def open_raw(source_id:str,request:Request):
    storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        record=db.sa.execute(select(raw).where(raw.c.source_id==source_id)).mappings().first()
        legacy=db.sa.execute(select(observations).where(observations.c.id==source_id)).mappings().first() if not record else None
        found=record or legacy
        from .access import company
        if found:company(found['company_code'])
        if not found:
            from .database import companies
            fetched=db.sa.execute(select(qbo_fetches,companies.c.code).join(companies,companies.c.id==qbo_fetches.c.company_id).where(qbo_fetches.c.status=='completed')).mappings()
            for fetch in fetched:
                row=next((r for r in json.loads(fetch['details']).get('rows',[]) if r['id']==source_id),None)
                if row:
                    company(fetch['code'])
                    transaction={'sourceId':source_id,'company':fetch['code'],'account':row.get('account',''),'date':row['date'],'amount':float(row['amount']),'description':row.get('description','')}
                    event(db,'transaction.opened','transaction',source_id,details={'transaction':transaction,'source_id':source_id,'fetch_id':fetch['id']})
                    return {'opened_ids':[source_id]}
            raise HTTPException(404,'Transaction not found')
        if record:
            batch=storage.get_import(record['import_id'])
            from .pending_sync import enforce_pending_scope
            enforce_pending_scope(batch)
        if legacy:
            run=storage.get_run(legacy['run_id'])
            from .pending_sync import enforce_pending_scope
            enforce_pending_scope(json.loads(run['config']).get('_source_snapshot',{}))
        t=json.loads(found['data'])
        row={'sourceId':source_id,'company':found['company_code'],'account':found['account'],'date':str(t['date']),'amount':t['cents']/100,'description':t.get('description','')}
        event(db,'transaction.opened','transaction',source_id,details={'run_id':legacy['run_id'] if legacy else None,'transaction':row,'source_id':source_id})
    return {'opened_ids':[source_id]}

@router.post('/transactions/opened')
def opened(payload:OpenRequest,request:Request):
    storage=request.app.state.storage;run=storage.get_run(payload.run_id)
    if not run or run['status']!='completed':raise HTTPException(404,'This matching result was removed. Refresh Transfers.')
    from .pending_sync import enforce_pending_scope
    enforce_pending_scope(json.loads(run['config']).get('_source_snapshot',{}))
    row=next((r for r in storage.result(run)['rows'] if r['id']==payload.candidate_id),None)
    if not row:raise HTTPException(404,'Transaction not found')
    group=row.get('groupReconciliation')
    identifiers=group['memberIds'] if group else list(filter(None,[row['sourceId'],row.get('counterpartId')]))
    with storage.connection(immediate=True) as db:
        for identifier in identifiers:
            leg=next((t for t in group['outgoing']+group['incoming'] if t['sourceId']==identifier),None) if group else None
            transaction={**row,**leg,'provenance':{'source':leg['provenance']}} if leg else row
            event(db,'transaction.opened','transaction',identifier,details={'run_id':run['id'],'transaction':transaction,'source_id':identifier,'company':transaction['company'],'otherCompany':row.get('otherCompany')})
    return {'opened_ids':identifiers}

@router.get('/storage-metrics')
def storage_metrics(request:Request):
    storage=request.app.state.storage
    from .access import current
    if current() is not None:
        from .storage_estimate import planning_estimate
        return {'restricted':True,**planning_estimate()}
    with storage.connection() as db:
        count=db.sa.execute(select(func.count(func.distinct(candidates.c.source_id)))).scalar_one()
        from .database import review_history,request_logs
        audit_count=db.sa.execute(select(func.count()).select_from(audit_events)).scalar_one()
        review_count=db.sa.execute(select(func.count()).select_from(review_history)).scalar_one()
        request_count=db.sa.execute(select(func.count()).select_from(request_logs)).scalar_one()
        if storage.mysql:
            rows=db.sa.execute(text('SELECT table_name AS name, COALESCE(data_length,0)+COALESCE(index_length,0) AS bytes FROM information_schema.tables WHERE table_schema=DATABASE()')).mappings().all()
            total=sum(int(r['bytes']) for r in rows)
            operational=sum(int(r['bytes']) for r in rows if r['name'] in {'statement_transactions','transaction_observations','match_candidates','imports','uploaded_files','runs','reviews','review_history','audit_events','request_logs','collaboration_notes','mention_notifications','notification_outbox','notification_reads'})
        else:
            total=db.sa.execute(text('PRAGMA page_count')).scalar_one()*db.sa.execute(text('PRAGMA page_size')).scalar_one()
            operational=None
    from .storage_estimate import planning_estimate
    return {'database_bytes':total,'transfer_entries':count,'activity_entries':audit_count+review_count,'request_log_entries':request_count,
            **planning_estimate(),'measured_at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
