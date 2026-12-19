"""Read a consistent latest-result view without merging historical reruns."""
from datetime import datetime,timezone,date
from typing import Literal
import json
from fastapi import APIRouter,Request,Query,HTTPException
from sqlalchemy import select
from .database import runs,review_history
from .registry import list_registry
from .bank_exceptions import flagged_result
from .services.results import transaction_groups,count_breakdown,matches_account,matches_companies,shown_row,search_text
from .engine.downloads import result_workbook
from fastapi.responses import Response

router=APIRouter(prefix='/api/transfers')


def current_captures(request,customer_id,company=''):
    if not getattr(request.state,'user',None):return {}
    from .pending_sync import capture_status
    capture=capture_status(request.app.state.storage,request.state.user,customer_id)
    current={}
    for item in capture['items']:
        if item['customer_id']!=customer_id or company and item['company']!=company or item['observed'] is None:continue
        state=capture['processing_states'].get(item['company_id'],{})
        target=current.setdefault(item['company'],{**state,'without_rules':0})
        target['without_rules']+=item['without_rules']
    return current


def review_for_group(group,reviews):
    row=group['source'];decision=reviews.get(group['id']) or {}
    if not decision:
        decision=next((d for d in reviews.values() if d.get('run_id')==group['run_id'] and d.get('source_id')==row.get('counterpartId') and d.get('counterpart_id')==row['sourceId']),{})
    return decision


def view_state(group,reviews):
    row=group['source'];choice=review_for_group(group,reviews).get('decision')
    posting=row.get('qboPosting',{})
    if posting.get('status')=='posted' and posting.get('receipts'):return 'posted'
    if posting.get('status')=='linked' and posting.get('receipts'):return 'existing'
    if posting.get('status') in ('ready','partial','uncertain','executing','failed','stale'):return 'partial'
    overrides={'Not a transfer':'excluded','Candidate rejected':'missing','Manual Processing':'held','Held for review':'held','Check again later':'held'}
    if choice in overrides:return overrides[choice]
    if choice=='Reviewed':return 'approved'
    if row.get('existingMapped') is True:return 'existing'
    from .services.results import status_category
    return status_category(row)


def saved_transfers(storage,customer_id,company='',before=None,entry_basis='pairs',include_rules=False,capture_state=None):
    from .access import customer,company as require_company
    customer(customer_id)
    if company:require_company(company)
    registry=list_registry(storage)
    allowed={c['code'] for c in registry['companies'] if c['customer_id']==customer_id}
    if company and company not in allowed:raise HTTPException(404,'Company not found in the selected customer')
    from .current_data import reset_cutoff
    cutoff=reset_cutoff(storage)
    latest={}
    with storage.connection() as db:
        query=select(runs.c.id,runs.c.created).where(runs.c.status=='completed',runs.c.created>=cutoff)
        # Capture status already identifies the exact current snapshot.
        scoped={company} if company else allowed
        if capture_state and scoped.issubset(capture_state):
            identifiers=[capture_state[code]['run_id'] for code in scoped if capture_state[code].get('status')=='completed']
            query=query.where(runs.c.id.in_(identifiers))
        records=list(db.sa.execute(query.order_by(runs.c.created.desc(),runs.c.id.desc())).mappings())
        from .run_facts import run_facts
        known=run_facts(storage,db,[r['id'] for r in records])
    from .pending_sync import enforce_pending_scope
    for record in records:
        if record['id'] not in known:continue
        facts=known[record['id']];code=facts['focus_company']
        if code not in allowed or company and code!=company or code in latest:continue
        if capture_state and code in capture_state:
            active=capture_state[code]
            if active.get('status')!='completed' or active.get('run_id')!=record['id']:continue
        if before:
            created=datetime.fromisoformat(record['created'].replace('Z','+00:00'))
            if created.tzinfo is None:created=created.replace(tzinfo=timezone.utc)
            if created>before:continue
        sources=facts['sources']
        from .access import batch as require_batch
        try:require_batch(sources);enforce_pending_scope(sources)
        except HTTPException:continue
        latest[code]=storage.get_run(record['id'])
    items=[];reviews={};unclassified=[];seen=set();summaries=[];counts=[]
    for code,record in latest.items():
        result=flagged_result(storage,storage.result(record));saved=storage.reviews(record['id']);summaries.append(result.get('summary'));counts.append(count_breakdown(result))
        reviews.update({f"{record['id']}:{source}":value for source,value in saved.items()})
        for group in transaction_groups(result,include_rules=include_rules):
            source=group['source'];decision=saved.get(group['id'])
            selected=next((r for r in group['options'] if r['id']==(decision or {}).get('candidate_id')),source)
            # Exact reciprocal pairs are one transfer, not two table rows. Ambiguous entries stay separate.
            pair=tuple(sorted([selected['sourceId'],selected['counterpartId']])) if selected.get('matchStatus')=='matched' and selected.get('counterpartId') else (selected['sourceId'],)
            if entry_basis=='sources':pair=(source['company'],source['sourceId'])
            if pair in seen:continue
            seen.add(pair)
            identifier=f"{record['id']}:{group['id']}"
            items.append({**group,'id':identifier,'transaction_id':group['id'],'run_id':record['id']})
        unclassified.extend({**r,'company':code,'id':f"{record['id']}:{r['id']}",'run_id':record['id']} for r in result.get('unclassified',[]))
    from .transactions import decorate_groups
    decorate_groups(storage,items)
    items.sort(key=lambda g:(g['source']['date'],g['id']),reverse=True)
    history=[]
    if latest:
        with storage.connection() as db:
            for run_id,data in db.sa.execute(select(review_history.c.run_id,review_history.c.data).where(review_history.c.run_id.in_([r['id'] for r in latest.values()]))):
                value=json.loads(data);history.append({**value,'source_id':f"{run_id}:{value['source_id']}"})
    timings=[(s.get('timing') or {}).get('processing_seconds') for s in summaries if isinstance(s,dict)]
    timing={'processing_seconds':sum(timings)} if len(timings)==len(summaries) and timings and all(isinstance(t,(int,float)) and t>=0 for t in timings) else None
    return {'items':items,'reviews':reviews,'history':history,'timing':timing,'latest_created':max((r['created'] for r in latest.values()),default=None),'unclassified':unclassified,'run_ids':[r['id'] for r in latest.values()],
        'count_breakdown':{k:sum(c[k] for c in counts) for k in ('checked','transfer_entries','classification_needed','not_selected')},
        'summary':summaries[0] if len(summaries)==1 else None,'companies':list(latest),'focus_company':company,'customer_id':customer_id,'total':len(items)}


@router.get('')
def transfers(request:Request,customer_id:str=Query(min_length=1),company:str='',page:int=Query(1,ge=1),page_size:int=Query(250,ge=1,le=5000),before:datetime|None=None,entry_basis:Literal['pairs','sources']='pairs',include_rules:bool=False):
    if before and before.tzinfo is None:before=before.replace(tzinfo=timezone.utc)
    before=before or datetime.now(timezone.utc)
    captures=current_captures(request,customer_id,company)
    data=saved_transfers(request.app.state.storage,customer_id,company,before,entry_basis,include_rules,captures)
    if captures:data['count_breakdown']['awaiting_processing']=sum(c.get('without_rules',0) for c in captures.values() if c.get('status')!='completed')
    return {'snapshot_before':before.isoformat(),**data,'items':data['items'][(page-1)*page_size:page*page_size],'page':page}


@router.get('/export.xlsx')
def export_transfers(request:Request,customer_id:str=Query(min_length=1),company:str='',kind:Literal['Interbank','Intercompany','Unclassified']|None=None,review_status:Literal['all','ready','matched','approved','posted','existing','partial','suggested','low_review','held','missing','manual','excluded']='all',query:str='',account:str='',from_company:str='',to_company:str='',date_from:date|None=None,date_to:date|None=None):
    if date_from and date_to and date_from>date_to:raise HTTPException(422,'Start date must be before end date')
    data=saved_transfers(request.app.state.storage,customer_id,company,capture_state=current_captures(request,customer_id,company))
    rows=[];reviews={}
    for group in data['items']:
        source=group['source'];state=view_state(group,data['reviews'])
        if review_status=='all' and state=='excluded':continue
        if review_status=='ready' and state!='matched':continue
        if review_status=='approved' and state!='approved':continue
        if review_status=='manual' and state!='held':continue
        if review_status=='low_review' and state not in ('low_review','missing'):continue
        if review_status not in ('all','ready','approved','manual','low_review') and state!=review_status:continue
        if kind and source['kind']!=kind or account and not matches_account(source,account):continue
        if not matches_companies(shown_row(group,data['reviews']),from_company,to_company):continue
        if date_from and source['date']<date_from.isoformat() or date_to and source['date']>date_to.isoformat():continue
        if query and not any(query.strip().casefold() in search_text(r) for r in group['options']):continue
        for row in group['options']:rows.append({**row,'sourceId':group['id']})
        if group['id'] in data['reviews']:reviews[group['id']]=data['reviews'][group['id']]
    from .audit import event
    with request.app.state.storage.connection() as db:event(db,'excel.exported','customer',customer_id,details={'rows':len(rows),'focus_company':company,'run_ids':data['run_ids']})
    return Response(result_workbook(rows,reviews),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="Transfer_Review.xlsx"'})
