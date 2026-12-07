"""Bank activity from one completed raw-input snapshot per account, never summed across reruns."""
from fastapi import APIRouter,Request
from sqlalchemy import select,func
from .database import observations,runs,accounts,companies

router=APIRouter(prefix='/api/registry')

def bank_activity(storage):
    from .current_data import reset_cutoff
    cutoff=reset_cutoff(storage)
    with storage.connection() as db:
        registered=db.sa.execute(select(accounts.c.id,accounts.c.last_four,companies.c.code).join(companies,companies.c.id==accounts.c.company_id)).mappings().all()
        rows=db.sa.execute(select(observations.c.run_id,observations.c.company_code,observations.c.account,
            func.count().label('total'),func.min(observations.c.date).label('first'),func.max(observations.c.date).label('last'),runs.c.created)
            .join(runs,runs.c.id==observations.c.run_id).where(runs.c.status=='completed',runs.c.created>=cutoff,observations.c.origin=='Raw')
            .group_by(observations.c.run_id,observations.c.company_code,observations.c.account,runs.c.created)
            .order_by(runs.c.created.desc(),observations.c.run_id.desc())).mappings().all()
    latest={}
    for row in rows:latest.setdefault((row['company_code'],row['account']),row)
    items={}
    from .access import current
    scope=current()
    for bank in registered:
        if scope is not None and bank['id'] not in {key for key,value in scope['banks'].items() if value in scope['companies']}:continue
        row=latest.get((bank['code'],bank['last_four']))
        if not row:items[bank['id']]=None;continue
        first,last=row['first'][:7],row['last'][:7]
        fy,fm=map(int,first.split('-'));ly,lm=map(int,last.split('-'))
        months=(ly-fy)*12+lm-fm+1
        items[bank['id']]={'average':round(row['total']/months,1),'transactions':row['total'],'months':months,'from':first,'to':last,'run_id':row['run_id']}
    return {'items':items,'basis':'Raw bank entries from the latest completed snapshot containing each bank, divided by calendar months between its first and last raw entry, including empty intervening months. Partial months are included.'}

@router.get('/bank-activity')
def get_bank_activity(request:Request):return bank_activity(request.app.state.storage)


@router.get('/statements')
def saved_statements(request:Request,company:str):
    from fastapi import HTTPException
    from .registry import list_registry
    from .services.statement_sources import freeze_sources
    storage=request.app.state.storage
    if not any(c['code']==company for c in list_registry(storage)['companies']):
        raise HTTPException(404,'Company not found')
    snapshot=freeze_sources(storage,{'id':'inventory','focus_company':company,'registry_enforced':True,'files':[]})
    return {'items':[{k:f.get(k) for k in ('company','account','bank_account_id','filename','bytes','row_count','first_date','last_date','source_import_id')} for f in snapshot['files']], 'policy':snapshot['source_policy']}
