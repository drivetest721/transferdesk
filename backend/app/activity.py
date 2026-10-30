"""Workspace transfer history, including migrated review records; accountant-facing Excel."""
from datetime import datetime,timedelta,timezone
from io import BytesIO
import json
from fastapi import APIRouter,Request,Query
from fastapi.responses import Response
from sqlalchemy import select
import openpyxl
from .database import review_history,audit_events,candidates

router=APIRouter(prefix='/api')
LABELS={'run.queued':'Matching requested','run.started':'Matching started','run.completed':'Matching completed',
        'run.failed':'Matching failed','import.validated':'Files imported','import.invalid':'Import needs attention','excel.exported':'Excel downloaded'}


def entries(storage):
    with storage.connection() as db:
        histories=[dict(r) for r in db.sa.execute(select(review_history).order_by(review_history.c.time)).mappings()]
        audits=[dict(r) for r in db.sa.execute(select(audit_events).where(audit_events.c.action.in_(list(LABELS)))).mappings()]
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
        result.append({'id':item['id'],'time':item['time'],'actor':item['actor_name'],'action':LABELS[item['action']],
            'note':details.get('error',''),'run_id':item['entity_id'] if item['entity_type']=='run' else None,
            'transaction_id':None,'transaction':None,'from_status':'','to_status':item['outcome'],'outcome':item['outcome']})
    return sorted(result,key=lambda e:e['time'],reverse=True)


def filtered(storage,query='',person='',action='',company='',days=0):
    items=entries(storage);cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat() if days else None
    options={'people':sorted({e['actor'] for e in items}),'actions':sorted({e['action'] for e in items})}
    selected=[]
    for e in items:
        r=e.get('transaction') or {}
        if person and e['actor']!=person or action and e['action']!=action:continue
        if cutoff and e['time']<cutoff:continue
        if company and company not in (r.get('company'),r.get('otherCompany')):continue
        if query and query.casefold() not in ' '.join(str(v or '') for v in [e['actor'],e['action'],e['note'],*r.values()]).casefold():continue
        selected.append(e)
    return selected,options


@router.get('/activity')
def activity(request:Request,query:str='',person:str='',action:str='',company:str='',days:int=Query(0,ge=0,le=3660),page:int=Query(1,ge=1)):
    items,options=filtered(request.app.state.storage,query,person,action,company,days)
    return {'items':items[(page-1)*50:page*50],'total':len(items),'options':options,'page':page}


@router.get('/activity/transactions/{run_id}/{source_id}')
def transfer_history(request:Request,run_id:str,source_id:str):
    return {'items':[e for e in entries(request.app.state.storage) if e['run_id']==run_id and e['transaction_id']==source_id]}


@router.get('/activity/export.xlsx')
def export(request:Request,query:str='',person:str='',action:str='',company:str='',days:int=Query(0,ge=0,le=3660)):
    items,_=filtered(request.app.state.storage,query,person,action,company,days)
    book=openpyxl.Workbook();sheet=book.active;sheet.title='Activity log'
    sheet.append(['When (UTC)','Who','Action','Company','Account','Transaction date','Amount','Counterpart company','Counterpart account','Counterpart amount','Previous review','New review','Note'])
    for e in items:
        r=e['transaction'] or {}
        sheet.append([e['time'],e['actor'],e['action'],r.get('company'),r.get('account'),r.get('date'),r.get('amount'),r.get('otherCompany'),r.get('otherAccount'),r.get('otherAmount'),e['from_status'],e['to_status'],e['note']])
    from openpyxl.styles import Font,Alignment
    for row in sheet:
        for cell in row:
            if cell.data_type=='f':cell.data_type='s'
            cell.alignment=Alignment(vertical='top',wrap_text=True)
    for cell in sheet[1]:cell.font=Font(bold=True)
    for column in sheet.columns:sheet.column_dimensions[column[0].column_letter].width=26
    sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
    buffer=BytesIO();book.save(buffer)
    return Response(buffer.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="Activity_Log.xlsx"'})
