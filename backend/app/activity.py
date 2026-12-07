from .pagination import snapshot_before
"""Workspace transfer history, including migrated review records; accountant-facing Excel."""
from datetime import datetime,timedelta,timezone
import json
from fastapi import APIRouter,Request,Query
from sqlalchemy import select
from .database import review_history,audit_events,candidates,companies,accounts,imports,runs,statement_transactions,qbo_fetches

router=APIRouter(prefix='/api')
def opposite(row):
    result=dict(row)
    for left,right in [('sourceId','counterpartId'),('company','otherCompany'),('account','otherAccount'),('date','otherDate'),('description','otherDescription'),('amount','otherAmount')]:result[left],result[right]=row.get(right),row.get(left)
    return result
LABELS={'run.queued':'Matching requested','run.started':'Matching started','run.completed':'Matching completed',
        'run.failed':'Matching failed','import.validated':'Files imported','import.invalid':'Import needs attention','excel.exported':'Excel downloaded','transaction.opened':'Transaction opened','note.created':'Note added','qbo.fetch_completed':'QuickBooks fetch completed','qbo.fetch_failed':'QuickBooks fetch failed'}
LABELS.update({'posting.plan_prepared':'QBO posting plan prepared','posting.plan_configured':'QBO accounting preview approved',
    'posting.plan_superseded':'QBO posting plan superseded','posting.identity_reused':'Existing posting identity reused',
    'posting.identity_resolved':'QBO accounting outcome resolved','posting.draft_discarded':'QBO draft discarded','posting.confirmed':'QBO accounting verified','posting.failed':'QBO operation failed','posting.uncertain':'QBO outcome requires recovery'})


def entries(storage,user=None):
    with storage.connection() as db:
        histories=[dict(r) for r in db.sa.execute(select(review_history).order_by(review_history.c.time)).mappings()]
        audits=[dict(r) for r in db.sa.execute(select(audit_events).where(audit_events.c.action!='review.saved')).mappings()]
        if user and user['role'] not in ('manager','developer'):audits=[a for a in audits if a['action'] in LABELS or a['actor_id']==user['id']]
        completed={a['entity_id']:a for a in audits if a['action']=='run.completed'}
        wanted={h['run_id'] for h in histories}|set(completed)
        lookup={(r['run_id'],r['id']):json.loads(r['data']) for r in db.sa.execute(select(candidates).where(candidates.c.run_id.in_(wanted))).mappings()} if wanted else {}
        raw_records=list(db.sa.execute(select(statement_transactions)).mappings())
        book_fetches=list(db.sa.execute(select(qbo_fetches,companies.c.code).join(companies,companies.c.id==qbo_fetches.c.company_id).where(qbo_fetches.c.status=='completed')).mappings())
    candidate_sources={(rid,r.get('sourceId')) for (rid,_),r in lookup.items()}
    result=[];previous={};seen_group_reviews=set()
    for h in histories:
        value=json.loads(h['data']);r=lookup.get((h['run_id'],value['candidate_id']))
        key=(h['run_id'],h['source_id'])
        result.append({'id':'review-'+str(h['id']),'time':h['time'],'actor':value.get('actor_name','Imported review'),
            'action':value['decision'],'note':value['note'],'run_id':h['run_id'],'transaction_id':h['source_id'],
            'entry_descriptions':value.get('entry_descriptions',{}),'entry_descriptions_edited':value.get('entry_descriptions_edited',False),
            'from_status':previous.get(key,{'matched':'Ready to review','suggested':'Needs review'}.get((r or {}).get('matchStatus'),'No match found')),'to_status':value['decision'],'transaction':r,'outcome':'success'})
        previous[key]=value['decision']
        group=(r or {}).get('groupReconciliation')
        group_key=(h['run_id'],(group or {}).get('id'),value.get('version'))
        if group and group_key not in seen_group_reviews:
            seen_group_reviews.add(group_key)
            for leg in group['outgoing']+group['incoming']:
                if (h['run_id'],leg['sourceId']) in candidate_sources:continue
                result.append({**result[-1],'id':'review-group-'+str(h['id'])+'-'+leg['sourceId'],
                               'transaction_id':leg['sourceId'],'transaction':{**r,**leg,'provenance':{'source':leg['provenance']}}})
        if r and r.get('counterpartId'):
            other_key=(h['run_id'],r['counterpartId'])
            result.append({**result[-1],'id':result[-1]['id']+'-other','transaction_id':r['counterpartId'],'transaction':opposite(r),
                           'from_status':previous.get(other_key,{'matched':'Ready to review','suggested':'Needs review'}.get(r.get('matchStatus'),'No match found'))})
            previous[other_key]=value['decision']
    # One visible matching event per source; a matched reciprocal pair is shown together.
    for run_id,audit in completed.items():
        seen=set();seen_groups=set()
        for (candidate_run,_),row in lookup.items():
            if candidate_run!=run_id:continue
            source=row.get('sourceId');other=row.get('counterpartId')
            paired=row.get('matchStatus')=='matched' and other
            key=(source,)
            if key in seen:continue
            seen.add(key)
            from .services.results import status_category
            status=status_category(row)
            label={'matched':'Matched','suggested':'Needs review (75%–below 95%)','low_review':'Needs review (below 75%)'}.get(status,'No match found')
            result.append({'id':f'match-{run_id}-{source}','time':audit['time'],'actor':'Automatic matching',
                'action':label,'note':row.get('reason',''),'run_id':run_id,'transaction_id':source,
                'from_status':'New','to_status':{'matched':'Ready to Post','suggested':'Needs review (75%–below 95%)','low_review':'Needs review (below 75%)'}.get(status,'No match found'),
                'transaction':row,'outcome':'success'})
            group=row.get('groupReconciliation')
            if group and group['id'] not in seen_groups:
                seen_groups.add(group['id'])
                for leg in group['outgoing']+group['incoming']:
                    if (run_id,leg['sourceId']) in candidate_sources:continue
                    result.append({**result[-1],'id':f'match-{run_id}-{leg["sourceId"]}',
                                   'transaction_id':leg['sourceId'],'transaction':{**row,**leg,'provenance':{'source':leg['provenance']}}})
            if paired and (run_id,other) not in candidate_sources:
                result.append({**result[-1],'id':f'match-{run_id}-{other}','transaction_id':other,'transaction':opposite(row)})
    import_actors={a['entity_id']:a['actor_name'] for a in audits if a['action']=='import.validated'}
    fetch_actors={json.loads(a['details']).get('fetch_id'):a['actor_name'] for a in audits if a['action']=='qbo.fetch_completed' and a['details']}
    for fetch in book_fetches:
        for r in json.loads(fetch['details']).get('rows',[]):
            row={'sourceId':r['id'],'company':fetch['code'],'account':r.get('account',''),'date':r['date'],'amount':float(r['amount']),'description':r.get('description','')}
            result.append({'id':'fetched-'+fetch['id']+'-'+r['id'],'time':fetch['created'],'actor':fetch_actors.get(fetch['id'],'QuickBooks fetch'),'action':'Transaction fetched','note':'Recorded QuickBooks book entry; not an unposted bank-feed item','run_id':None,'transaction_id':r['id'],'transaction':row,'from_status':'','to_status':'Recorded in QuickBooks','outcome':'success'})
    for raw in raw_records:
        t=json.loads(raw['data']);row={'sourceId':raw['source_id'],'company':raw['company_code'],'account':raw['account'],'date':str(t['date']),'amount':t['cents']/100,'description':t.get('description','')}
        result.append({'id':'uploaded-'+raw['import_id']+'-'+raw['source_id'],'time':raw['created'],'actor':import_actors.get(raw['import_id'],'Import'),
                       'action':'Transaction uploaded','note':'Raw bank transaction received','run_id':None,'transaction_id':raw['source_id'],'transaction':row,'from_status':'','to_status':'New','outcome':'success'})
    for item in audits:
        details=json.loads(item['details']) if item['details'] else {}
        if item['action']=='transaction.opened':
            row=details.get('transaction') or {};source=details.get('source_id')
            if row.get('counterpartId')==source:row=opposite(row)
            result.append({'id':item['id'],'time':item['time'],'actor':item['actor_name'],'action':'Transaction opened','note':'Viewed bank entry','run_id':details.get('run_id'),'transaction_id':source,'transaction':row,'from_status':'','to_status':'Opened','outcome':item['outcome'],'open_transfer':bool(row.get('id'))})
            continue
        if item['action'].startswith('posting.') and item['entity_type']=='transfer':
            run_id,_,source=item['entity_id'].partition(':')
            row=next((r for (rid,_),r in lookup.items() if rid==run_id and r.get('sourceId')==source),None)
            result.append({'id':item['id'],'time':item['time'],'actor':item['actor_name'],
                'action':LABELS.get(item['action'],item['action']),
                'note':details.get('error') or (('Verified QBO ID '+str(details['qbo_id'])) if details.get('qbo_id') else details.get('reason','Local posting workflow; no bank-feed matching is claimed.')),'run_id':run_id,'transaction_id':source,
                'transaction':row,'from_status':'','to_status':details.get('status','superseded'),'outcome':item['outcome']})
            continue
        if item['action']=='note.created' and item['entity_type']=='transfer':
            run_id,_,source=item['entity_id'].partition(':')
            row=next((r for (rid,_),r in lookup.items() if rid==run_id and r.get('sourceId')==source),None)
            result.append({'id':item['id'],'time':item['time'],'actor':item['actor_name'],'action':'Note added','note':(json.loads(item['after_data']) if item['after_data'] else {}).get('body',''),'run_id':run_id,'transaction_id':source,'transaction':row,'from_status':'','to_status':'Note saved','outcome':item['outcome']})
            continue
        result.append({'id':item['id'],'time':item['time'],'actor':item['actor_name'],'action':LABELS.get(item['action'],item['action'].replace('_',' ').replace('.',' ').title()),
            'note':details.get('error',''),'run_id':item['entity_id'] if item['entity_type']=='run' else None,
            'transaction_id':None,'transaction':None,'from_status':'','to_status':item['outcome'],'outcome':item['outcome'],
            'entity_type':item['entity_type'],'entity_id':item['entity_id'],'before':json.loads(item['before_data']) if item['before_data'] else None,
            'after':json.loads(item['after_data']) if item['after_data'] else None,'details':details})
    from .access import visible
    return sorted([r for r in result if visible(storage,r)],key=lambda e:(e['time'],str(e['id'])),reverse=True)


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


def filtered(storage,query='',person='',action='',company='',days=0,user=None,before=None,customer_id=''):
    items=entries(storage,user);cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat() if days else None
    codes,banks,batches,jobs=company_context(storage) if company or customer_id else ({},{},{},{})
    options={'people':sorted({e['actor'] for e in items}),'actions':sorted({e['action'] for e in items})}
    with storage.connection() as db:
        allowed=set(db.sa.execute(select(companies.c.code).where(companies.c.customer_id==customer_id)).scalars()) if customer_id else set()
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
        if company or customer_id:
            related=record_companies([r,e.get('before'),e.get('after'),e.get('details')],codes)
            entity=e.get('entity_id');kind=e.get('entity_type')
            if kind=='company' and entity in codes:related.add(codes[entity])
            if kind in ('bank_account','account') and banks.get(entity):related.add(banks[entity])
            if kind=='import':related.update(record_companies(batches.get(entity),codes))
            if e.get('run_id'):related.update(record_companies(jobs.get(e['run_id']),codes))
            if company and company not in related:continue
            if customer_id and related and not related&allowed:continue
            if customer_id and kind=='customer' and entity!=customer_id:continue
        if query and query.casefold() not in ' '.join(str(v or '') for v in [e['actor'],e['action'],e['note'],e.get('entity_id'),record,e.get('details'),*r.values()]).casefold():continue
        selected.append(e)
    return selected,options


@router.get('/activity')
def activity(request:Request,query:str='',person:str='',action:str='',company:str='',days:int=Query(0,ge=0,le=3660),page:int=Query(1,ge=1),before:datetime|None=None,customer_id:str=''):
    before=snapshot_before(before)
    items,options=filtered(request.app.state.storage,query,person,action,company,days,request.state.user,before,customer_id)
    return {'items':items[(page-1)*50:page*50],'total':len(items),'options':options,'page':page,'snapshot_before':before.isoformat()}


@router.get('/activity/transactions/{run_id}/{source_id}')
def transfer_history(request:Request,run_id:str,source_id:str):
    if run_id!='null':
        from fastapi import HTTPException
        if not request.app.state.storage.get_run(run_id):raise HTTPException(404,'Matching result not found')
    items=entries(request.app.state.storage,request.state.user)
    related={source_id}
    for entry in items:
        if entry['run_id']==run_id and entry['transaction_id']==source_id:
            row=entry.get('transaction') or {}
            if row.get('counterpartId') and (row.get('matchStatus')=='matched' or entry['action']=='Reviewed'):related.add(row['counterpartId'])
            if row.get('groupReconciliation'):related.update(row['groupReconciliation']['memberIds'])
    own=sorted([e for e in items if e['transaction_id']==source_id],key=lambda e:e['time'])
    other=sorted([e for e in items if e['transaction_id'] in related-{source_id}],key=lambda e:e['time'])
    return {'items':own,'counterpart_items':other}
