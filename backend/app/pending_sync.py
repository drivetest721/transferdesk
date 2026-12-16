"""Offline pending-feed bridge. No QBO transport, cookies or accounting writes."""
import csv
import hashlib
import io
import json
import os
import secrets
import uuid
import math
import re
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from fastapi import APIRouter,HTTPException,Request
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator
from sqlalchemy import func, select
from .database import (pending_mappings as mappings,pending_tokens as tokens,pending_batches as batches,
    pending_observations as observations,companies,customers,accounts,workspace_preferences,users,sessions,qbo_connections,runs,imports)
from .auth import COOKIE,public_user
from .audit import event
from .storage import now
from .pending_rules import rule_applied

PREFIX='/api/qbo/pending-observations'
router=APIRouter(prefix=PREFIX)


def processing_setting(storage,company_id):
    from .preferences import workspace
    return workspace(storage,'pending_processing_'+company_id,{'automatic':True})


class ProcessingSettings(BaseModel):
    model_config=ConfigDict(extra='forbid')
    company_id:str
    automatic:bool
    expected_version:int=Field(ge=0)


@router.get('/processing-settings')
def get_processing(request:Request,company_id:str):
    check_company(request.app.state.storage,request.state.user,company_id)
    return processing_setting(request.app.state.storage,company_id)


@router.post('/processing-settings')
def set_processing(request:Request,body:ProcessingSettings):
    check_company(request.app.state.storage,request.state.user,body.company_id)
    from .preferences import save_workspace
    return save_workspace(request,'pending_processing_'+body.company_id,{'automatic':body.automatic},body.expected_version)

MAX_BYTES=4*1024*1024
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)
def origins():
    # Trusted extension origins come only from backend/.env (QBO_PENDING_EXTENSION_ORIGINS).
    return {s.strip() for s in os.environ.get('QBO_PENDING_EXTENSION_ORIGINS','').split(',') if s.strip()}
def extension_origin(request):
    # Chrome host-permission requests can omit Origin on GET. This explicit
    # identifier is an allowlist check, not a replacement for the paired secret.
    return request.headers.get('origin') or request.headers.get('x-transfer-desk-extension')
def utc():return datetime.now(timezone.utc)


class PendingBoundaryMiddleware:
    """Bound before JSON parsing; extension CORS is restricted to bridge routes."""
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or not scope['path'].startswith(PREFIX):return await self.app(scope,receive,send)
        from starlette.responses import JSONResponse,Response
        headers=dict(scope['headers']);origin=headers.get(b'origin',b'').decode()
        if os.environ.get('QBO_PENDING_REQUIRE_HTTPS','').lower()=='true' and scope.get('scheme')!='https':
            return await JSONResponse({'detail':'Pending synchronization requires HTTPS'},403)(scope,receive,send)
        extension=origin.startswith('chrome-extension://')
        if extension and origin not in origins():return await JSONResponse({'detail':'Extension origin is not registered'},403)(scope,receive,send)
        cors={'Access-Control-Allow-Origin':origin,'Vary':'Origin'} if extension else {}
        if extension and scope['method']=='OPTIONS':return await Response(status_code=204,headers={**cors,'Access-Control-Allow-Methods':'GET, POST','Access-Control-Allow-Headers':'Authorization, Content-Type, X-Transfer-Desk-Extension'})(scope,receive,send)
        body=b''
        if scope['method']=='POST':
            try:declared=int(headers.get(b'content-length',b'0'))
            except ValueError:declared=MAX_BYTES+1
            if declared>MAX_BYTES:return await JSONResponse({'detail':'Pending import exceeds 4 MB'},413,headers=cors)(scope,receive,send)
            while True:
                message=await receive()
                if message['type']=='http.disconnect':return
                body+=message.get('body',b'')
                if len(body)>MAX_BYTES:return await JSONResponse({'detail':'Pending import exceeds 4 MB'},413,headers=cors)(scope,receive,send)
                if not message.get('more_body'):break
            delivered=False
            async def buffered():
                nonlocal delivered
                if not delivered:delivered=True;return {'type':'http.request','body':body,'more_body':False}
                return await receive()
        async def outgoing(message):
            if message['type']=='http.response.start' and extension:
                message['headers']=[(k,v) for k,v in message['headers'] if k.lower() not in (b'access-control-allow-origin',b'access-control-allow-credentials')]+[(k.encode(),v.encode()) for k,v in cors.items()]
            await send(message)
        await self.app(scope,buffered if scope['method']=='POST' else receive,outgoing)


def authorized_ids(user):
    if not user:return set()
    if user.get('role') in ('manager','developer'):
        return set(user['_pending_scope']) if user.get('_pending_scope') is not None else None
    from .access import current
    access=current()
    details=json.loads(user.get('team_details') or '{}')
    if access is not None:
        return access['companies'] if details.get('assignment_mode','all')=='all' else access['companies']&set(details.get('company_ids',[]))
    return None if details.get('assignment_mode','all')=='all' else set(details.get('company_ids',[]))


def enforce_pending_scope(batch):
    # Existing CSV access is unchanged; new pending runs must not expose related
    # company observations through the older run/export/review endpoints.
    from .audit import context
    allowed=context.get().get('pending_company_scope')
    if batch.get('source_kind')=='pending_observations' and allowed is not None:
        if any(f['company_id'] not in allowed for f in batch['files']):
            raise HTTPException(403,'Pending run contains a company outside your assigned access')


def check_company(storage,user,company_id):
    allowed=authorized_ids(user)
    scope=user.get('_pending_scope') if user else []
    if not user or allowed is not None and company_id not in allowed or scope is not None and company_id not in scope:
        raise HTTPException(403,'This company is outside your pending-sync access')
    from .qbo_routes import local_company
    return local_company(storage,company_id,active=True)


def visible_companies(db,user):
    """Every company check_company() would allow, read once for a whole request."""
    from .access import current
    allowed=authorized_ids(user);scope=user.get('_pending_scope') if user else [];access=current()
    if not user:return {}
    found={}
    for row in db.sa.execute(select(companies,customers.c.status.label('customer_status')).join(customers,customers.c.id==companies.c.customer_id)).mappings():
        identifier=row['id']
        if allowed is not None and identifier not in allowed or scope is not None and identifier not in scope:continue
        if access is not None and identifier not in access['companies']:continue
        if row['status']!='active' or row['customer_status']!='active':continue
        found[identifier]=dict(row)
    return found


def bridge_user(storage,request):
    """A bridge bearer can authenticate only this narrow route family."""
    if not request.url.path.startswith(PREFIX):return None
    auth=request.headers.get('authorization','')
    if not auth.startswith('Bearer '):return None
    if extension_origin(request) not in origins():raise HTTPException(403,'Register this extension origin first')
    with storage.connection() as db:
        row=db.sa.execute(select(tokens).where(tokens.c.hash==digest(auth[7:]),tokens.c.kind=='access',tokens.c.consumed==False,tokens.c.expires>now())).mappings().first()
        if not row:return None
        from .current_data import RESET_KEY
        from .database import workspace_preferences
        marker=db.sa.execute(select(workspace_preferences.c.data).where(workspace_preferences.c.key==RESET_KEY)).scalar_one_or_none()
        if marker and datetime.fromisoformat(row['created'])<=datetime.fromisoformat(json.loads(marker)['reset_at']):return None
        session=db.sa.execute(select(sessions).where(sessions.c.token_hash==row['session_hash'],sessions.c.revoked==False,sessions.c.expires>now())).mappings().first()
        user=db.sa.execute(select(users).where(users.c.id==row['user_id'],users.c.status=='active')).mappings().first()
        if not session or not user or user['role']=='viewer':return None
        scope=json.loads(row['scope'])
        if not isinstance(scope,dict) or scope.get('origin')!=extension_origin(request) or not isinstance(scope.get('company_ids'),list):return None
        return {**dict(user),'_pending_scope':scope['company_ids']}


def require_current_capture(db,request):
    """Close the reset/authentication race before an extension writes data."""
    auth=request.headers.get('authorization','')
    if not auth.startswith('Bearer '):return
    from .current_data import RESET_KEY
    from .database import workspace_preferences
    row=db.sa.execute(select(tokens.c.created).where(tokens.c.hash==digest(auth[7:]),tokens.c.kind=='access',tokens.c.consumed==False)).scalar_one_or_none()
    marker=db.sa.execute(select(workspace_preferences.c.data).where(workspace_preferences.c.key==RESET_KEY)).scalar_one_or_none()
    if not row or marker and datetime.fromisoformat(row)<=datetime.fromisoformat(json.loads(marker)['reset_at']):
        raise HTTPException(401,'The capture session ended when transaction data was reset. Pair the extension again.')


class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Pair(Strict):
    company_ids:list[str]=Field(min_length=1,max_length=20)
class Exchange(Strict):
    code:str=Field(min_length=32,max_length=100)
class MappingBody(Strict):
    company_id:str=Field(min_length=32,max_length=32)
    bank_account_id:str=Field(min_length=32,max_length=32)
    realm_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,40}$')
    qbo_bank_account_id:str=Field(pattern=r'^[A-Za-z0-9:_-]{1,80}$')
    ownership_confirmed:bool
class PendingRow(Strict):
    source_pending_id:str=Field(min_length=1,max_length=128,pattern=r'^[A-Za-z0-9:_.-]+$')
    olb_txn_id:str=Field(default='',max_length=128)
    olb_account_id:str=Field(default='',max_length=128)
    qbo_bank_account_id:str=Field(default='',max_length=80)
    txn_date:date
    amount:Decimal=Field(max_digits=16,decimal_places=2,allow_inf_nan=False)
    currency:str=Field(default='',pattern=r'^(?:[A-Z]{3})?$')
    orig_description:str=Field(min_length=1,max_length=2000)
    display_description:str=Field(default='',max_length=2000)
    accept_type:str=Field(default='',max_length=40)
    transfer_flag:bool=False
    credit_card_payment:bool=False
    category_id:str=Field(default='',max_length=128)
    rule_id:str=Field(default='',max_length=128)
    rule_name:str=Field(default='',max_length=200)
    category_source:str=Field(default='',max_length=80)
    suggestion_confidence:str=Field(default='',max_length=80)
    txn_post_status:str=Field(default='',max_length=80)
    # QBO sends a list of {key,status,value} checks; older fixtures send text.
    assessment_status:str|list[dict]=Field(default='')
    linked_txns:list[str]=Field(default_factory=list,max_length=50)
    olb_txn_date:str=Field(default='',max_length=80)
    olb_txn_create_date:str=Field(default='',max_length=80)
    open_balance:Decimal|None=Field(default=None,max_digits=16,decimal_places=2,allow_inf_nan=False)
    add_as_qbo_txn:dict=Field(default_factory=dict)
    match_transactions_map:dict=Field(default_factory=dict)
    linked_txn_details:list[dict]=Field(default_factory=list,max_length=50)
    txn_post_status_explanation:str=Field(default='',max_length=2000)
    enrichment_status:str|dict=Field(default='')
    @field_validator('assessment_status','enrichment_status')
    @classmethod
    def bounded_status(cls,value):
        if isinstance(value,str):
            if len(value)>80:raise ValueError('Status text is too long')
            return value
        return check_evidence(value)
    @model_validator(mode='after')
    def original_date_agrees(self):
        if self.olb_txn_date and re.match(r'^\d{4}-\d{2}-\d{2}',self.olb_txn_date):
            if self.olb_txn_date[:10]!=self.txn_date.isoformat():raise ValueError('Normalized date differs from the original bank transaction date')
        return self
    @field_validator('add_as_qbo_txn','match_transactions_map','linked_txn_details')
    @classmethod
    def safe_structured_evidence(cls,value):return check_evidence(value)
    @field_validator('linked_txns')
    @classmethod
    def linked_lengths(cls,value):
        if any(len(v)>128 for v in value):raise ValueError('Linked identifier exceeds 128 characters')
        return value
    @field_validator('amount')
    @classmethod
    def nonzero(cls,value):
        if not value:raise ValueError('A pending bank movement must have a nonzero signed amount')
        return value


def check_evidence(value):
        def check(item,depth=0):
            if depth>8:raise ValueError('Structured evidence is too deeply nested')
            if isinstance(item,dict):
                if len(item)>100:raise ValueError('Too many evidence fields')
                for key,child in item.items():
                    if re.search(r'cookie|authorization|csrf|password|secret|access.?token|refresh.?token|api.?key|__proto__|constructor',key,re.I):raise ValueError('Authentication fields are forbidden')
                    check(child,depth+1)
            elif isinstance(item,list):
                if len(item)>50:raise ValueError('Too many evidence items')
                for child in item:check(child,depth+1)
            elif isinstance(item,str) and len(item)>2000:raise ValueError('Evidence text is too long')
            elif isinstance(item,float) and not math.isfinite(item):raise ValueError('Nonfinite evidence value')
        check(value)
        if len(encoded(value))>20000:raise ValueError('Structured evidence exceeds its size limit')
        return value


class ImportBody(Strict):
    pending_view_confirmed:bool=False
    batch_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')
    captured_at:datetime
    capture_method:str=Field(pattern=r'^(USER_SUPPLIED_QBO_JSON|MOCK_BROWSER|PASSIVE_QBO_BROWSER)$')
    company_id:str=Field(min_length=32,max_length=32)
    realm_id:str=Field(pattern=r'^[A-Za-z0-9_-]{1,40}$')
    qbo_bank_account_id:str=Field(pattern=r'^[A-Za-z0-9:_-]{1,80}$')
    source_file_digest:str=Field(pattern=r'^[a-f0-9]{64}$')
    declared_total:int|None=Field(default=None,ge=0,le=1000000)
    observed_item_count:int=Field(ge=0,le=2000)
    page_start:int=Field(default=0,ge=0)
    has_more:bool=False
    pagination_gaps:bool=False
    rows:list[PendingRow]=Field(max_length=2000)
    @field_validator('captured_at')
    @classmethod
    def capture_time(cls,value):
        if value.tzinfo is None or value>utc()+timedelta(minutes=5):raise ValueError('Use a timezone-qualified capture timestamp, not a future time')
        return value.astimezone(timezone.utc)


def passive_policy(storage,user):
    """Which (realm, QBO bank) pairs this user may capture passively.

    Scope comes from configured mappings, never from a single hard-coded bank:
    every mapped, active, ownership-verified bank of a company the user can
    access, whose customer has pending_capture enabled in the customer
    configuration file. Without a configuration file, QBO_PENDING_PASSIVE_ENABLED
    enables capture for all mapped banks.
    """
    from .customer_config import ConfigError,capture_customers
    policy={'enabled':False,'ready':False,'scopes':[],'reason':'Passive response capture is disabled in the customer configuration.'}
    try:allowed=capture_customers(storage)
    except ConfigError as exc:return {**policy,'reason':str(exc)}
    if allowed is None:
        if os.environ.get('QBO_PENDING_PASSIVE_ENABLED','').lower()!='true':return policy
    elif not allowed:return policy
    policy['enabled']=True
    scopes={}
    with storage.connection() as db:
        rows=list(db.sa.execute(select(mappings).order_by(mappings.c.realm_id,mappings.c.qbo_bank_account_id)).mappings())
        available=visible_companies(db,user)
        banks={r['id']:r for r in db.sa.execute(select(accounts).where(accounts.c.id.in_([m['bank_account_id'] for m in rows]))).mappings()} if rows else {}
    for m in rows:
        co=available.get(m['company_id'])
        if not co:continue
        if allowed is not None and co.get('customer_id') not in allowed:continue
        account=banks.get(m['bank_account_id'])
        if not account or account['status']!='active' or not account['ownership_verified']:continue
        scope=scopes.setdefault(m['realm_id'],{'realm_id':m['realm_id'],'company_id':co['id'],'company':co['code'],'customer_id':co.get('customer_id'),'banks':[]})
        scope['banks'].append({'qbo_bank_account_id':m['qbo_bank_account_id'],'bank_account_id':account['id'],'account':account['last_four'],'bank':account['name'],'currency':account['currency'] or ''})
    policy['scopes']=list(scopes.values())
    policy['ready']=bool(policy['scopes'])
    banks=sum(len(v['banks']) for v in policy['scopes'])
    policy['reason']=(f'Passive capture ready for {len(policy["scopes"])} compan{"y" if len(policy["scopes"])==1 else "ies"} and {banks} bank{"" if banks==1 else "s"}. Start it in the extension on the QBO Banking tab.'
        if policy['ready'] else 'No mapped, ownership-verified bank is available for passive capture in your access.')
    return policy


def passive_allowed(policy,company_id,realm,bank=None):
    for scope in policy['scopes']:
        if scope['realm_id']==realm and scope['company_id']==company_id:
            return bank is None or any(b['qbo_bank_account_id']==bank for b in scope['banks'])
    return False


@router.get('/capture-context')
def capture_context(request:Request):
    """Small extension setup response; avoids rebuilding capture/run history."""
    storage=request.app.state.storage;user=request.state.user
    from .current_data import reset_cutoff
    policy=passive_policy(storage,user)
    items=[]
    for scope in policy['scopes']:
        for bank in scope['banks']:
            items.append({'company_id':scope['company_id'],'customer_id':scope['customer_id'],
                'company':scope['company'],'realm_id':scope['realm_id'],
                'qbo_bank_account_id':bank['qbo_bank_account_id'],'bank':bank['bank'],
                'currency':bank['currency']})
    return {'items':items,'passive_capture':policy,'data_reset_at':reset_cutoff(storage),
        'mock_browser_enabled':os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()=='true'}


def mapping_for(storage,user,company_id,realm,bank):
    check_company(storage,user,company_id)
    with storage.connection() as db:
        m=db.sa.execute(select(mappings).where(mappings.c.company_id==company_id,mappings.c.realm_id==realm,mappings.c.qbo_bank_account_id==bank)).mappings().first()
        a=db.sa.execute(select(accounts).where(accounts.c.id==m['bank_account_id'])).mappings().first() if m else None
    if not m or m['realm_id']!=realm or m['qbo_bank_account_id']!=bank or not a or a['status']!='active' or a['company_id']!=company_id or a['account_type']!='Bank':
        raise HTTPException(403,'A Manager must explicitly map this realm and bank to an active local bank')
    return dict(m),dict(a)


@router.post('/pair')
def pair(request:Request,body:Pair):
    if request.state.user.get('_pending_scope') is not None:
        raise HTTPException(403,'Pair from the signed-in application, not an extension token')
    storage=request.app.state.storage
    for identifier in body.company_ids:check_company(storage,request.state.user,identifier)
    code=secrets.token_urlsafe(32)
    session_hash=digest(request.cookies.get(COOKIE,''))
    with storage.connection() as db:
        db.sa.execute(tokens.insert().values(hash=digest(code),kind='pair',user_id=request.state.user['id'],session_hash=session_hash,scope=encoded(sorted(set(body.company_ids))),consumed=False,created=now(),expires=(utc()+timedelta(minutes=5)).isoformat()))
        event(db,'pending_bridge.pair_created','user',request.state.user['id'],details={'company_ids':body.company_ids})
    return {'pairing_code':code,'expires_in_seconds':300,'scope':body.company_ids}


@router.post('/exchange')
def exchange(request:Request,body:Exchange):
    if extension_origin(request) not in origins():raise HTTPException(403,'Register the unpacked extension origin on the backend first')
    storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(tokens).where(tokens.c.hash==digest(body.code),tokens.c.kind=='pair',tokens.c.consumed==False,tokens.c.expires>now()).with_for_update()).mappings().first()
        if not row:raise HTTPException(401,'Pairing code expired or was already used')
        session=db.sa.execute(select(sessions).where(sessions.c.token_hash==row['session_hash'],sessions.c.revoked==False,sessions.c.expires>now())).mappings().first()
        user=db.sa.execute(select(users).where(users.c.id==row['user_id'],users.c.status=='active')).mappings().first()
        if not session or not user or user['role']=='viewer':raise HTTPException(401,'Sign in again before pairing')
        token=secrets.token_urlsafe(40)
        db.sa.execute(tokens.update().where(tokens.c.hash==row['hash']).values(consumed=True))
        expiry=min(datetime.fromisoformat(session['expires']),utc()+timedelta(minutes=30)).isoformat()
        db.sa.execute(tokens.insert().values(hash=digest(token),kind='access',user_id=user['id'],session_hash=row['session_hash'],scope=encoded({'company_ids':json.loads(row['scope']),'origin':extension_origin(request)}),consumed=False,created=now(),expires=expiry))
        event(db,'pending_bridge.paired','user',user['id'])
    return {'access_token':token,'expires_at':expiry,'user':{k:user[k] for k in ('display_name','role')}}


@router.post('/mapping')
def save_mapping(request:Request,body:MappingBody):
    user=request.state.user
    if user['role'] not in ('manager','developer') or user.get('_pending_scope') is not None:raise HTTPException(403,'A signed-in Manager must map pending sources')
    storage=request.app.state.storage;co=check_company(storage,user,body.company_id)
    if not body.ownership_confirmed:raise HTTPException(422,'Confirm the realm and bank ownership')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        bank=db.sa.execute(select(accounts).where(accounts.c.id==body.bank_account_id)).mappings().first()
        if not bank or bank['company_id']!=co['id'] or bank['account_type']!='Bank' or bank['status']!='active':raise HTTPException(422,'Choose an active bank belonging to this company')
        connection=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==co['id'])).mappings().first()
        configured=json.loads(co.get('details') or '{}').get('qbo_realm_id')
        if configured and configured!=body.realm_id or connection and connection['realm_id']!=body.realm_id:raise HTTPException(409,'Realm conflicts with this company configuration')
        existing=list(db.sa.execute(select(mappings)).mappings())
        for m in existing:
            if m['realm_id']==body.realm_id and m['company_id']!=co['id'] or m['company_id']==co['id'] and m['realm_id']!=body.realm_id:raise HTTPException(409,'A realm must identify exactly one local company')
            if m['bank_account_id']==bank['id'] or (m['realm_id'],m['qbo_bank_account_id'])==(body.realm_id,body.qbo_bank_account_id):
                if (m['company_id'],m['bank_account_id'],m['realm_id'],m['qbo_bank_account_id'])==(body.company_id,body.bank_account_id,body.realm_id,body.qbo_bank_account_id):
                    from .customer_config import ConfigError,save_browser_mapping
                    try:save_browser_mapping(db,co,bank,body.realm_id,body.qbo_bank_account_id)
                    except ConfigError as exc:raise HTTPException(409,str(exc)) from exc
                    return dict(m)
                raise HTTPException(409,'This bank identity is already mapped; existing provenance cannot be silently reassigned')
        from .customer_config import ConfigError,save_browser_mapping
        try:save_browser_mapping(db,co,bank,body.realm_id,body.qbo_bank_account_id)
        except ConfigError as exc:raise HTTPException(409,str(exc)) from exc
        value={'id':uuid.uuid4().hex,**body.model_dump(exclude={'ownership_confirmed'}),'created':now()}
        db.sa.execute(mappings.insert().values(**value));event(db,'pending_bridge.bank_mapped','bank_account',bank['id'],after=value)
    return value


@router.post('/disconnect')
def disconnect(request:Request):
    token=request.headers.get('authorization','')
    if not token.startswith('Bearer '):raise HTTPException(422,'Disconnect this extension using its paired credential')
    with request.app.state.storage.connection() as db:
        db.sa.execute(tokens.update().where(tokens.c.hash==digest(token[7:])).values(consumed=True))
        event(db,'pending_bridge.disconnected','user',request.state.user['id'])
    return {'disconnected':True}


def coverage(body):
    complete=(body.declared_total is not None and body.observed_item_count==len(body.rows)==body.declared_total and body.page_start==0 and not body.has_more and not body.pagination_gaps)
    return complete, 'Declared coverage supplied; user-provided evidence, not independently verified QBO completeness.' if complete else 'Partial or unknown coverage: declared total, observed rows or pagination do not establish a complete snapshot.'


@router.post('/import')
def import_pending(request:Request,body:ImportBody):
    storage=request.app.state.storage;user=request.state.user
    if body.capture_method=='MOCK_BROWSER' and os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()!='true':
        raise HTTPException(403,'Mock browser synchronization is disabled on this backend')
    if body.capture_method=='PASSIVE_QBO_BROWSER':
        policy=passive_policy(storage,user)
        if not body.pending_view_confirmed or not passive_allowed(policy,body.company_id,body.realm_id,body.qbo_bank_account_id):raise HTTPException(403,'Passive response capture is not enabled for this company and bank.')
    m,bank=mapping_for(storage,user,body.company_id,body.realm_id,body.qbo_bank_account_id)
    if body.observed_item_count!=len(body.rows):raise HTTPException(422,'Observed item count must equal supplied rows')
    if len({r.source_pending_id for r in body.rows})!=len(body.rows):raise HTTPException(422,'Repeated source IDs in one batch are ambiguous; supply each observed ID once')
    if body.declared_total is not None and len(body.rows)>body.declared_total:raise HTTPException(422,'Supplied rows exceed the declared total')
    if bank['currency'] and any(r.currency and r.currency!=bank['currency'] for r in body.rows):raise HTTPException(422,'Observed currency conflicts with the registered bank')
    for row in body.rows:
        if row.qbo_bank_account_id and row.qbo_bank_account_id!=body.qbo_bank_account_id:raise HTTPException(422,'An observed row names a different bank account')
    data=body.model_dump(mode='json')
    if body.capture_method!='PASSIVE_QBO_BROWSER':data.pop('pending_view_confirmed',None)
    payload_hash=digest(encoded(data));complete,reason=coverage(body)
    counts=dict(inserted=0,unchanged=0,updated=0,rejected=0,ambiguous=0)
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        require_current_capture(db,request)
        old=db.sa.execute(select(batches).where(batches.c.id==body.batch_id)).mappings().first()
        if old:
            same=old['payload_hash']==payload_hash
            if not same:
                try:
                    previous=json.loads(old['data']);previous.pop('result',None)
                    normalized=ImportBody.model_validate(previous).model_dump(mode='json')
                    if normalized['capture_method']!='PASSIVE_QBO_BROWSER':normalized.pop('pending_view_confirmed',None)
                    same=digest(encoded(normalized))==payload_hash
                except ValueError:pass
            if old['mapping_id']!=m['id'] or not same:raise HTTPException(409,'Batch ID already identifies different source content')
            return {**json.loads(old['data'])['result'],'inserted':0,'updated':0,'unchanged':len(body.rows),'retry':True}
        for row in body.rows:
            value=row.model_dump(mode='json');identity=digest(encoded([body.realm_id,body.qbo_bank_account_id,row.source_pending_id]));row_hash=digest(encoded(value))
            previous=db.sa.execute(select(observations).where(observations.c.id==identity)).mappings().first()
            stored={**value,'realm_id':body.realm_id,'qbo_bank_account_id':body.qbo_bank_account_id,'capture_method':body.capture_method,'captured_at':body.captured_at.isoformat(),'batch_id':body.batch_id,'source_file_digest':body.source_file_digest,'source_kind':'pending_bank_feed_observation','book_status':'unknown','posting_instruction':False}
            if previous and max(datetime.fromisoformat(json.loads(previous['data'])['captured_at']),datetime.fromisoformat(previous['last_seen_at']))>body.captured_at:
                counts['rejected']+=1;continue
            if previous:
                changed=previous['observation_hash']!=row_hash;counts['updated' if changed else 'unchanged']+=1
                updates={'last_seen_at':body.captured_at.isoformat()}
                if changed:updates.update(observation_hash=row_hash,data=encoded(stored))
                db.sa.execute(observations.update().where(observations.c.id==identity).values(**updates))
                if changed:event(db,'pending_observation.changed','pending_observation',identity,before=json.loads(previous['data']),after=stored)
            else:
                counts['inserted']+=1
                db.sa.execute(observations.insert().values(id=identity,mapping_id=m['id'],source_pending_id=row.source_pending_id,observation_hash=row_hash,data=encoded(stored),first_seen_at=now(),last_seen_at=body.captured_at.isoformat()))
        previous_run=None
        if not counts['inserted'] and not counts['updated'] and not counts['rejected']:
            from .run_facts import capture_facts,linked_runs
            saved_ids=list(db.sa.execute(select(batches.c.id).where(batches.c.mapping_id==m['id']).order_by(batches.c.created.desc())).scalars())
            links=linked_runs(db,saved_ids);signature=capture_signature(data['rows'],body.capture_method)
            for saved_id in saved_ids:
                if links.get(saved_id) and capture_facts(storage,db,saved_id)['signature']==signature:
                    previous_run=links[saved_id];break
        result={**counts,'batch_id':body.batch_id,'complete':complete and not counts['rejected'],'reason':reason if not counts['rejected'] else 'Older observations were rejected; this batch is not complete.','observed':len(body.rows),'declared':body.declared_total,'match_run_id':previous_run,
                'no_new_transactions':not counts['inserted'] and not counts['updated'] and not counts['rejected'],
                'message':'No new transactions or changes. Existing transactions and reviews were retained.' if not counts['inserted'] and not counts['updated'] and not counts['rejected'] else 'New or changed observations saved; existing completed runs and reviews are retained.'}
        db.sa.execute(batches.insert().values(id=body.batch_id,mapping_id=m['id'],payload_hash=payload_hash,data=encoded({**data,'result':result}),created=now(),captured_at=body.captured_at.astimezone(timezone.utc).isoformat()))
        event(db,'pending_observations.imported','pending_batch',body.batch_id,details={**result,'company_id':body.company_id,'capture_method':body.capture_method})
    if body.capture_method=='PASSIVE_QBO_BROWSER' and result['complete'] and result['observed']:
        if processing_setting(storage,body.company_id)['value']['automatic']:
            try:
                queued=match_pending(request,MatchBody(company_id=body.company_id,automatic=True,capture_method='PASSIVE_QBO_BROWSER'))
                result['auto_processing']={'status':'skipped' if queued.get('skipped') else 'reused' if queued.get('reused') else 'queued',
                    'run_id':queued.get('run_id')}
            except HTTPException as exc:
                result['auto_processing']={'status':'error','reason':str(exc.detail)}
    return result


def latest_capture_id(db,mapping_id):
    # IDs come from the capture index; sorting never touches the row payloads.
    return db.sa.execute(select(batches.c.id).where(batches.c.mapping_id==mapping_id)
        .order_by(batches.c.captured_at.desc(),batches.c.created.desc(),batches.c.id.desc()).limit(1)).scalar_one_or_none()


def latest_capture(db,mapping_id):
    identifier=latest_capture_id(db,mapping_id)
    return json.loads(db.sa.execute(select(batches.c.data).where(batches.c.id==identifier)).scalar_one()) if identifier else None


SOURCES={'PASSIVE_QBO_BROWSER':'AV extension','MOCK_BROWSER':'Mock browser observations'}


def capture_item(m,co,bank,facts,link,retained,setting):
    result=facts['result'] if facts else {}
    changed=bool(result.get('inserted') or result.get('updated') or result.get('rejected'))
    seen=facts['rows_seen'] if facts else 0
    return {**dict(m),'customer_id':co['customer_id'],'company':co['code'],'bank':bank['name'],'currency':bank['currency'] or '','account':bank['last_four'],
        'source':SOURCES.get(facts['capture_method'],'User-supplied pending JSON') if facts else 'Not captured yet',
        'capture_method':facts['capture_method'] if facts else None,'as_of':facts['captured_at'] if facts else None,
        'observed':facts['observed'] if facts else None,'declared':facts['declared'] if facts else None,
        'complete':result['complete'] if facts else None,'coverage':result['reason'] if facts else 'Unknown / Not synced',
        'stale':bool(facts and datetime.fromisoformat(facts['captured_at'])<utc()-timedelta(hours=24)),
        'retained_observations':retained,'accept_types':facts['accept_types'] if facts else {},'rows':[],
        'error_count':result['rejected'] if facts else None,'match_run_id':link,
        'rules_applied':facts['rules_applied'] if facts else 0,'without_rules':seen-facts['rules_applied'] if facts else 0,
        'processing':setting,'daily_counts':facts['daily_counts'] if facts else {},
        'inserted':result.get('inserted',0),'updated':result.get('updated',0),'unchanged':result.get('unchanged',0),
        'no_new_transactions':bool(facts and result['complete'] and seen and not changed),
        'unchanged_only':bool(facts and seen and not changed)}


def processing_state(storage,db,item,items,recent):
    """Newest run whose saved bank snapshots equal the current captures."""
    from .run_facts import run_facts,run_rows
    for run in recent:
        facts=run_facts(storage,db,[run['id']]).get(run['id'])
        if not facts:continue
        snapshot=facts['sources'];files=snapshot['files']
        if snapshot['source_kind']!='pending_observations' or snapshot['focus_company']!=item['company']:continue
        methods=set().union(*(f['methods'] for f in files)) if files else set()
        if len(methods)!=1:continue
        method=next(iter(methods));file_banks={f['bank_account_id'] for f in files}
        # A bank already in the saved run stays comparable after 24 hours: age
        # blocks new matching, but must not hide an unchanged completed result.
        expected={i['bank_account_id']:i for i in items
            if i['customer_id']==item['customer_id'] and i['capture_method']==method and i['observed']
            and (i['bank_account_id'] in file_banks or i['complete'] and not i['stale'])}
        if set(expected)!=file_banks:continue
        if not all(expected[f['bank_account_id']]['_versions']==(f['company_version'],f['account_version'])
                and same_capture(expected[f['bank_account_id']],f,method,lambda:run_rows(storage,db,run['id'],f['bank_account_id'])) for f in files):continue
        # Historical pre-bypass runs must not disable new processing.
        if run['status']=='completed' and not rules_recorded(storage,db,run['id']):continue
        state={'status':run['status'],'run_id':run['id']}
        if run['status']=='failed':state['error']=run['error']
        return state
    return {'status':'not_processed','run_id':None}


def rules_recorded(storage,db,run_id):
    from .run_facts import cache
    store=cache(storage,'rules_recorded',1000);value=store.get(run_id)
    if value is None:
        value=store.put(run_id,db.sa.execute(select(func.json_extract(runs.c.result_data,'$.summary.rules_applied')).where(runs.c.id==run_id)).scalar_one() is not None)
    return value


def capture_status(storage,user,customer_id=''):
    """Current capture per bank and the matching state per company.

    Uses one connection for the whole read. Opening a second connection while
    holding the first can exhaust the pool and stall every other request.
    """
    from .current_data import reset_cutoff
    from .run_facts import capture_facts,linked_runs
    cutoff=reset_cutoff(storage);items=[]
    with storage.connection() as db:
        available=visible_companies(db,user)
        rows=[m for m in db.sa.execute(select(mappings)).mappings() if m['company_id'] in available and (not customer_id or available[m['company_id']]['customer_id']==customer_id)]
        if not rows:return {'items':[],'processing_states':{},'data_reset_at':cutoff}
        banks={r['id']:r for r in db.sa.execute(select(accounts).where(accounts.c.id.in_([m['bank_account_id'] for m in rows]))).mappings()}
        rows=[m for m in rows if m['bank_account_id'] in banks and banks[m['bank_account_id']]['status']=='active']
        retained=dict(db.sa.execute(select(observations.c.mapping_id,func.count()).where(observations.c.mapping_id.in_([m['id'] for m in rows])).group_by(observations.c.mapping_id)).all()) if rows else {}
        saved={r['key']:{'value':json.loads(r['data']),'version':r['version']} for r in db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key.in_(['pending_processing_'+m['company_id'] for m in rows]))).mappings()} if rows else {}
        latest={m['id']:latest_capture_id(db,m['id']) for m in rows};links=linked_runs(db,[v for v in latest.values() if v])
        for m in rows:
            co=available[m['company_id']];bank=banks[m['bank_account_id']];batch_id=latest[m['id']]
            facts=capture_facts(storage,db,batch_id) if batch_id else None
            item=capture_item(m,co,bank,facts,links.get(batch_id),retained.get(m['id'],0),saved.get('pending_processing_'+co['id'],{'value':{'automatic':True},'version':0}))
            item.update(_batch_id=batch_id,_signature=facts['signature'] if facts else None,
                _row_signatures=facts['row_signatures'] if facts else {},_versions=(co['version'],bank['version']))
            items.append(item)
        recent=[dict(r) for r in db.sa.execute(select(runs.c.id,runs.c.status,runs.c.error).where(runs.c.status.in_(['queued','running','completed','failed']),runs.c.source_system!='FILE_UPLOAD',runs.c.created>=cutoff).order_by(runs.c.created.desc())).mappings()] if items else []
        processing={}
        for item in items:
            if item['company_id'] not in processing:processing[item['company_id']]=processing_state(storage,db,item,items,recent)
    return {'items':items,'processing_states':processing,'data_reset_at':cutoff}


@router.get('/status')
def status(request:Request,company_id:str|None=None,accept_type:str='',customer_id:str='',include_rows:bool=True):
    storage=request.app.state.storage;user=request.state.user
    if company_id:check_company(storage,user,company_id)
    if customer_id:
        from .access import customer
        customer(customer_id)
    state=capture_status(storage,user,customer_id)
    # Matching state depends on all of a customer's banks, so a company filter
    # is applied only after that state has been worked out.
    if company_id:
        state['items']=[i for i in state['items'] if i['company_id']==company_id]
        state['processing_states']={k:v for k,v in state['processing_states'].items() if k==company_id}
    wanted=[i['_batch_id'] for i in state['items'] if i['_batch_id']] if include_rows else []
    if wanted:
        with storage.connection() as db:payloads={key:json.loads(data)['rows'] for key,data in db.sa.execute(select(batches.c.id,batches.c.data).where(batches.c.id.in_(wanted)))}
        for item in state['items']:
            item['rows']=[r for r in payloads.get(item['_batch_id'],[]) if not accept_type or r['accept_type']==accept_type][:100]
    items=[{k:v for k,v in item.items() if not k.startswith('_')} for item in state['items']]
    passive=passive_policy(storage,user)
    return {'user':{k:user[k] for k in ('display_name','role')},**state,'items':items,'passive_capture':passive,'live_capture_enabled':passive['ready'],'mock_browser_enabled':os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()=='true','qbo_write_back':False}


def capture_signature(rows,method):
    # Compare business content, never batch IDs or capture timestamps. Include
    # changed rule/category evidence and distinct equal-amount source identities.
    # Ingestion fills an omitted row-level bank ID from its verified envelope;
    # bank ownership is already compared using the mapped bank key above.
    normalized=[{k:r[k] for k in PendingRow.model_fields if k in r and k!='qbo_bank_account_id'} for r in rows]
    return digest(encoded([method,sorted(normalized,key=lambda r:r['source_pending_id'])]))


def row_signatures(rows,method=None):
    return {r['source_pending_id']:capture_signature([r],method or r.get('capture_method')) for r in rows}


def same_capture(item,file,method,saved_rows):
    if item['_signature']==file['signature']:return True
    if item['complete'] or item['inserted'] or item['updated'] or item['error_count'] or item['capture_method']!=method:return False
    # An unchanged first page must not replace an existing complete result.
    current=item['_row_signatures']
    if not current:return False
    previous=saved_rows()
    return all(previous.get(key)==value for key,value in current.items())


class MatchBody(Strict):
    company_id:str
    automatic:bool=False
    capture_method:str|None=Field(default=None,pattern=r'^(USER_SUPPLIED_QBO_JSON|MOCK_BROWSER|PASSIVE_QBO_BROWSER)$')


def link_run(db,files,run_id):
    for batch_id in {r['batch_id'] for f in files for r in f['pending_rows']}:
        stored=db.sa.execute(select(batches).where(batches.c.id==batch_id)).mappings().one()
        data=json.loads(stored['data']);data['result']['match_run_id']=run_id
        db.sa.execute(batches.update().where(batches.c.id==batch_id).values(data=encoded(data)))


@router.post('/match')
def match_pending(request:Request,body:MatchBody):
    """Materialize only pending observations to the existing raw-file contract."""
    storage=request.app.state.storage;user=request.state.user
    if body.capture_method=='MOCK_BROWSER' and os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()!='true':
        raise HTTPException(409,'Mock browser matching is disabled on this backend')
    if body.capture_method=='PASSIVE_QBO_BROWSER':
        policy=passive_policy(storage,user)
        if not any(scope['company_id']==body.company_id for scope in policy['scopes']):raise HTTPException(403,'Passive matching scope is unavailable.')
    focus=check_company(storage,user,body.company_id)
    if body.automatic and not processing_setting(storage,body.company_id)['value']['automatic']:
        return {'run_id':None,'skipped':True,'reason':'Automatic processing is disabled for this company.'}
    existing=capture_status(storage,user,focus['customer_id'])['processing_states'].get(body.company_id,{})
    if existing.get('run_id') and existing.get('status')!='failed':
        with storage.connection() as db:
            from .run_facts import run_facts
            files=run_facts(storage,db,[existing['run_id']])[existing['run_id']]['sources']['files']
        if not body.capture_method or all(f['methods']<={body.capture_method} for f in files):
            return {'run_id':existing['run_id'],'reused':True}
    from .registry import list_registry
    from .company_periods import ensure_period_access
    registry=list_registry(storage)
    eligible={c['id']:c for c in registry['companies'] if c['customer_id']==focus['customer_id'] and c['status']=='active' and c['customer_active']}
    eligible={key:co for key,co in eligible.items() if (authorized_ids(user) is None or key in authorized_ids(user)) and (user.get('_pending_scope') is None or key in user['_pending_scope'])}
    registry={**registry,'companies':list(eligible.values()),'accounts':[a for a in registry['accounts'] if a['company_id'] in eligible]}
    files=[];all_rows=[]
    passive=passive_policy(storage,user)  # Read before holding a connection below.
    with storage.connection() as db:
        for m in db.sa.execute(select(mappings).order_by(mappings.c.id)).mappings():
            if m['company_id'] not in eligible:continue
            bank=next((a for a in registry['accounts'] if a['id']==m['bank_account_id'] and a['effective_active']),None)
            if not bank:continue
            latest=latest_capture(db,m['id'])
            if not latest or datetime.fromisoformat(latest['captured_at'])<utc()-timedelta(hours=24):continue
            if latest.get('capture_method')=='MOCK_BROWSER' and os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()!='true':continue
            if latest.get('capture_method')=='PASSIVE_QBO_BROWSER':
                if not passive_allowed(passive,m['company_id'],m['realm_id'],m['qbo_bank_account_id']):continue
            if body.capture_method and latest.get('capture_method')!=body.capture_method:continue
            if body.automatic and not latest['result']['complete']:continue
            latest_ids={r['source_pending_id'] for r in latest['rows']}
            rows=[]
            for record in db.sa.execute(select(observations).where(observations.c.mapping_id==m['id']).order_by(observations.c.source_pending_id)).mappings():
                row=json.loads(record['data'])
                if row['source_pending_id'] not in latest_ids:continue
                if datetime.fromisoformat(record['last_seen_at'])<utc()-timedelta(hours=24):continue
                # Current capture provenance can change without replacing the
                # retained business observation or its immutable prior snapshots.
                row={**row,'capture_method':latest['capture_method'],'captured_at':latest['captured_at'],'batch_id':latest['batch_id'],'source_file_digest':latest['source_file_digest']}
                rows.append(row)
            if not rows:continue
            co=eligible[m['company_id']]
            # Currency must not be collapsed across rows: the current engine has
            # file-level metadata, so refuse mixed known currencies for one bank.
            currencies={r['currency'] for r in rows}
            if len(currencies)>1:raise HTTPException(409,'Mixed currencies in a pending bank; resolve before matching')
            currency=next(iter(currencies),'')
            all_rows.extend((co['code'],r['txn_date']) for r in rows)
            output=io.StringIO(newline='');writer=csv.writer(output);writer.writerow(['Date','Description','Amount','Currency'])
            writer.writerows((r['txn_date'],r['orig_description'],r['amount'],r['currency']) for r in rows)
            content=output.getvalue().encode('utf-8')
            files.append({'company':co['code'],'company_id':co['id'],'company_version':co['version'],'bank_account_id':bank['id'],'account_version':bank['version'],'account':bank['last_four'],'account_type':'Bank','currency':currency,'ownership_verified':bank['ownership_verified'],'role':'raw','filename':f"Pending_{co['code']}_{bank['last_four']}.csv",'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest(),'pending_rows':rows,'_content':content})
    if not any(f['company_id']==focus['id'] for f in files):raise HTTPException(409,'No recent pending observations for this company; import a current fixture first')
    try:ensure_period_access(storage,[co for co,_ in all_rows],all_rows)
    except ValueError as exc:raise HTTPException(409,str(exc))
    from .current_data import reset_cutoff
    cutoff=reset_cutoff(storage)
    fingerprint=digest(encoded(['rule-bypass-v1',focus['id'],[(f['company_id'],f['bank_account_id'],f['company_version'],f['account_version'],f['sha256'],[(r['source_pending_id'],digest(encoded({k:v for k,v in r.items() if k not in ('captured_at','batch_id','source_file_digest')}))) for r in f['pending_rows']]) for f in files]]))
    # Serialize materialization, preventing concurrent duplicate run/review sets.
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        require_current_capture(db,request)
        from .run_facts import run_facts
        for run_id in list(db.sa.execute(select(runs.c.id).where(runs.c.status.in_(['queued','running','completed']),runs.c.created>=cutoff)).scalars()):
            if run_facts(storage,db,[run_id]).get(run_id,{}).get('pending_fingerprint')==fingerprint:
                link_run(db,files,run_id)
                return {'run_id':run_id,'reused':True}
        identifier=uuid.uuid4().hex;folder=storage.root/'imports'/identifier;folder.mkdir(parents=True)
        for f in files:
            path=folder/f['filename'];path.write_bytes(f.pop('_content'));f['path']=str(path)
        batch={'id':identifier,'created':now(),'focus_company':focus['code'],'files':files,'registry_enforced':True,'registry_snapshot':registry,'status':'validated','errors':[],'source_kind':'pending_observations','source':'Pending bank-feed observations; source mode retained per observation; not QBO book entries','pending_fingerprint':fingerprint}
        from .services.imports import validate_batch
        batch['summary']=validate_batch(batch,folder/'validation',storage)
        # Save original synthetic CSV bytes using the existing import/blob tables
        # in this same transaction; never represent them as antivirus-scanned uploads.
        from .database import uploaded_files
        db.sa.execute(imports.insert().values(id=identifier,created=batch['created'],data=encoded(batch)))
        for f in files:db.sa.execute(uploaded_files.insert().values(id=uuid.uuid4().hex,import_id=identifier,company_id=f['company_id'],bank_account_id=f['bank_account_id'],filename=f['filename'],role='raw',sha256=f['sha256'],byte_count=f['bytes'],content=Path(f['path']).read_bytes(),details=encoded(f)))
        from .audit import context
        run_id=uuid.uuid4().hex;config={'date_from':None,'date_to':None,'supplement_categorized':False,'_source_snapshot':batch,'_requested_by':context.get().get('user_id')}
        from .source_systems import for_pending_row,combined
        source_system=combined(for_pending_row(r) for f in files for r in f['pending_rows'])
        db.sa.execute(runs.insert().values(id=run_id,import_id=identifier,status='queued',created=now(),updated=now(),config=encoded(config),source_system=source_system))
        link_run(db,files,run_id)
        event(db,'pending_observations.match_queued','run',run_id,details={'import_id':identifier,'company_id':focus['id'],'source_kind':'pending_observations','source_system':source_system})
    return {'run_id':run_id,'reused':False}
