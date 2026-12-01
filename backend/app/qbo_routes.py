"""User-authorized QBO company connections and booked-transaction staging. No ledger writes."""
from datetime import date,datetime,timedelta,timezone
import hashlib
import json
import secrets
import uuid
from urllib.parse import urlencode,urlparse
from html import escape
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select,delete
from .database import companies,customers,accounts,qbo_connections,qbo_oauth_states,qbo_bank_links,qbo_fetches
from .auth import COOKIE
from .audit import event
from .storage import now
from . import qbo_client as api
from .qbo_normalize import bank_legs

router=APIRouter(prefix='/api/qbo')

def unfinished_postings(storage,company_id):
    from .database import posting_operations,posting_intents
    with storage.connection() as db:
        return [dict(r) for r in db.sa.execute(select(posting_operations).join(posting_intents,posting_operations.c.intent_id==posting_intents.c.id)
            .where(posting_operations.c.company_id==company_id,posting_operations.c.status!='superseded',
                   posting_intents.c.status.in_(('partial','executing','uncertain')))).mappings()]

def preserve_posting_binding(storage,company_id,environment,realm_id=None):
    pending=unfinished_postings(storage,company_id)
    if any(r['environment']!=environment or realm_id is not None and r['realm_id']!=realm_id for r in pending):
        raise HTTPException(409,'Unfinished accounting operations must be recovered in their original QBO environment and company. A different realm cannot replace that connection.')

def manager(request):
    if not getattr(request.state,'user',None) or request.state.user['role'] not in ('manager','developer'):raise HTTPException(403,'A Manager or Developer must manage QBO connections and bank mappings.')

def local_company(storage,identifier,active=False):
    from .access import company
    company(identifier)
    with storage.connection() as db:
        record=db.sa.execute(select(companies,customers.c.status.label('customer_status')).join(customers,customers.c.id==companies.c.customer_id).where(companies.c.id==identifier)).mappings().first()
    if not record:raise HTTPException(404,'Company not found')
    if active and (record['status']!='active' or record['customer_status']!='active'):raise HTTPException(409,'Resume this customer and company before accessing QBO.')
    return dict(record)

def connection(storage,identifier):
    with storage.connection() as db:row=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==identifier)).mappings().first()
    return dict(row) if row else None

def public_connection(row):
    if not row:return None
    token_status='awaiting_confirmation' if row['status']!='connected' else 'valid'
    if row['status']=='connected' and row['expires_at']:
        deadline=datetime.fromisoformat(row['expires_at'])
        if deadline<=datetime.now(timezone.utc):token_status='expired; backend refresh required'
        elif deadline<=datetime.now(timezone.utc)+timedelta(minutes=5):token_status='refresh due'
    return {key:row[key] for key in ('company_id','environment','realm_id','status','expires_at','created','updated')}|{'company_info':json.loads(row['company_info']),'token_status':token_status}


@router.post('/companies/{company_id}/import-tokens')
def import_configured_tokens(company_id:str,request:Request):
    manager(request)
    from .services.qbo_token_sync import import_tokens
    return import_tokens(request.app.state.storage,company_id)

def require_connection(storage,identifier):
    co=local_company(storage,identifier,active=True)
    row=connection(storage,identifier)
    if not row or row['status']!='connected':raise HTTPException(409,'Connect and confirm this company before accessing its QBO records.')
    if row['environment']!=api.ready(co['customer_id'])['environment']:raise HTTPException(409,'QBO environment changed. Restore it or disconnect and reconnect.')
    return row

@router.get('/companies/{company_id}')
def status(company_id:str,request:Request):
    storage=request.app.state.storage;co=local_company(storage,company_id)
    with storage.connection() as db:
        history=db.sa.execute(select(qbo_fetches).where(qbo_fetches.c.company_id==company_id).order_by(qbo_fetches.c.created.desc()).limit(20)).mappings().all()
        links=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==company_id)).mappings().all()
    return {'setup':api.setup_status(co['customer_id']),'connection':public_connection(connection(storage,company_id)),
        'mappings':[dict(row) for row in links], 'history':[{key:row[key] for key in ('id','created','status','start_date','end_date','bank_count','row_count','realm_id','environment')} for row in history],
        'capabilities':{'pending_bank_feed':False,'bank_rule_origin':False,'ledger_writes':False,'entities':api.ENTITIES}}

@router.post('/companies/{company_id}/authorize')
def authorize(company_id:str,request:Request):
    manager(request);storage=request.app.state.storage;co=local_company(storage,company_id,True);config=api.ready(co['customer_id'])
    preserve_posting_binding(storage,company_id,config['environment'])
    if request.url.hostname!=urlparse(config['redirect_uri']).hostname:
        raise HTTPException(409,'The QBO callback hostname differs from the API hostname used for this sign-in. Open the app using '+config['frontend_url']+' and sign in again. Use the same hostname (localhost or 127.0.0.1) for the frontend, API and registered QBO callback; then restart the connection.')
    token=secrets.token_urlsafe(32)
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        existing=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id)).mappings().first()
        if existing and existing['status']!='disconnected':raise HTTPException(409,'Disconnect the current company authorization before connecting again.')
        db.sa.execute(qbo_oauth_states.insert().values(state_hash=hashlib.sha256(token.encode()).hexdigest(),company_id=company_id,
            user_id=request.state.user['id'],session_hash=hashlib.sha256(request.cookies.get(COOKIE,'').encode()).hexdigest(),environment=config['environment'],
            expires=(datetime.now(timezone.utc)+timedelta(minutes=10)).isoformat(),consumed=False))
        event(db,'qbo.authorization_started','company',company_id,details={'environment':config['environment']})
    url=api.AUTHORIZE_URL+'?'+urlencode({'client_id':config['client_id'],'response_type':'code','scope':'com.intuit.quickbooks.accounting','redirect_uri':config['redirect_uri'],'state':token})
    return {'authorization_url':url}

def callback_page(message,success=False,status_code=200):
    frontend=api.configuration()['frontend_url'];parsed=urlparse(frontend)
    origin=f'{parsed.scheme}://{parsed.netloc}'
    # No token or code is included in this document or its message.
    script=''
    if success:script=f'<script>if(window.opener){{window.opener.postMessage({{"type":"qbo-authorization-complete"}},{json.dumps(origin)});window.close();}}</script>'
    return HTMLResponse('<!doctype html><html><head><link rel="icon" href="/favicon.svg"><meta name="referrer" content="no-referrer"><title>QuickBooks connection</title></head><body style="font-family:Arial;padding:32px;line-height:1.7"><h1>QuickBooks connection</h1><p>'+escape(message)+'</p><p>Close this window and refresh the connection status in the app.</p>'+script+'</body></html>',status_code=status_code,headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})

@router.get('/callback')
def callback(request:Request):
    try:
        manager(request);storage=request.app.state.storage
        params=getattr(request.state,'qbo_callback_params',dict(request.query_params));state=params.get('state','')
        if not state or len(state)>200:raise HTTPException(400,'This authorization attempt is invalid. Start again from Transfer Desk.')
        digest=hashlib.sha256(state.encode()).hexdigest()
        with storage.connection(immediate=True) as db:
            row=db.sa.execute(select(qbo_oauth_states).where(qbo_oauth_states.c.state_hash==digest).with_for_update()).mappings().first()
            config=api.ready(local_company(storage,row['company_id'],True)['customer_id']) if row else None
            if not row or row['consumed'] or row['expires']<=now() or row['user_id']!=request.state.user['id'] or row['session_hash']!=hashlib.sha256(request.cookies.get(COOKIE,'').encode()).hexdigest() or row['environment']!=config['environment']:
                raise HTTPException(400,'Authorization expired or belongs to another session. Start again from Transfer Desk.')
            changed=db.sa.execute(qbo_oauth_states.update().where(qbo_oauth_states.c.state_hash==digest,qbo_oauth_states.c.consumed==False).values(consumed=True))
            if changed.rowcount!=1:raise HTTPException(400,'This authorization attempt was already used.')
            company_id=row['company_id']
        co=local_company(storage,company_id,True)
        if params.get('error'):raise HTTPException(400,'Intuit authorization was cancelled or denied. You can start again.')
        realm=params.get('realmId','');code=params.get('code','')
        if not realm.isdigit() or len(realm)>40 or not code or len(code)>4096:raise HTTPException(400,'Intuit did not return a valid company authorization.')
        preserve_posting_binding(storage,company_id,config['environment'],realm)
        expected=json.loads(co.get('details') or '{}').get('qbo_realm_id','').strip()
        if expected and expected!=realm:raise HTTPException(409,'The authorized QBO company does not match the realm ID recorded in Settings. No connection was saved.')
        with storage.connection() as db:
            duplicate=db.sa.execute(select(qbo_connections.c.company_id).where(qbo_connections.c.realm_id==realm,qbo_connections.c.environment==config['environment'],qbo_connections.c.company_id!=company_id)).first()
            if duplicate:raise HTTPException(409,'This QBO realm is already assigned to a different local company.')
        tokens=api.oauth_request(api.TOKEN_URL,{'grant_type':'authorization_code','code':code,'redirect_uri':config['redirect_uri']},config)
        tokens['_client_id']=config['client_id']
        data=api.response_data(api.api_get(realm,config['environment'],tokens['access_token'],'companyinfo/'+realm))
        info=data.get('CompanyInfo')
        # CompanyInfo.Id is an entity ID (often "1"), not the OAuth realm ID.
        if not isinstance(info,dict) or not info.get('CompanyName'):raise HTTPException(502,'QBO company identity could not be verified. No connection was saved.')
        safe_info={key:info.get(key) for key in ('Id','CompanyName','LegalName','Country')}
        with storage.connection(immediate=True) as db:
            storage.lock_admin(db)
            other=db.sa.execute(select(qbo_connections.c.company_id).where(qbo_connections.c.realm_id==realm,qbo_connections.c.environment==config['environment'],qbo_connections.c.company_id!=company_id)).first()
            if other:raise HTTPException(409,'This QBO realm is already assigned to a different local company.')
            prior=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id)).mappings().first()
            if prior and prior['status']!='disconnected':raise HTTPException(409,'This company already has a newer authorization. Refresh its status.')
            values={'realm_id':realm,'environment':config['environment'],'status':'awaiting_confirmation','tokens_encrypted':api.encrypt_tokens(tokens),'expires_at':api.expiry(tokens),'company_info':json.dumps(safe_info),'updated':now()}
            if prior:db.sa.execute(qbo_connections.update().where(qbo_connections.c.company_id==company_id).values(**values))
            else:db.sa.execute(qbo_connections.insert().values(company_id=company_id,created=now(),**values))
            event(db,'qbo.authorized','company',company_id,details={'realm_id':realm,'qbo_company_name':safe_info.get('CompanyName'),'environment':config['environment']})
        return callback_page('Authorized. Verify and confirm the returned company identity in Transfer Desk before fetching.',True)
    except HTTPException as error:return callback_page(str(error.detail))

class Confirm(BaseModel):
    model_config=ConfigDict(extra='forbid')
    realm_id:str=Field(min_length=1,max_length=40,pattern=r'^\d+$')

@router.post('/companies/{company_id}/confirm')
def confirm(company_id:str,body:Confirm,request:Request):
    manager(request);storage=request.app.state.storage;local_company(storage,company_id,True)
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id)).mappings().first()
        if not row or row['status']!='awaiting_confirmation' or row['realm_id']!=body.realm_id:raise HTTPException(409,'Refresh the returned company identity before confirming.')
        db.sa.execute(qbo_connections.update().where(qbo_connections.c.company_id==company_id).values(status='connected',updated=now()))
        event(db,'qbo.company_confirmed','company',company_id,details={'realm_id':body.realm_id})
    return {'status':'connected'}

@router.post('/companies/{company_id}/disconnect')
def disconnect(company_id:str,request:Request):
    manager(request);storage=request.app.state.storage;co=local_company(storage,company_id)
    config=api.ready(co['customer_id'])
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id).with_for_update()).mappings().first()
        if not row or row['status']=='disconnected':raise HTTPException(409,'This company is not connected.')
        from .database import posting_realm_locks,posting_operations
        lease=db.sa.execute(select(posting_realm_locks.c.id).join(posting_operations,posting_realm_locks.c.operation_id==posting_operations.c.id).where(posting_operations.c.company_id==company_id,posting_realm_locks.c.expires>now())).first()
        if lease:raise HTTPException(409,'A QBO operation is in flight. Wait for its result before disconnecting.')
        pending=unfinished_postings(storage,company_id)
        tokens=api.decrypt_tokens(row['tokens_encrypted']);api.oauth_request(api.REVOKE_URL,{'token':tokens['refresh_token']},config)
        # Delete the connection row so this realm can be assigned correctly after disconnect.
        if pending:
            db.sa.execute(qbo_connections.update().where(qbo_connections.c.company_id==company_id).values(status='disconnected',tokens_encrypted=None,updated=now()))
        else:
            db.sa.execute(delete(qbo_connections).where(qbo_connections.c.company_id==company_id))
            db.sa.execute(delete(qbo_bank_links).where(qbo_bank_links.c.company_id==company_id))
        db.sa.execute(qbo_oauth_states.update().where(qbo_oauth_states.c.company_id==company_id).values(consumed=True))
        event(db,'qbo.disconnected','company',company_id,details={'realm_id':row['realm_id']})
    return {'status':'disconnected'}

def discover(storage,company_id):
    require_connection(storage,company_id)
    records=api.query_all(storage,company_id,'Account',"AccountType = 'Bank' AND Active IN (true, false)")
    return [{key:item.get(key) for key in ('Id','Name','FullyQualifiedName','AccountType','AccountSubType','Active','AcctNum','CurrencyRef','CurrentBalance','MetaData')} for item in records]

@router.post('/companies/{company_id}/banks')
def banks(company_id:str,request:Request):
    storage=request.app.state.storage;items=discover(storage,company_id)
    with storage.connection() as db:event(db,'qbo.banks_read','company',company_id,details={'count':len(items)})
    return {'items':items}

class BankLink(BaseModel):
    model_config=ConfigDict(extra='forbid')
    qbo_account_id:str=Field(min_length=1,max_length=40,pattern=r'^\d+$')
    bank_account_id:str=Field(min_length=32,max_length=32)

@router.post('/companies/{company_id}/bank-mapping')
def map_bank(company_id:str,body:BankLink,request:Request):
    manager(request);storage=request.app.state.storage;items=discover(storage,company_id)
    account=next((a for a in items if str(a['Id'])==body.qbo_account_id and a['Active'] is not False),None)
    if not account:raise HTTPException(422,'Choose an active Bank account returned by this QBO company.')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        if unfinished_postings(storage,company_id):
            original=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==company_id,qbo_bank_links.c.bank_account_id==body.bank_account_id,qbo_bank_links.c.qbo_account_id==body.qbo_account_id)).first()
            if not original:raise HTTPException(409,'Recover unfinished posting operations before changing their QBO bank mappings.')
        bank=db.sa.execute(select(accounts).where(accounts.c.id==body.bank_account_id,accounts.c.company_id==company_id,accounts.c.status=='active',accounts.c.account_type=='Bank')).mappings().first()
        if not bank:raise HTTPException(422,'Choose an active local bank belonging to this company.')
        currency=(account.get('CurrencyRef') or {}).get('value')
        if currency and bank['currency'] and currency!=bank['currency']:raise HTTPException(422,'The QBO and local bank currencies disagree. Correct the bank setup before mapping.')
        conflict=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==company_id,qbo_bank_links.c.bank_account_id==body.bank_account_id,qbo_bank_links.c.qbo_account_id!=body.qbo_account_id)).first()
        if conflict:raise HTTPException(409,'This local bank is already mapped to another QBO Account ID.')
        previous=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==company_id,qbo_bank_links.c.qbo_account_id==body.qbo_account_id)).mappings().first()
        db.sa.execute(delete(qbo_bank_links).where(qbo_bank_links.c.company_id==company_id,qbo_bank_links.c.qbo_account_id==body.qbo_account_id))
        db.sa.execute(qbo_bank_links.insert().values(company_id=company_id,qbo_account_id=body.qbo_account_id,bank_account_id=body.bank_account_id,updated=now()))
        event(db,'qbo.bank_mapped','company',company_id,before=dict(previous) if previous else None,after=body.model_dump())
    return {'status':'mapped'}

class FetchRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    start_date:date
    end_date:date
    qbo_account_ids:list[str]=Field(min_length=1,max_length=20)

@router.post('/companies/{company_id}/fetch')
def fetch(company_id:str,body:FetchRequest,request:Request):
    storage=request.app.state.storage;co=require_connection(storage,company_id)
    if body.start_date>body.end_date or (body.end_date-body.start_date).days>92:raise HTTPException(422,'Choose an inclusive date range of up to 93 calendar days.')
    if len(set(body.qbo_account_ids))!=len(body.qbo_account_ids) or any(not value.isdigit() or len(value)>40 for value in body.qbo_account_ids):raise HTTPException(422,'Choose unique QBO Account IDs from this company.')
    selected=set(body.qbo_account_ids);items=discover(storage,company_id)
    qbo_banks={str(a['Id']):a for a in items if a['Active'] is not False}
    with storage.connection() as db:
        links=db.sa.execute(select(qbo_bank_links.c.qbo_account_id,accounts.c.id,accounts.c.last_four,accounts.c.name,accounts.c.currency).join(accounts,accounts.c.id==qbo_bank_links.c.bank_account_id).where(qbo_bank_links.c.company_id==company_id,accounts.c.company_id==company_id,accounts.c.status=='active',accounts.c.account_type=='Bank')).mappings().all()
    mapped={row['qbo_account_id']:dict(row) for row in links}
    if not selected.issubset(qbo_banks) or not selected.issubset(mapped):raise HTTPException(422,'Every selected QBO bank must be active and mapped to an active bank of this company.')
    for identifier in selected:
        remote=(qbo_banks[identifier].get('CurrencyRef') or {}).get('value')
        if remote and mapped[identifier]['currency'] and remote!=mapped[identifier]['currency']:raise HTTPException(409,'Bank currency changed after mapping. Verify the mapping before fetching.')
    identifier=uuid.uuid4().hex;rows=[];counts={};total=0
    try:
        for entity in api.ENTITIES:
            records=api.query_all(storage,company_id,entity,f"TxnDate >= '{body.start_date}' AND TxnDate <= '{body.end_date}'")
            counts[entity]=len(records);total+=len(records)
            if total>5000:raise HTTPException(422,'More than 5,000 book records fall in this date range. Narrow the range.')
            for record in records:rows.extend(bank_legs(entity,record,selected,co['realm_id'],co['environment']))
        if len(rows)>10000:raise HTTPException(422,'More than 10,000 bank legs were returned. Narrow the range.')
        if len({row['id'] for row in rows})!=len(rows):raise HTTPException(502,'QuickBooks returned repeated bank-leg identities. Retry with a smaller range; nothing was saved.')
        for row in rows:
            if not str(body.start_date)<=row['date']<=str(body.end_date):raise HTTPException(502,'QuickBooks returned an out-of-range transaction; nothing was saved.')
            bank=mapped[row['qbo_account_id']];row.update(bank_name=bank['name'],account=bank['last_four'],bank_account_id=bank['id'],company_id=company_id)
        details={'entity_counts':counts,'qbo_account_ids':sorted(selected),'rows':sorted(rows,key=lambda row:(row['date'],row['id'])),'coverage':'Supported recorded QBO bank legs only. Pending bank feeds and rule provenance are not exposed.'}
        with storage.connection(immediate=True) as db:
            storage.lock_admin(db)
            current=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id).with_for_update()).mappings().first()
            if not current or current['realm_id']!=co['realm_id'] or current['status']!='connected' or current['created']!=co['created']:raise HTTPException(409,'Connection changed while fetching. Nothing was saved.')
            active=db.sa.execute(select(companies.c.status,customers.c.status.label('customer_status')).join(customers,customers.c.id==companies.c.customer_id).where(companies.c.id==company_id)).mappings().one()
            latest=db.sa.execute(select(qbo_bank_links.c.qbo_account_id,accounts.c.id).join(accounts,accounts.c.id==qbo_bank_links.c.bank_account_id).where(qbo_bank_links.c.company_id==company_id,accounts.c.status=='active')).mappings().all()
            latest_ids={row['qbo_account_id']:row['id'] for row in latest}
            if active['status']!='active' or active['customer_status']!='active' or any(latest_ids.get(bank_id)!=mapped[bank_id]['id'] for bank_id in selected):raise HTTPException(409,'Company or bank mapping changed while fetching. Nothing was saved.')
            db.sa.execute(qbo_fetches.insert().values(id=identifier,company_id=company_id,realm_id=co['realm_id'],environment=co['environment'],created=now(),status='completed',start_date=str(body.start_date),end_date=str(body.end_date),bank_count=len(selected),row_count=len(rows),details=json.dumps(details)))
            event(db,'qbo.fetch_completed','company',company_id,details={'fetch_id':identifier,'row_count':len(rows),'bank_count':len(selected),'entity_counts':counts,'start_date':str(body.start_date),'end_date':str(body.end_date)})
    except HTTPException as error:
        with storage.connection() as db:
            db.sa.execute(qbo_fetches.insert().values(id=identifier,company_id=company_id,realm_id=co['realm_id'],environment=co['environment'],created=now(),status='failed',start_date=str(body.start_date),end_date=str(body.end_date),bank_count=len(selected),row_count=0,details=json.dumps({'error':error.detail,'rows':[]})))
            event(db,'qbo.fetch_failed','company',company_id,outcome='failure',details={'fetch_id':identifier,'status':error.status_code})
        raise
    return public_fetch(storage,company_id,identifier)

def public_fetch(storage,company_id,identifier):
    with storage.connection() as db:record=db.sa.execute(select(qbo_fetches).where(qbo_fetches.c.id==identifier,qbo_fetches.c.company_id==company_id)).mappings().first()
    if not record:raise HTTPException(404,'Fetch snapshot not found for this company')
    data=dict(record);details=json.loads(data.pop('details'));data.update(details)
    # Raw entity payload remains in staging, not sent to accountant-facing UI.
    data['rows']=[{key:value for key,value in row.items() if key!='raw_entity'} for row in details.get('rows',[])]
    return data

@router.get('/companies/{company_id}/fetches/{fetch_id}')
def fetch_detail(company_id:str,fetch_id:str,request:Request):
    local_company(request.app.state.storage,company_id)
    return public_fetch(request.app.state.storage,company_id,fetch_id)
