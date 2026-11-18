"""Workspace transfer history, including migrated review records; accountant-facing Excel."""
from datetime import datetime,timedelta,timezone
import json
from fastapi import APIRouter,Request,Query
from sqlalchemy import select
from .database import review_history,audit_events,candidates,companies,accounts,imports,runs

router=APIRouter(prefix='/api')
LABELS={'run.queued':'Matching requested','run.started':'Matching started','run.completed':'Matching completed',
        'run.failed':'Matching failed','import.validated':'Files imported','import.invalid':'Import needs attention','excel.exported':'Excel downloaded'}


def entries(storage,user=None):
    with storage.connection() as db:
        histories=[dict(r) for r in db.sa.execute(select(review_history).order_by(review_history.c.time)).mappings()]
        audits=[dict(r) for r in db.sa.execute(select(audit_events).where(audit_events.c.action!='review.saved')).mappings()]
        if user and user['role'] not in ('manager','developer'):audits=[a for a in audits if a['action'] in LABELS or a['actor_id']==user['id']]
        wanted={h['run_id'] for h in histories}
        lookup={(r['run_id'],r['id']):json.loads(r['data']) for r in db.sa.execute(select(candidates).where(candidates.c.run_id.in_(wanted))).mappings()} if wanted else {}
    result=[];previous={}
    for h in histories:
        value=json.loads(h['data']);r=lookup.get((h['run_id'],value['candidate_id']))
        key=(h['run_id'],h['source_id'])
        result.append({'id':'review-'+str(h['id']),'time':h['time'],'actor':value.get('actor_name','Imported review'),
            'action':value['decision'],'note':value['note'],'run_id':h['run_id'],'transaction_id':h['source_id'],
            'from_status':previous.get(key,'Not reviewed'),'to_status':value['decision'],'transaction':r,'outcome':'success'})
        previous[key]=value['decision']
    for item in audits:
        details=json.loads(item['details']) if item['details'] else {}
        result.append({'id':item['id'],'time':item['time'],'actor':item['actor_name'],'action':LABELS.get(item['action'],item['action'].replace('_',' ').replace('.',' ').title()),
            'note':details.get('error',''),'run_id':item['entity_id'] if item['entity_type']=='run' else None,
            'transaction_id':None,'transaction':None,'from_status':'','to_status':item['outcome'],'outcome':item['outcome'],
            'entity_type':item['entity_type'],'entity_id':item['entity_id'],'before':json.loads(item['before_data']) if item['before_data'] else None,
            'after':json.loads(item['after_data']) if item['after_data'] else None,'details':details})
    return sorted(result,key=lambda e:e['time'],reverse=True)


def company_context(storage):
    """Resolve audit IDs without assuming before/after JSON is an object."""
    with storage.connection() as db:
        codes=dict(db.sa.execute(select(companies.c.id,companies.c.code)).all())
        banks={key:codes.get(co) for key,co in db.sa.execute(select(accounts.c.id,accounts.c.company_id))}
        batches={key:json.loads(data) for key,data in db.sa.execute(select(imports.c.id,imports.c.data))}
        jobs={key:batches.get(batch,{}) for key,batch in db.sa.execute(select(runs.c.id,runs.c.import_id))}
    return codes,banks,batches,jobs


def record_companies(value,codes):
    found=set()
    if isinstance(value,list):
        for item in value:found.update(record_companies(item,codes))
    elif isinstance(value,dict):
        for key,item in value.items():
            if key in ('company','otherCompany','code','company_code','focus_company') and isinstance(item,str):found.add(item)
            elif key in ('company_id','company_a','company_b') and isinstance(item,str) and item in codes:found.add(codes[item])
            elif key=='company_ids' and isinstance(item,list):found.update(codes[i] for i in item if isinstance(i,str) and i in codes)
            elif isinstance(item,(list,dict)):found.update(record_companies(item,codes))
    return found


def filtered(storage,query='',person='',action='',company='',days=0,user=None,before=None):
    items=entries(storage,user);cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat() if days else None
    codes,banks,batches,jobs=company_context(storage) if company else ({},{},{},{})
    options={'people':sorted({e['actor'] for e in items}),'actions':sorted({e['action'] for e in items})}
    selected=[]
    for e in items:
        r=e.get('transaction') or {}
        if person and e['actor']!=person or action and e['action']!=action:continue
        if cutoff and e['time']<cutoff:continue
        if before:
            timestamp=datetime.fromisoformat(e['time'].replace('Z','+00:00'))
            if timestamp.tzinfo is None:timestamp=timestamp.replace(tzinfo=timezone.utc)
            if timestamp>before:continue
        record=e.get('after') or e.get('before') or {}
        if company:
            related=record_companies([r,e.get('before'),e.get('after'),e.get('details')],codes)
            entity=e.get('entity_id');kind=e.get('entity_type')
            if kind=='company' and entity in codes:related.add(codes[entity])
            if kind in ('bank_account','account') and banks.get(entity):related.add(banks[entity])
            if kind=='import':related.update(record_companies(batches.get(entity),codes))
            if e.get('run_id'):related.update(record_companies(jobs.get(e['run_id']),codes))
            if company not in related:continue
        if query and query.casefold() not in ' '.join(str(v or '') for v in [e['actor'],e['action'],e['note'],e.get('entity_id'),record,e.get('details'),*r.values()]).casefold():continue
        selected.append(e)
    return selected,options


@router.get('/activity')
def activity(request:Request,query:str='',person:str='',action:str='',company:str='',days:int=Query(0,ge=0,le=3660),page:int=Query(1,ge=1),before:datetime|None=None):
    if before and before.tzinfo is None:before=before.replace(tzinfo=timezone.utc)
    items,options=filtered(request.app.state.storage,query,person,action,company,days,request.state.user,before)
    return {'items':items[(page-1)*50:page*50],'total':len(items),'options':options,'page':page}


@router.get('/activity/transactions/{run_id}/{source_id}')
def transfer_history(request:Request,run_id:str,source_id:str):
    return {'items':[e for e in entries(request.app.state.storage,request.state.user) if e['run_id']==run_id and e['transaction_id']==source_id]}
