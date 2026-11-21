import json
from typing import Literal
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select
from .database import user_preferences,workspace_preferences,users,companies
from .storage import now
from .audit import event
from .auth import public_user

router=APIRouter(prefix='/api')
DEFAULT_PROFILE={'email':'','timezone':'Asia/Kolkata','date_format':'MM/DD/YYYY','landing_status':'all'}
DEFAULT_ALERTS={'digest':False,'stale':False,'failures':False,'approvals':False,'digest_time':'08:00','stale_days':5}
DEFAULT_POLICY={'review_threshold':95,'intrabank_method':'transfer','intercompany_method':'paired_journal',
                'second_approval':True,'approval_limit_cents':5000000,'block_closed':True,'auto_post':False}


class Profile(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    display_name:str=Field(min_length=1,max_length=160)
    email:str=Field(default='',max_length=254,pattern=r'^(?:[^\s@]+@[^\s@]+\.[^\s@]+)?$')
    timezone:Literal['UTC','America/New_York','America/Chicago','America/Los_Angeles','Asia/Kolkata']='Asia/Kolkata'
    date_format:Literal['MM/DD/YYYY','DD/MM/YYYY','YYYY-MM-DD']='MM/DD/YYYY'
    landing_status:Literal['all','matched','suggested','missing']='all'
    expected_version:int=Field(ge=0)
    expected_user_version:int|None=Field(default=None,ge=1)


class Alerts(BaseModel):
    model_config=ConfigDict(extra='forbid')
    digest:bool=False
    stale:bool=False
    failures:bool=False
    approvals:bool=False
    digest_time:str=Field(default='08:00',pattern=r'^(?:[01]\d|2[0-3]):[0-5]\d$')
    stale_days:int=Field(default=5,ge=1,le=60)
    expected_version:int=Field(ge=0)


class DashboardBenchmarks(BaseModel):
    model_config=ConfigDict(extra='forbid')
    manualSeconds:float|None=Field(default=None,gt=0,le=86400)
    reviewSeconds:float|None=Field(default=None,ge=0,le=86400)
    expected_version:int=Field(ge=0)


class Policy(BaseModel):
    model_config=ConfigDict(extra='forbid')
    review_threshold:int=Field(ge=50,le=100)
    intrabank_method:Literal['transfer','journal']='transfer'
    intercompany_method:Literal['paired_journal']='paired_journal'
    second_approval:bool=True
    approval_limit_cents:int=Field(default=5000000,ge=0,le=100000000000)
    block_closed:Literal[True]=True
    auto_post:Literal[False]=False
    expected_version:int=Field(ge=0)


class Mapping(BaseModel):
    company_a:str
    company_b:str
    account_a:str=Field(default='',max_length=200)
    account_b:str=Field(default='',max_length=200)


class Mappings(BaseModel):
    model_config=ConfigDict(extra='forbid')
    pairs:list[Mapping]=Field(max_length=1000)
    expected_version:int=Field(ge=0)


def require_admin(request):
    if request.state.user['role'] not in ('manager','developer'):raise HTTPException(403,'Administrator access is required')


def read_personal(storage,user):
    with storage.connection() as db:
        row=db.sa.execute(select(user_preferences).where(user_preferences.c.user_id==user['id'])).mappings().first()
        user=db.sa.execute(select(users).where(users.c.id==user['id'])).mappings().one()
    data=json.loads(row['data']) if row else {}
    return {'profile':{**DEFAULT_PROFILE,**data.get('profile',{}),'email':user['email'],'display_name':user['display_name'],'role':user['role'],'user_version':user['version']},
            'alerts':{**DEFAULT_ALERTS,**data.get('alerts',{})},'dashboard_benchmarks':data.get('dashboard_benchmarks',{}),'version':row['version'] if row else 0,'email_delivery_enabled':False}


def save_personal(request,section,values,version,user_version=None):
    storage=request.app.state.storage;user=request.state.user
    if user['role']=='viewer':raise HTTPException(403,'Viewer settings are read-only')
    with storage.connection(immediate=True) as db:
        current=db.sa.execute(select(users).where(users.c.id==user['id']).with_for_update()).mappings().one()
        if user_version is not None and current['version']!=user_version:raise HTTPException(409,'Your profile changed. Reload before saving.')
        row=db.sa.execute(select(user_preferences).where(user_preferences.c.user_id==user['id'])).mappings().first()
        if (row['version'] if row else 0)!=version:raise HTTPException(409,'Settings changed. Reload before saving.')
        data=json.loads(row['data']) if row else {};before=data.get(section)
        data[section]=values
        record={'user_id':user['id'],'data':json.dumps(data),'version':version+1,'updated':now()}
        if row:db.sa.execute(user_preferences.update().where(user_preferences.c.user_id==user['id']).values(**record))
        else:db.sa.execute(user_preferences.insert().values(**record))
        if section=='profile':
            db.sa.execute(users.update().where(users.c.id==user['id']).values(display_name=values['display_name'],email=values['email'],version=current['version']+1,updated=now()))
        event(db,f'settings.{section}.updated','user',user['id'],before=before,after=values)
    updated={**user,**({'display_name':values['display_name']} if section=='profile' else {})}
    return read_personal(storage,updated)


@router.get('/preferences')
def preferences(request:Request):return read_personal(request.app.state.storage,request.state.user)


@router.post('/preferences/profile')
def profile(request:Request,body:Profile):return save_personal(request,'profile',body.model_dump(exclude={'expected_version','expected_user_version'}),body.expected_version,body.expected_user_version)


@router.post('/preferences/alerts')
def alerts(request:Request,body:Alerts):return save_personal(request,'alerts',body.model_dump(exclude={'expected_version'}),body.expected_version)


@router.post('/preferences/dashboard-benchmarks')
def dashboard_benchmarks(request:Request,body:DashboardBenchmarks):return save_personal(request,'dashboard_benchmarks',body.model_dump(exclude={'expected_version'}),body.expected_version)


def workspace(storage,key,default):
    with storage.connection() as db:row=db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key==key)).mappings().first()
    return {'value':json.loads(row['data']) if row else default,'version':row['version'] if row else 0}


def save_workspace(request,key,value,version):
    require_admin(request);storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key==key)).mappings().first()
        if (row['version'] if row else 0)!=version:raise HTTPException(409,'Settings changed. Reload before saving.')
        record={'key':key,'data':json.dumps(value),'version':version+1,'updated':now()}
        if row:db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key==key).values(**record))
        else:db.sa.execute(workspace_preferences.insert().values(**record))
        event(db,'settings.'+key+'.updated','settings',key,before=json.loads(row['data']) if row else None,after=value)
    return {'value':value,'version':version+1}


@router.get('/settings/policy')
def get_policy(request:Request):
    saved=workspace(request.app.state.storage,'posting_policy',DEFAULT_POLICY)
    return {**saved,'value':{**saved['value'],'review_threshold':95},'qbo_connected':False,'date_window_days':2}


@router.post('/settings/policy')
def set_policy(request:Request,body:Policy):
    values=body.model_dump(exclude={'expected_version'})
    values['review_threshold']=95  # Compatibility field; actual acceptance is a fixed evidence policy.
    return save_workspace(request,'posting_policy',values,body.expected_version)


@router.get('/settings/intercompany-accounts')
def get_mappings(request:Request):
    storage=request.app.state.storage
    saved=workspace(storage,'intercompany_accounts',[])
    with storage.connection() as db:
        records=db.sa.execute(select(companies).order_by(companies.c.code)).mappings().all()
    from .access import current
    scope=current()
    if scope is not None:records=[r for r in records if r['id'] in scope['companies']]
    pairs=[]
    for i,a in enumerate(records):
        for b in records[i+1:]:
            if a['customer_id']!=b['customer_id']:continue
            prior=next((p for p in saved['value'] if {p['company_a'],p['company_b']}=={a['id'],b['id']}),None)
            pairs.append({'company_a':a['id'],'company_b':b['id'],'account_a':(prior['account_a'] if prior['company_a']==a['id'] else prior['account_b']) if prior else '',
                          'account_b':(prior['account_b'] if prior['company_a']==a['id'] else prior['account_a']) if prior else ''})
    return {**saved,'value':pairs,'automatically_generated':True}



@router.post('/settings/intercompany-accounts')
def set_mappings(request:Request,body:Mappings):
    require_admin(request)
    with request.app.state.storage.connection() as db:company_customers=dict(db.sa.execute(select(companies.c.id,companies.c.customer_id)).all());ids=set(company_customers)
    seen=set()
    for pair in body.pairs:
        if pair.company_a==pair.company_b or pair.company_a not in ids or pair.company_b not in ids:raise HTTPException(422,'Choose two different registered companies')
        if company_customers[pair.company_a]!=company_customers[pair.company_b]:raise HTTPException(422,'Company relationships must belong to the same customer')
        key=frozenset((pair.company_a,pair.company_b))
        if key in seen:raise HTTPException(422,'Each company pair can be configured only once')
        seen.add(key)
    return save_workspace(request,'intercompany_accounts',[p.model_dump() for p in body.pairs],body.expected_version)
