"""Explicit, versioned posting previews and guarded accounting execution."""
from typing import Literal
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from .services.posting_plans import build_plan,read_plan
from .services.posting_execution import configure,execute

router=APIRouter(prefix='/api/qbo/posting-plans')

class PlanRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    run_id:str=Field(min_length=1,max_length=32)
    transaction_id:str=Field(min_length=1,max_length=32)
    candidate_id:str=Field(min_length=1,max_length=32)
    expected_version:int=Field(ge=1)

class AutoRequest(PlanRequest):
    distinct_transactions_confirmed:bool=False

class LineChange(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    line_id:str=Field(min_length=1,max_length=80)
    account_id:str|None=Field(default=None,max_length=80,pattern=r'^[A-Za-z0-9-]+$')
    description:str|None=Field(default=None,min_length=1,max_length=1000)

class OperationChoice(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    company_id:str=Field(min_length=32,max_length=32)
    mode:Literal['create','link','correct']='create'
    due_account_id:str|None=Field(default=None,max_length=80,pattern=r'^[A-Za-z0-9-]+$')
    entity_type:Literal['Transfer','JournalEntry','Purchase','Deposit']|None=None
    qbo_id:str|None=Field(default=None,max_length=80,pattern=r'^[A-Za-z0-9-]+$')
    unreconciled_confirmed:bool=False
    line_changes:list[LineChange]=Field(default_factory=list,max_length=200)

class ConfigureRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    expected_revision:int=Field(ge=1)
    operations:list[OperationChoice]=Field(min_length=1,max_length=10)
    source_references:dict[str,str]=Field(default_factory=dict,max_length=200)
    effective_dates:dict[str,str]=Field(default_factory=dict,max_length=10)
    memo:str|None=Field(default=None,max_length=1000)
    reason:str=Field(min_length=10,max_length=5000)
    identities_confirmed:bool=False
    distinct_transactions_confirmed:bool=False
    absence_confirmed:bool=False
    group_representation_confirmed:bool=False

class ExecuteRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_revision:int=Field(ge=1)
    confirmation_hash:str=Field(pattern=r'^[a-f0-9]{64}$')
    retry:bool=False

class DiscardRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    expected_revision:int=Field(ge=1)
    reason:str=Field(min_length=10,max_length=5000)

class ResolveRequest(ExecuteRequest):
    operation_id:str=Field(pattern=r'^[a-f0-9]{32}$')
    qbo_id:str=Field(pattern=r'^[A-Za-z0-9-]{1,80}$')
    reason:str=Field(min_length=10,max_length=5000)
    identity_confirmed:bool=False

@router.post('/{identifier}/resolve-existing')
def resolve_identity(identifier:str,body:ResolveRequest,request:Request):
    from .services.posting_execution import resolve_existing
    return resolve_existing(request.app.state.storage,identifier,body,manager(request))

@router.post('/{identifier}/discard')
def discard_plan(identifier:str,body:DiscardRequest,request:Request):
    from .services.posting_execution import discard
    return discard(request.app.state.storage,identifier,body.expected_revision,body.reason,manager(request))

def manager(request):
    user=getattr(request.state,'user',None)
    if not user or user['role'] not in ('manager','developer'):raise HTTPException(403,'A Manager or Developer must configure and execute QBO posting.')
    return user

@router.post('/{identifier}/configure')
def configure_plan(identifier:str,body:ConfigureRequest,request:Request):
    result=configure(request.app.state.storage,identifier,body,manager(request))
    public=read_plan(request.app.state.storage,result['id'])
    if result.get('alias_source_ids'):public['alias_source_ids']=result['alias_source_ids']
    return public

@router.post('/{identifier}/execute')
def execute_plan(identifier:str,body:ExecuteRequest,request:Request):
    return execute(request.app.state.storage,identifier,body,manager(request))

@router.get('')
def current_plan(request:Request,run_id:str,source_id:str):
    from .services.posting_execution import find_plan,refresh_status
    plan=find_plan(request.app.state.storage,run_id,source_id)
    return {'plan':get_plan(plan['id'],request) if plan and plan.get('confirmation_hash') else plan}

@router.get('/accounts/{company_id}')
def posting_accounts(company_id:str,request:Request):
    manager(request)
    from .qbo_routes import require_connection
    from . import qbo_client as api
    require_connection(request.app.state.storage,company_id)
    records=api.query_all(request.app.state.storage,company_id,'Account','Active = true')
    return {'items':[{key:r.get(key) for key in ('Id','Name','AccountType','CurrencyRef')} for r in records if r.get('Active') is True]}

@router.get('/{identifier}/entity')
def inspect_posting_entity(identifier:str,request:Request,company_id:str,entity_type:str,qbo_id:str):
    manager(request)
    plan=read_plan(request.app.state.storage,identifier)
    if company_id not in {o['company_id'] for o in plan['operations']}:raise HTTPException(403,'Company is outside this posting plan.')
    from .services.posting_execution import entity_read,protected
    record=entity_read(request.app.state.storage,company_id,entity_type,qbo_id)
    return {'id':record['Id'],'sync_token':record['SyncToken'],'date':record.get('TxnDate'),'protected':protected(record),
            'lines':[{'id':str(line.get('Id','')),'amount':line.get('Amount'),'description':line.get('Description',''),
                      'account_id':str((next((line[k].get('AccountRef',{}) for k in ('JournalEntryLineDetail','AccountBasedExpenseLineDetail','DepositLineDetail') if isinstance(line.get(k),dict)),{})).get('value',''))}
                     for line in record.get('Line',[])]}

@router.post('')
def create_plan(body:PlanRequest,request:Request):
    user=getattr(request.state,'user',None)
    if not user or user['role'] not in ('reviewer','manager','developer'):
        raise HTTPException(403,'A Reviewer, Manager or Developer must prepare a posting plan.')
    plan=build_plan(request.app.state.storage,body,user)
    return read_plan(request.app.state.storage,plan['id'])

def confirm_nearby(operations,body):
    from .services.posting_plans import nearby_message
    nearby=[c for o in operations for c in o['evidence'].get('nearby',[])]
    if nearby and not body.distinct_transactions_confirmed:raise HTTPException(409,nearby_message(nearby))

@router.post('/auto')
def post_approved_transfer(body:AutoRequest,request:Request):
    """Direct create for an unambiguous captured same-company transfer only."""
    actor=manager(request)
    storage=request.app.state.storage
    from .services.posting_execution import find_plan
    existing=find_plan(storage,body.run_id,body.transaction_id)
    if existing and existing['status'] in ('posted','linked'):
        raise HTTPException(409,'This transfer already has a verified QBO entry. No second posting is allowed.')
    if existing and existing.get('confirmation_hash'):
        if existing['status']=='ready':
            if existing.get('candidate_id')!=body.candidate_id:
                raise HTTPException(409,'The saved QBO operation belongs to a different approved pair. Refresh its status.')
            return execute(storage,existing['id'],ExecuteRequest(expected_revision=existing['revision'],confirmation_hash=existing['confirmation_hash']),actor)
        raise HTTPException(409,'A QBO operation is already prepared or started. Open its saved status; do not create another.')
    plan=read_plan(storage,build_plan(storage,body,actor)['id'])
    if not plan['write_enabled']:
        raise HTTPException(403,'QBO accounting writes are disabled in the running backend. Check both production write switches.')
    operations=plan['operations'];statements=plan['statement_dates']
    if len(operations)==2:
        from .preferences import workspace
        from . import qbo_client as api
        company_ids={o['company_id'] for o in operations}
        pairs=workspace(storage,'intercompany_accounts',[])['value']
        pair=next((p for p in pairs if {p['company_a'],p['company_b']}==company_ids),None)
        if not pair:
            raise HTTPException(409,'Save the Due from / Due to account mappings for this company pair in Settings first.')
        if (len(statements)!=2 or len({s['date'] for s in statements})!=1
            or not all(str(s.get('bank_reference') or '').startswith('pending:') for s in statements)
            or any(not o['evidence']['complete'] or o['evidence']['candidates'] for o in operations)):
            raise HTTPException(409,'Direct intercompany posting requires two captured rows with the same date and complete ledger checks without possible existing entries in both companies.')
        confirm_nearby(operations,body)
        choices=[]
        for operation in operations:
            label=pair['account_a'] if pair['company_a']==operation['company_id'] else pair['account_b']
            live=api.query_all(storage,operation['company_id'],'Account','Active = true')
            matches=[a for a in live if label and label in (a.get('FullyQualifiedName'),a.get('Name')) and a.get('Active') is True
                     and a.get('AccountType') in ('Other Current Asset','Other Current Liability','OtherCurrentAsset','OtherCurrentLiability')]
            if len(matches)!=1:
                raise HTTPException(409,f"{operation['company']}: the saved Due from / Due to label must match exactly one active QBO asset or liability account. Check Settings → Intercompany accounts.")
            choices.append(OperationChoice(company_id=operation['company_id'],mode='create',due_account_id=str(matches[0]['Id'])))
        configured=configure(storage,plan['id'],ConfigureRequest(expected_revision=plan['revision'],operations=choices,
            effective_dates={o['company_id']:statements[0]['date'] for o in operations},
            reason='Manager approved intercompany settlement using the saved Due from / Due to account mappings and complete ledger checks.',
            identities_confirmed=True,absence_confirmed=True,distinct_transactions_confirmed=body.distinct_transactions_confirmed),actor)
        return execute(storage,configured['id'],ExecuteRequest(expected_revision=configured['revision'],confirmation_hash=configured['confirmation_hash']),actor)
    if (len(operations)!=1 or operations[0]['action']!='create-missing' or operations[0]['entity_type']!='Transfer'
        or not operations[0]['evidence']['complete'] or operations[0]['evidence']['candidates']
        or len(statements)!=2 or len({s['date'] for s in statements})!=1
        or not all(str(s.get('bank_reference') or '').startswith('pending:') for s in statements)):
        raise HTTPException(409,'Direct QBO posting requires two captured bank rows in one company, a single date, and a complete ledger check with no possible existing entry. Review this transfer separately.')
    confirm_nearby(operations,body)
    operation=operations[0]
    configured=configure(storage,plan['id'],ConfigureRequest(expected_revision=plan['revision'],
        operations=[OperationChoice(company_id=operation['company_id'],mode='create')],
        effective_dates={operation['company_id']:statements[0]['date']},
        memo=(operation.get('payload') or {}).get('PrivateNote'),
        reason='Manager approved direct QBO Transfer after the complete ledger duplicate check.',
        identities_confirmed=True,absence_confirmed=True,distinct_transactions_confirmed=body.distinct_transactions_confirmed),actor)
    return execute(storage,configured['id'],ExecuteRequest(expected_revision=configured['revision'],confirmation_hash=configured['confirmation_hash']),actor)

@router.get('/{identifier}')
def get_plan(identifier:str,request:Request):
    from .services.posting_execution import refresh_status,execution_policy
    plan=refresh_status(request.app.state.storage,identifier)
    if plan.get('confirmation_hash') and plan['status'] not in ('posted','linked'):
        try:execution_policy(request.app.state.storage,plan,getattr(request.state,'user',None) or {})
        except HTTPException as exc:
            plan['execution_allowed']=False
            plan['execution_blocker']=str(exc.detail)
    return plan
