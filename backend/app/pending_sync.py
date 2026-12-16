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
    pending_observations as observations,companies,accounts,users,sessions,qbo_connections,runs,imports)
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
    for m in rows:
        try:co=check_company(storage,user,m['company_id'])
        except HTTPException:continue
        if allowed is not None and co.get('customer_id') not in allowed:continue
        with storage.connection() as db:account=db.sa.execute(select(accounts).where(accounts.c.id==m['bank_account_id'])).mappings().first()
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
            for saved in db.sa.execute(select(batches.c.data).where(batches.c.mapping_id==m['id']).order_by(batches.c.created.desc())).scalars():
                saved=json.loads(saved)
                if saved['result'].get('match_run_id') and capture_signature(saved['rows'],saved['capture_method'])==capture_signature(data['rows'],body.capture_method):
                    previous_run=saved['result']['match_run_id'];break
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


def latest_capture(db,mapping_id):
    value=db.sa.execute(select(batches.c.data).where(batches.c.mapping_id==mapping_id)
        .order_by(batches.c.captured_at.desc(),batches.c.created.desc(),batches.c.id.desc()).limit(1)).scalar_one_or_none()
    return json.loads(value) if value else None


@router.get('/status')
def status(request:Request,company_id:str|None=None,accept_type:str=''):
    storage=request.app.state.storage;user=request.state.user
    if company_id:check_company(storage,user,company_id)
    from .current_data import reset_cutoff
    cutoff=reset_cutoff(storage)
    items=[]
    with storage.connection() as db:
        rows=list(db.sa.execute(select(mappings)).mappings())
        for m in rows:
            if company_id and m['company_id']!=company_id:continue
            try:co=check_company(storage,user,m['company_id'])
            except HTTPException:continue
            bank=db.sa.execute(select(accounts).where(accounts.c.id==m['bank_account_id'])).mappings().first()
            if not bank or bank['status']!='active':continue
            latest=latest_capture(db,m['id'])
            retained=db.sa.execute(select(func.count()).select_from(observations).where(observations.c.mapping_id==m['id'])).scalar_one()
            visible=latest['rows'] if latest else []
            counts={key:sum(r['accept_type']==key for r in visible) for key in ('ADD','MATCH','TRANSFER') if any(r['accept_type']==key for r in visible)}
            filtered=[r for r in visible if not accept_type or r['accept_type']==accept_type]
            stale=bool(latest and datetime.fromisoformat(latest['captured_at'])<utc()-timedelta(hours=24))
            items.append({**dict(m),'company':co['code'],'bank':bank['name'],'currency':bank['currency'] or '','account':bank['last_four'],'source':('Not captured yet' if not latest else 'AV extension' if latest.get('capture_method')=='PASSIVE_QBO_BROWSER' else 'Mock browser observations' if latest.get('capture_method')=='MOCK_BROWSER' else 'User-supplied pending JSON'),'capture_method':latest.get('capture_method') if latest else None,'as_of':latest['captured_at'] if latest else None,'observed':latest['observed_item_count'] if latest else None,'declared':latest['declared_total'] if latest else None,'complete':latest['result']['complete'] if latest else None,'coverage':latest['result']['reason'] if latest else 'Unknown / Not synced','stale':stale,'retained_observations':retained,'accept_types':counts,'rows':filtered[:100],'error_count':latest['result']['rejected'] if latest else None,'match_run_id':latest['result'].get('match_run_id') if latest else None})
            rules_count=sum(rule_applied(r) for r in visible)
            items[-1].update(customer_id=co['customer_id'],rules_applied=rules_count,without_rules=len(visible)-rules_count,processing=processing_setting(storage,co['id']))
            days={}
            for row in visible:
                day=days.setdefault(row['txn_date'],{'total':0,'rules_applied':0})
                day['total']+=1;day['rules_applied']+=int(rule_applied(row))
            items[-1]['daily_counts']=days
            items[-1].update(inserted=latest['result'].get('inserted',0) if latest else 0,
                updated=latest['result'].get('updated',0) if latest else 0,
                unchanged=latest['result'].get('unchanged',0) if latest else 0,
                no_new_transactions=bool(latest and latest['result']['complete'] and visible and
                    not latest['result'].get('inserted') and not latest['result'].get('updated') and not latest['result'].get('rejected')))
            items[-1]['unchanged_only']=bool(latest and visible and not latest['result'].get('inserted') and not latest['result'].get('updated') and not latest['result'].get('rejected'))
            items[-1]['_signature']=capture_signature(visible,latest.get('capture_method')) if latest else None
            items[-1]['_capture_rows']=visible
            items[-1]['_versions']=(co['version'],bank['version'])
        processing={}
        recent_runs=[{'id':run['id'],'status':run['status'],'error':run['error'],'snapshot':json.loads(run['config']).get('_source_snapshot',{})} for run in db.sa.execute(select(runs.c.id,runs.c.status,runs.c.error,runs.c.config).where(runs.c.status.in_(['queued','running','completed','failed']),runs.c.source_system!='FILE_UPLOAD',runs.c.created>=cutoff).order_by(runs.c.created.desc())).mappings()] if items else []
        for item in items:
            if item['company_id'] in processing:continue
            state={'status':'not_processed','run_id':None}
            for run in recent_runs:
                snapshot=run['snapshot']
                if snapshot.get('source_kind')!='pending_observations' or snapshot.get('focus_company')!=item['company']:continue
                files=snapshot.get('files',[])
                methods={r.get('capture_method') for f in files for r in f.get('pending_rows',[])}
                if len(methods)!=1:continue
                method=next(iter(methods))
                file_banks={f['bank_account_id'] for f in files}
                expected={i['bank_account_id']:i for i in items
                    if i['customer_id']==item['customer_id'] and i['capture_method']==method
                    and i['observed'] and not i['stale']
                    and (i['complete'] or i['bank_account_id'] in file_banks)}
                if set(expected)!={f['bank_account_id'] for f in files}:continue
                if all(same_capture(expected[f['bank_account_id']],f)
                       and expected[f['bank_account_id']]['_versions']==(f.get('company_version'),f.get('account_version')) for f in files):
                    # Historical pre-bypass runs must not disable new processing.
                    if run['status']=='completed':
                        rule_count=db.sa.execute(select(func.json_extract(runs.c.result_data,'$.summary.rules_applied')).where(runs.c.id==run['id'])).scalar_one()
                        if rule_count is None:continue
                    state={'status':run['status'],'run_id':run['id']}
                    if run['status']=='failed':state['error']=run['error']
                    break
            processing[item['company_id']]=state
        for item in items:
            item.pop('_signature');item.pop('_versions');item.pop('_capture_rows')
    return {'user':{k:user[k] for k in ('display_name','role')},'items':items,'processing_states':processing,'data_reset_at':cutoff,'passive_capture':passive_policy(storage,user),'live_capture_enabled':passive_policy(storage,user)['ready'],'mock_browser_enabled':os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()=='true','qbo_write_back':False}


def capture_signature(rows,method):
    # Compare business content, never batch IDs or capture timestamps. Include
    # changed rule/category evidence and distinct equal-amount source identities.
    # Ingestion fills an omitted row-level bank ID from its verified envelope;
    # bank ownership is already compared using the mapped bank key above.
    normalized=[{k:r[k] for k in PendingRow.model_fields if k in r and k!='qbo_bank_account_id'} for r in rows]
    return digest(encoded([method,sorted(normalized,key=lambda r:r['source_pending_id'])]))


def same_capture(item,file):
    method=file['pending_rows'][0].get('capture_method')
    if item['_signature']==capture_signature(file['pending_rows'],method):return True
    if item['complete'] or item['inserted'] or item['updated'] or item['error_count'] or item['capture_method']!=method:return False
    # An unchanged first page must not replace an existing complete result.
    previous={r['source_pending_id']:r for r in file['pending_rows']}
    return bool(item['_capture_rows']) and all(r['source_pending_id'] in previous and
        capture_signature([r],method)==capture_signature([previous[r['source_pending_id']]],method) for r in item['_capture_rows'])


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
    existing=status(request)['processing_states'].get(body.company_id,{})
    if existing.get('run_id') and existing.get('status')!='failed':
        with storage.connection() as db:
            saved=db.sa.execute(select(runs.c.config).where(runs.c.id==existing['run_id'])).scalar_one()
            snapshot=json.loads(saved).get('_source_snapshot',{})
        if not body.capture_method or all(r.get('capture_method')==body.capture_method for f in snapshot.get('files',[]) for r in f.get('pending_rows',[])):
            return {'run_id':existing['run_id'],'reused':True}
    from .registry import list_registry
    from .company_periods import ensure_period_access
    registry=list_registry(storage)
    eligible={c['id']:c for c in registry['companies'] if c['customer_id']==focus['customer_id'] and c['status']=='active' and c['customer_active']}
    eligible={key:co for key,co in eligible.items() if (authorized_ids(user) is None or key in authorized_ids(user)) and (user.get('_pending_scope') is None or key in user['_pending_scope'])}
    registry={**registry,'companies':list(eligible.values()),'accounts':[a for a in registry['accounts'] if a['company_id'] in eligible]}
    files=[];all_rows=[]
    with storage.connection() as db:
        for m in db.sa.execute(select(mappings).order_by(mappings.c.id)).mappings():
            if m['company_id'] not in eligible:continue
            bank=next((a for a in registry['accounts'] if a['id']==m['bank_account_id'] and a['effective_active']),None)
            if not bank:continue
            latest=latest_capture(db,m['id'])
            if not latest or datetime.fromisoformat(latest['captured_at'])<utc()-timedelta(hours=24):continue
            if latest.get('capture_method')=='MOCK_BROWSER' and os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()!='true':continue
            if latest.get('capture_method')=='PASSIVE_QBO_BROWSER':
                policy=passive_policy(storage,user)
                if not passive_allowed(policy,m['company_id'],m['realm_id'],m['qbo_bank_account_id']):continue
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
        for run in db.sa.execute(select(runs.c.id,runs.c.config).where(runs.c.status.in_(['queued','running','completed']),runs.c.created>=cutoff)).mappings():
            config=json.loads(run['config'])
            if config.get('_source_snapshot',{}).get('pending_fingerprint')==fingerprint:
                link_run(db,files,run['id'])
                return {'run_id':run['id'],'reused':True}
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
