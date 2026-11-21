"""Directional, audited bank-pair rules; all settings writes require Manager access."""
from copy import deepcopy
import json
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,ConfigDict,Field,model_validator
from typing import Literal
from sqlalchemy import select
from .database import accounts,companies,workspace_preferences
from .preferences import workspace,require_admin
from .storage import now
from .audit import event

router=APIRouter(prefix='/api/settings/bank-exceptions')
KEY='bank_exceptions'

class ExceptionBody(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True,allow_inf_nan=False)
    name:str=Field(min_length=1,max_length=160)
    source_account_id:str
    target_account_id:str
    action:Literal['require_note','require_manager','block','warn']='require_note'
    condition:Literal['any','amount_above','amount_below','description_contains']='any'
    threshold:float=Field(default=0,ge=0,le=1000000000000)
    keyword:str=Field(default='',max_length=200)
    direction:Literal['one_way','both']='one_way'
    active:bool=True
    notes:str=Field(default='',max_length=5000)
    expected_version:int=Field(ge=0)

    @model_validator(mode='after')
    def condition_values(self):
        if self.condition=='description_contains' and not self.keyword:raise ValueError('Enter the description text to check')
        if self.condition!='description_contains':self.keyword=''
        if self.condition not in ('amount_above','amount_below'):self.threshold=0
        return self

@router.get('')
def list_exceptions(request:Request):
    value=workspace(request.app.state.storage,KEY,[])
    from .access import current
    scope=current()
    if scope is not None:value['value']=[r for r in value['value'] if scope['banks'].get(r['source_account_id']) in scope['companies'] and scope['banks'].get(r['target_account_id']) in scope['companies']]
    return value

def save_exception(request,body,code=None):
    require_admin(request);storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        saved=db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key==KEY)).mappings().first()
        version=saved['version'] if saved else 0
        if body.expected_version!=version:raise HTTPException(409,'Exceptions changed. Refresh before saving.')
        rules=json.loads(saved['data']) if saved else []
        before=next((r for r in rules if r['code']==code),None)
        if code and not before:raise HTTPException(404,'Exception not found')
        banks=db.sa.execute(select(accounts.c.id,companies.c.customer_id).join(companies,companies.c.id==accounts.c.company_id).where(accounts.c.id.in_([body.source_account_id,body.target_account_id]))).mappings().all()
        if len(banks)!=2:raise HTTPException(422,'Choose two different registered bank accounts')
        if banks[0]['customer_id']!=banks[1]['customer_id']:raise HTTPException(422,'Both banks must belong to the same customer')
        if any(r['code']!=code and r['source_account_id']==body.source_account_id and r['target_account_id']==body.target_account_id and r.get('direction','one_way')==body.direction and r.get('condition','any')==body.condition and r.get('threshold',0)==body.threshold and r.get('keyword','').casefold()==body.keyword.casefold() for r in rules):raise HTTPException(409,'An exception for this bank pair and condition already exists. Edit that rule instead.')
        ordinal=len(rules)+1
        while any(r['code']==f'EXC-{ordinal:06d}' for r in rules):ordinal+=1
        value={**body.model_dump(exclude={'expected_version'}),'code':code or f'EXC-{ordinal:06d}','created':before['created'] if before else now(),'updated':now()}
        values=[value if r['code']==code else r for r in rules] if before else [*rules,value]
        record={'key':KEY,'data':json.dumps(values),'version':version+1,'updated':now()}
        if saved:db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key==KEY).values(**record))
        else:db.sa.execute(workspace_preferences.insert().values(**record))
        event(db,'bank_exception.updated' if before else 'bank_exception.created','bank_exception',value['code'],before=before,after=value)
    return {'item':value,'version':version+1}

@router.post('',status_code=201)
def create(request:Request,body:ExceptionBody):return save_exception(request,body)

@router.post('/{code}')
def update(code:str,request:Request,body:ExceptionBody):return save_exception(request,body,code)

def flagged_result(storage,result):
    """Evaluate current rules on a copy. Stored matching snapshots remain intact."""
    rules=[r for r in workspace(storage,KEY,[])['value'] if r['active']]
    if not rules:return result
    with storage.connection() as db:
        banks=db.sa.execute(select(accounts.c.id,accounts.c.last_four,companies.c.code).join(companies,companies.c.id==accounts.c.company_id)).mappings().all()
    lookup={(r['code'],r['last_four']):r['id'] for r in banks}
    result=deepcopy(result)
    for row in result['rows']:
        source=lookup.get((row.get('company'),str(row.get('account'))))
        target=lookup.get((row.get('otherCompany'),str(row.get('otherAccount'))))
        if (row.get('amount') or 0)>0:source,target=target,source
        def applies(rule):
            pair=rule['source_account_id']==source and rule['target_account_id']==target
            if rule.get('direction')=='both':pair=pair or rule['source_account_id']==target and rule['target_account_id']==source
            if not pair:return False
            condition=rule.get('condition','any');amount=abs(row.get('amount') or 0)
            if condition=='amount_above':return amount>rule.get('threshold',0)
            if condition=='amount_below':return amount<rule.get('threshold',0)
            if condition=='description_contains':return rule.get('keyword','').casefold() in ((row.get('description') or '')+' '+(row.get('otherDescription') or '')).casefold()
            return True
        if row.get('groupReconciliation'):
            group = row['groupReconciliation']
            hits = []
            # Evaluate all potential bank legs; group membership must never
            # bypass a restriction simply because it has no invented pair.
            for outgoing in group['outgoing']:
                for incoming in group['incoming']:
                    source=lookup.get((outgoing['company'], str(outgoing['account'])))
                    target=lookup.get((incoming['company'], str(incoming['account'])))
                    original=row
                    row={**outgoing, 'otherDescription':incoming['description']}
                    hits.extend(r for r in rules if applies(r))
                    row=original
            hits=list({r['code']:r for r in hits}.values())
        else:
            hits=[r for r in rules if applies(r)]
        if not hits:continue
        row['exceptionCodes']=[r['code'] for r in hits]
        row['exceptions']=[{'code':r['code'],'name':r['name'],'notes':r['notes'],'action':r.get('action','require_note')} for r in hits]
        row['approvalBlocked']=any(r.get('action')=='block' for r in hits)
        row['managerRequired']=any(r.get('action')=='require_manager' for r in hits)
        row['originalMatchStatus']=row['matchStatus']
        row['originalStatus']=row['status']
        if row['matchStatus'] in ('matched','group_matched') and any(r.get('action','require_note')!='warn' for r in hits):row['matchStatus']='suggested';row['status']='Suggested - bank exception triggered; review required'
        row['reason']=(row.get('reason') or '')+'; Bank exception: '+', '.join(r['code']+' - '+r['name'] for r in hits)
    return result
