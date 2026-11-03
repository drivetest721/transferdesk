"""Workspace transfer history, including migrated review records; accountant-facing Excel."""
from datetime import datetime,timedelta,timezone
import json
from fastapi import APIRouter,Request,Query
from sqlalchemy import select
from .database import review_history,audit_events,candidates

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


def filtered(storage,query='',person='',action='',company='',days=0,user=None):
    items=entries(storage,user);cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat() if days else None
    options={'people':sorted({e['actor'] for e in items}),'actions':sorted({e['action'] for e in items})}
    selected=[]
    for e in items:
        r=e.get('transaction') or {}
        if person and e['actor']!=person or action and e['action']!=action:continue
        if cutoff and e['time']<cutoff:continue
        record=e.get('after') or e.get('before') or {}
        if company and company not in (r.get('company'),r.get('otherCompany'),record.get('code'),record.get('company_code')):continue
        if query and query.casefold() not in ' '.join(str(v or '') for v in [e['actor'],e['action'],e['note'],e.get('entity_id'),record,e.get('details'),*r.values()]).casefold():continue
        selected.append(e)
    return selected,options


@router.get('/activity')
def activity(request:Request,query:str='',person:str='',action:str='',company:str='',days:int=Query(0,ge=0,le=3660),page:int=Query(1,ge=1)):
    items,options=filtered(request.app.state.storage,query,person,action,company,days,request.state.user)
    return {'items':items[(page-1)*50:page*50],'total':len(items),'options':options,'page':page}


@router.get('/activity/transactions/{run_id}/{source_id}')
def transfer_history(request:Request,run_id:str,source_id:str):
    return {'items':[e for e in entries(request.app.state.storage,request.state.user) if e['run_id']==run_id and e['transaction_id']==source_id]}
