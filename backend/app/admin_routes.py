from datetime import datetime
from .pagination import snapshot_before
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,ConfigDict,Field,model_validator
from typing import Literal,Annotated
from pydantic import StringConstraints
from sqlalchemy import select,func
import json
from . import registry
from .database import audit_events,request_logs,users,sessions
from .auth import create_user,public_user
from .audit import event
from .storage import now
from .team import TeamDetails,validate_team
from .currency_input import CurrencyInput,ReportingCurrencyInput

router=APIRouter(prefix='/api')


class ToolConnection(BaseModel):
    name:str=Field(min_length=1,max_length=80)
    status:Literal['not_connected','planned','manual_import','connected']='not_connected'


class CompanyDetails(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    notes:str=Field(default='',max_length=5000)
    posting_start_date:str=Field(default='',max_length=10)
    posting_end_date:str=Field(default='',max_length=10)
    company_type:str=Field(default='',max_length=80)
    summary:str=Field(default='',max_length=300)
    inhouse_manager:str=Field(default='',max_length=160)
    outhouse_manager:str=Field(default='',max_length=160)
    customer_handler:str=Field(default='',max_length=160)
    manager:str=Field(default='',max_length=160)
    handled_by:str=Field(default='',max_length=160)
    contact_email:str=Field(default='',max_length=254)
    country:str=Field(default='',max_length=80)
    reporting_currency:ReportingCurrencyInput=''
    qbo_realm_id:str=Field(default='',max_length=60)
    tools:list[ToolConnection]=Field(default_factory=list,max_length=30)

    @model_validator(mode='after')
    def posting_window(self):
        from datetime import date
        if bool(self.posting_start_date)!=bool(self.posting_end_date):raise ValueError('Provide both start and end posting dates, or leave both blank')
        if self.posting_start_date:
            date.fromisoformat(self.posting_start_date);date.fromisoformat(self.posting_end_date)
            if self.posting_start_date>self.posting_end_date:raise ValueError('Start posting date must not be after end posting date')
        return self


class BankDetails(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    feed_type:Literal['manual','bank_feed','api']='manual'
    connection_status:Literal['not_connected','pending','active','error']='not_connected'
    account_holder:str=Field(default='',max_length=160)
    manager:str=Field(default='',max_length=160)
    purpose:str=Field(default='',max_length=300)
    branch:str=Field(default='',max_length=160)
    swift_code:str=Field(default='',max_length=20)
    qbo_account_id:str=Field(default='',max_length=80)
    opened_date:str=Field(default='',max_length=10)
    closed_date:str=Field(default='',max_length=10)
    notes:str=Field(default='',max_length=5000)


def read_admin(request):
    user=getattr(request.state,'user',None)
    if not user or user['role'] not in ('viewer','manager','developer'):raise HTTPException(403,'Settings read access is required')
    return request.app.state.storage


def admin(request):
    user=getattr(request.state,'user',None)
    if not user or user['role'] not in ('manager','developer'):raise HTTPException(403,'Administrator access is required')
    return request.app.state.storage


class CompanyCreate(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    code:str=Field(min_length=1,max_length=40,pattern=r'^[A-Za-z0-9][A-Za-z0-9_-]*$')
    name:str=Field(min_length=1,max_length=160)
    legal_name:str|None=Field(default=None,max_length=200)
    aliases:list[str]=Field(default_factory=list,max_length=30)
    customer_id:str|None=Field(default=None,min_length=32,max_length=32)
    pseudoname:str=Field(default='',max_length=80)
    details:CompanyDetails=Field(default_factory=CompanyDetails)


class CompanyUpdate(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=160)
    legal_name:str|None=Field(default=None,max_length=200)
    aliases:list[str]=Field(default_factory=list,max_length=30)
    pseudoname:str=Field(default='',max_length=80)
    details:CompanyDetails=Field(default_factory=CompanyDetails)
    expected_version:int=Field(ge=1)


class AccountCreate(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=160)
    bank_name:str=Field(min_length=1,max_length=160)
    last_four:str=Field(pattern=r'^\d{4}$')
    account_type:Literal['Bank','Card']='Bank'
    currency:CurrencyInput=None
    ownership_verified:bool=False
    pseudoname:str=Field(default='',max_length=80)
    details:BankDetails=Field(default_factory=BankDetails)
    account_number:str|None=Field(default=None,min_length=4,max_length=64,pattern=r'^[A-Za-z0-9 -]+$')
    initial_status:Literal['active','inactive','closed']='active'


class AccountUpdate(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=160)
    bank_name:str=Field(min_length=1,max_length=160)
    currency:CurrencyInput=None
    ownership_verified:bool=False
    pseudoname:str=Field(default='',max_length=80)
    details:BankDetails=Field(default_factory=BankDetails)
    account_number:str|None=Field(default=None,min_length=4,max_length=64,pattern=r'^[A-Za-z0-9 -]+$')
    expected_version:int=Field(ge=1)


class StatusChange(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    status:Literal['active','paused','inactive','closed']
    reason:str=Field(min_length=3,max_length=500)
    expected_version:int=Field(ge=1)


class UserCreate(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    username:str=Field(min_length=3,max_length=80,pattern=r'^[a-zA-Z0-9_.@-]+$')
    display_name:str=Field(min_length=1,max_length=160)
    password:Annotated[str,StringConstraints(strip_whitespace=False,min_length=12,max_length=200)]
    must_change_password:bool=False
    role:Literal['viewer','reviewer','manager','developer']='reviewer'
    email:str=Field(default='',max_length=254,pattern=r'^(?:[^\s@]+@[^\s@]+\.[^\s@]+)?$')
    team:TeamDetails=Field(default_factory=TeamDetails)


class CustomerBody(BaseModel):
    notes:str=Field(default='',max_length=5000)
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=160)
    pseudoname:str=Field(default='',max_length=80)
    contact_name:str=Field(default='',max_length=160)
    email:str=Field(default='',max_length=254)
    expected_version:int|None=None


@router.post('/admin/customers',status_code=201)
def customer_create(request:Request,body:CustomerBody):return registry.save_customer(admin(request),body)


@router.post('/admin/customers/{identifier}')
def customer_update(identifier:str,request:Request,body:CustomerBody):return registry.save_customer(admin(request),body,identifier)


@router.post('/admin/customers/{identifier}/status')
def customer_status(identifier:str,request:Request,body:StatusChange):return registry.change_status(admin(request),'customer',identifier,body)


@router.get('/admin/accounts/{identifier}/number')
def account_number(identifier:str,request:Request):
    from fastapi.responses import JSONResponse
    return JSONResponse(registry.reveal_account_number(admin(request),identifier),headers={'Cache-Control':'no-store'})


@router.get('/registry')
def get_registry(request:Request):return registry.list_registry(request.app.state.storage)


@router.post('/admin/companies',status_code=201)
def company_create(request:Request,body:CompanyCreate):return registry.create_company(admin(request),body)


@router.post('/admin/companies/{identifier}')
def company_update(identifier:str,request:Request,body:CompanyUpdate):return registry.update_company(admin(request),identifier,body)


@router.post('/admin/companies/{identifier}/status')
def company_status(identifier:str,request:Request,body:StatusChange):return registry.change_status(admin(request),'company',identifier,body)


@router.post('/admin/companies/{identifier}/accounts',status_code=201)
def account_create(identifier:str,request:Request,body:AccountCreate):return registry.create_account(admin(request),identifier,body)


@router.post('/admin/accounts/{identifier}')
def account_update(identifier:str,request:Request,body:AccountUpdate):return registry.update_account(admin(request),identifier,body)


@router.post('/admin/accounts/{identifier}/status')
def account_status(identifier:str,request:Request,body:StatusChange):return registry.change_status(admin(request),'bank_account',identifier,body)


@router.get('/admin/audit')
def audit(request:Request,page:int=1,action:str='',entity_id:str='',outcome:str='',before:datetime|None=None):
    storage=read_admin(request);page=max(1,page)
    before=snapshot_before(before)
    conditions=[audit_events.c.time<=before.isoformat()]
    if action:conditions.append(audit_events.c.action==action)
    if entity_id:conditions.append(audit_events.c.entity_id==entity_id)
    if outcome:conditions.append(audit_events.c.outcome==outcome)
    with storage.connection() as db:
        all_items=[dict(r) for r in db.sa.execute(select(audit_events).where(*conditions).order_by(audit_events.c.time.desc(),audit_events.c.id.desc())).mappings()]
    from .access import visible
    allowed=[r for r in all_items if visible(storage,r)]
    total=len(allowed);items=allowed[(page-1)*50:page*50]
    for item in items:
        for k in ('before_data','after_data','details'):item[k]=json.loads(item[k]) if item[k] else None
    return {'items':items,'total':total,'page':page,'snapshot_before':before.isoformat()}


@router.get('/admin/request-logs')
def logs(request:Request,page:int=1,before:datetime|None=None):
    storage=admin(request)
    before=snapshot_before(before)
    conditions=[request_logs.c.time<=before.isoformat()]
    with storage.connection() as db:
        total=db.sa.execute(select(func.count()).select_from(request_logs).where(*conditions)).scalar_one()
        items=[dict(r) for r in db.sa.execute(select(request_logs).where(*conditions).order_by(request_logs.c.time.desc(),request_logs.c.id.desc()).offset((max(1,page)-1)*50).limit(50)).mappings()]
    return {'items':items,'total':total,'snapshot_before':before.isoformat()}


@router.get('/admin/users')
def user_list(request:Request):
    storage=read_admin(request)
    with storage.connection() as db:
        last=dict(db.sa.execute(select(audit_events.c.actor_id,func.max(audit_events.c.time)).where(audit_events.c.action=='auth.login').group_by(audit_events.c.actor_id)).all())
        items=[{**public_user(r),'last_sign_in':last.get(r['id'])} for r in db.sa.execute(select(users)).mappings()]
    from .access import current
    scope=current()
    if scope is not None:items=[r for r in items if r['id']==scope['user_id']]
    return {'items':items,'qbo_posting_enabled':False,'customer_assignments_enforce_access':True,'company_assignments_enforce_access':False}


@router.post('/admin/users',status_code=201)
def user_create(request:Request,body:UserCreate):
    from sqlalchemy.exc import IntegrityError
    admin(request)
    try:return create_user(admin(request),body.username,body.display_name,body.password,body.role,request.state.user['username'],email=body.email,team=body.team.model_dump(),must_change_password=body.must_change_password)
    except IntegrityError:raise HTTPException(409,'Username already exists')


class UserDetails(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    display_name:str=Field(min_length=1,max_length=160)
    email:str=Field(default='',max_length=254,pattern=r'^(?:[^\s@]+@[^\s@]+\.[^\s@]+)?$')
    team:TeamDetails
    expected_version:int=Field(ge=1)


@router.post('/admin/users/{identifier}/details')
def user_details(identifier:str,request:Request,body:UserDetails):
    storage=admin(request)
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(users).where(users.c.id==identifier).with_for_update()).mappings().first()
        if not row:raise HTTPException(404,'User not found')
        if row['version']!=body.expected_version:raise HTTPException(409,'Team member changed. Reload before saving.')
        changes={'display_name':body.display_name,'email':body.email,'team_details':validate_team(db,body.team.model_dump(),row['role']),
                 'version':row['version']+1,'updated':now()}
        db.sa.execute(users.update().where(users.c.id==identifier).values(**changes))
        if row['role'] not in ('manager','developer') and set(json.loads(row['team_details'] or '{}').get('customer_ids',[]))!=set(json.loads(changes['team_details']).get('customer_ids',[])):
            db.sa.execute(sessions.update().where(sessions.c.user_id==identifier).values(revoked=True))
        record={**dict(row),**changes};event(db,'user.details_updated','user',identifier,before=public_user(row),after=public_user(record))
    return public_user(record)


class RoleChange(BaseModel):
    notes:str=Field(default='',max_length=5000)
    role:Literal['viewer','reviewer','manager','developer']
    expected_version:int=Field(ge=1)


@router.post('/admin/users/{identifier}/role')
def user_role(identifier:str,request:Request,body:RoleChange):
    storage=admin(request)
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(users).where(users.c.id==identifier).with_for_update()).mappings().first()
        if not row:raise HTTPException(404,'User not found')
        if row['version']!=body.expected_version:raise HTTPException(409,'User changed. Refresh before saving.')
        if row['role'] in ('manager','developer') and row['status']=='active' and body.role not in ('manager','developer'):
            count=db.sa.execute(select(func.count()).select_from(users).where(users.c.role.in_(['manager','developer']),users.c.status=='active')).scalar_one()
            if count<=1:raise HTTPException(409,'At least one active manager is required')
        changes={'role':body.role,'version':row['version']+1,'updated':now()}
        if body.role=='viewer':
            details=json.loads(row['team_details'] or '{}');details.update(posting_mode='none',posting_limit_cents=None)
            changes['team_details']=json.dumps(details)
        db.sa.execute(users.update().where(users.c.id==identifier).values(**changes))
        db.sa.execute(sessions.update().where(sessions.c.user_id==identifier).values(revoked=True))
        record={**dict(row),**changes};event(db,'user.role_changed','user',identifier,before=public_user(row),after=public_user(record),details={'notes':body.notes})
    return public_user(record)


@router.post('/admin/users/{identifier}/status')
def user_status(identifier:str,request:Request,body:StatusChange):
    storage=admin(request)
    if body.status not in ('active','paused'):raise HTTPException(422,'Choose active or paused for a team member')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(users).where(users.c.id==identifier).with_for_update()).mappings().first()
        if not row:raise HTTPException(404,'User not found')
        if row['status']=='archived':raise HTTPException(409,'Restore this archived user before changing access')
        if row['version']!=body.expected_version:raise HTTPException(409,'User changed. Refresh before saving.')
        if identifier==request.state.user['id'] and body.status=='paused':raise HTTPException(409,'You cannot pause your own sign-in')
        if row['role'] in ('manager','developer') and body.status=='paused':
            active=db.sa.execute(select(func.count()).select_from(users).where(users.c.role.in_(['manager','developer']),users.c.status=='active')).scalar_one()
            if active<=1:raise HTTPException(409,'At least one active administrator is required')
        changes={'status':body.status,'version':row['version']+1,'updated':now()}
        db.sa.execute(users.update().where(users.c.id==identifier).values(**changes))
        if body.status=='paused':db.sa.execute(sessions.update().where(sessions.c.user_id==identifier).values(revoked=True))
        record={**dict(row),**changes};event(db,'user.'+body.status,'user',identifier,before=public_user(row),after=public_user(record),details={'reason':body.reason})
    return public_user(record)


class UserPasswordReset(BaseModel):
    model_config=ConfigDict(extra='forbid')
    new_password:str=Field(min_length=12,max_length=200)
    confirm_password:str=Field(min_length=12,max_length=200)
    reason:Annotated[str,StringConstraints(strip_whitespace=True,min_length=3,max_length=5000)]
    expected_version:int=Field(ge=1)


@router.post('/admin/users/{identifier}/password')
def user_password_reset(identifier:str,request:Request,body:UserPasswordReset):
    from .auth import hash_password
    storage=admin(request)
    if identifier==request.state.user['id']:raise HTTPException(409,'Use Change my password to update your own password')
    if body.new_password!=body.confirm_password:raise HTTPException(422,'Password and confirmation do not match')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(users).where(users.c.id==identifier).with_for_update()).mappings().first()
        if not row:raise HTTPException(404,'User not found')
        if row['version']!=body.expected_version:raise HTTPException(409,'User changed. Refresh before saving.')
        if row['status']=='archived':raise HTTPException(409,'Restore this user before resetting their password')
        changes={'password_hash':hash_password(body.new_password),'must_change_password':True,'version':row['version']+1,'updated':now()}
        db.sa.execute(users.update().where(users.c.id==identifier).values(**changes))
        db.sa.execute(sessions.update().where(sessions.c.user_id==identifier).values(revoked=True))
        event(db,'user.password_reset','user',identifier,details={'reason':body.reason,'all_sessions_revoked':True,'password_change_required':True})
    return public_user({**dict(row),**changes})


class UserArchive(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    expected_version:int=Field(ge=1)
    reason:str=Field(min_length=3,max_length=5000)


def archive_user(request,identifier,body,restore=False):
    storage=admin(request)
    if identifier==request.state.user['id']:raise HTTPException(409,'You cannot archive your own sign-in')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(users).where(users.c.id==identifier).with_for_update()).mappings().first()
        if not row:raise HTTPException(404,'User not found')
        if row['version']!=body.expected_version:raise HTTPException(409,'User changed. Refresh before saving.')
        if restore and row['status']!='archived':raise HTTPException(409,'This user is not archived')
        if not restore and row['status']=='archived':raise HTTPException(409,'This user is already archived')
        if not restore and row['role'] in ('manager','developer') and row['status']=='active':
            active=db.sa.execute(select(func.count()).select_from(users).where(users.c.role.in_(['manager','developer']),users.c.status=='active')).scalar_one()
            if active<=1:raise HTTPException(409,'At least one active administrator is required')
        changes={'status':'paused' if restore else 'archived','version':row['version']+1,'updated':now()}
        db.sa.execute(users.update().where(users.c.id==identifier).values(**changes))
        db.sa.execute(sessions.update().where(sessions.c.user_id==identifier).values(revoked=True))
        record={**dict(row),**changes}
        event(db,'user.restored' if restore else 'user.archived','user',identifier,before=public_user(row),after=public_user(record),details={'reason':body.reason})
    return public_user(record)


@router.post('/admin/users/{identifier}/archive')
def user_archive(identifier:str,request:Request,body:UserArchive):return archive_user(request,identifier,body)


@router.post('/admin/users/{identifier}/restore')
def user_restore(identifier:str,request:Request,body:UserArchive):return archive_user(request,identifier,body,restore=True)
