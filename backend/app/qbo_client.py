"""Fixed-host Intuit OAuth and read-only Accounting API transport."""
import json
import os
import re
import time
from email.utils import parsedate_to_datetime
from datetime import datetime,timedelta,timezone
from urllib.parse import urlparse
import httpx
from cryptography.fernet import Fernet,InvalidToken
from fastapi import HTTPException
from sqlalchemy import select
from .database import qbo_connections,companies
from .qbo_credentials import customer_credentials
from .storage import now

TOKEN_URL='https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer'
REVOKE_URL='https://developer.api.intuit.com/v2/oauth2/tokens/revoke'
AUTHORIZE_URL='https://appcenter.intuit.com/connect/oauth2'
ENTITIES=('Transfer','Purchase','Deposit','JournalEntry','Payment','BillPayment','SalesReceipt','RefundReceipt')

def configuration(customer_id=None):
    config={'environment':os.environ.get('QBO_API_ENVIRONMENT','production').strip(),
        'client_id':os.environ.get('QBO_CLIENT_ID','').strip(),'client_secret':os.environ.get('QBO_CLIENT_SECRET','').strip(),
        'redirect_uri':os.environ.get('QBO_REDIRECT_URI','').strip(),'frontend_url':os.environ.get('QBO_FRONTEND_URL','').strip(),
        'key':os.environ.get('QBO_OAUTH_DATA_KEY','').strip()}
    if customer_id is not None:
        profile=customer_credentials(customer_id)
        if profile is not None:config.update(profile)
    return config

def setup_status(customer_id=None):
    c=configuration(customer_id);missing=[name for name in ('client_id','client_secret','redirect_uri','frontend_url','key') if not c[name]]
    problems=[]
    if c['environment'] not in ('sandbox','production'):problems.append('QBO_API_ENVIRONMENT must be production or sandbox.')
    for name in ('redirect_uri','frontend_url'):
        url=urlparse(c[name])
        if c[name] and (url.scheme not in ('http','https') or not url.hostname or url.username or url.password or url.query or url.fragment or (url.scheme=='http' and url.hostname not in ('localhost','127.0.0.1'))):problems.append(name+' must be an HTTPS URL (HTTP allowed only for localhost development).')
        if c[name] and c['environment']=='production' and url.scheme!='https':problems.append(name+' must use HTTPS for a Production Intuit connection. Register the exact HTTPS callback in the Intuit Production Redirect URIs.')
    if c['key']:
        try:Fernet(c['key'].encode())
        except (ValueError,TypeError):problems.append('QBO_OAUTH_DATA_KEY must be a Fernet encryption key.')
    return {'ready':not missing and not problems,'missing':missing,'problems':problems,'environment':c['environment'],'redirect_uri':c['redirect_uri']}

def ready(customer_id=None):
    status=setup_status(customer_id)
    if not status['ready']:raise HTTPException(503,'Configure the customer Intuit app profile, callback, frontend URL and OAuth encryption key. See Documents/CUSTOMER_QBO_CREDENTIALS.md.')
    return configuration(customer_id)

def encrypt_tokens(data):return Fernet(configuration()['key'].encode()).encrypt(json.dumps(data).encode()).decode()
def decrypt_tokens(data):
    try:return json.loads(Fernet(configuration()['key'].encode()).decrypt(data.encode()))
    except (InvalidToken,ValueError,TypeError):raise HTTPException(503,'Stored QBO credentials cannot be read. Restore the OAuth encryption key or reconnect.')

def oauth_request(url,data,config=None):
    c=config or ready()
    try:
        response=httpx.post(url,data=data,auth=(c['client_id'],c['client_secret']),headers={'Accept':'application/json'},timeout=30,follow_redirects=False)
    except httpx.RequestError:raise HTTPException(502,'Intuit could not be reached. Retry the connection.')
    if response.status_code>=300:raise HTTPException(502,'Intuit authorization failed. Verify the app environment and credentials, then reconnect. No token details are logged.')
    if url==REVOKE_URL:return {}
    try:
        result=response.json()
        if not all(result.get(key) for key in ('access_token','refresh_token','expires_in')):raise ValueError()
        return result
    except (ValueError,TypeError):raise HTTPException(502,'Intuit returned an incomplete token response. Reconnect.')

def expiry(tokens):return (datetime.now(timezone.utc)+timedelta(seconds=int(tokens['expires_in']))).isoformat()

def access_token(storage,company_id,force=False,used_token=None,min_validity_seconds=60):
    with storage.connection(immediate=True) as db:
        record=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id).with_for_update()).mappings().first()
        if not record or record['status']!='connected' or not record['tokens_encrypted']:raise HTTPException(409,'Connect and confirm this QBO company before fetching.')
        customer_id=db.sa.execute(select(companies.c.customer_id).where(companies.c.id==company_id)).scalar_one()
        config=ready(customer_id)
        if record['environment']!=config['environment']:raise HTTPException(409,'The configured QBO environment changed. Restore it or disconnect and reconnect.')
        tokens=decrypt_tokens(record['tokens_encrypted'])
        if tokens.get('_client_id',config['client_id'] if customer_credentials(customer_id) is None else '')!=config['client_id']:
            raise HTTPException(409,'The customer Intuit app changed. Disconnect and reconnect this QBO company.')
        should_refresh=datetime.fromisoformat(record['expires_at'])<=datetime.now(timezone.utc)+timedelta(seconds=min_validity_seconds)
        if should_refresh or (force and tokens['access_token']==used_token):
            absolute_refresh_expiry=tokens.get('_refresh_expires_at')
            if absolute_refresh_expiry and datetime.fromisoformat(absolute_refresh_expiry)<=datetime.now(timezone.utc):
                raise HTTPException(409,'The QBO refresh authorization expired. Reauthorize this company.')
            tokens=oauth_request(TOKEN_URL,{'grant_type':'refresh_token','refresh_token':tokens['refresh_token']},config)
            tokens['_client_id']=config['client_id']
            if tokens.get('x_refresh_token_expires_in') is not None:
                tokens['_refresh_expires_at']=(datetime.now(timezone.utc)+timedelta(seconds=int(tokens['x_refresh_token_expires_in']))).isoformat()
            else:tokens['_refresh_expires_at']=absolute_refresh_expiry
            db.sa.execute(qbo_connections.update().where(qbo_connections.c.company_id==company_id).values(tokens_encrypted=encrypt_tokens(tokens),expires_at=expiry(tokens),updated=now()))
        return tokens['access_token'],dict(record)

def api_get(realm,environment,token,path,params=None):
    if not re.fullmatch(r'\d{1,40}',realm):raise HTTPException(409,'Invalid QBO company identity. Reconnect.')
    host='https://quickbooks.api.intuit.com' if environment=='production' else 'https://sandbox-quickbooks.api.intuit.com'
    try:return httpx.get(f'{host}/v3/company/{realm}/{path}',params={**(params or {}),'minorversion':75},headers={'Authorization':'Bearer '+token,'Accept':'application/json'},timeout=30,follow_redirects=False)
    except httpx.RequestError:raise HTTPException(502,'QuickBooks could not be reached. Retry the read; no partial results were saved.')

def response_data(response):
    if response.status_code==429:raise HTTPException(429,'QuickBooks rate limit reached. Wait before fetching again; no partial results were saved.')
    if response.status_code==401:raise HTTPException(409,'QuickBooks authorization expired or was revoked. Reconnect this company.')
    if response.status_code>=300:raise HTTPException(502,'QuickBooks rejected the read. Verify company permissions and API availability. No partial results were saved.')
    try:
        data=response.json()
        if not isinstance(data,dict) or data.get('Fault'):raise ValueError()
        return data
    except ValueError:raise HTTPException(502,'QuickBooks returned an invalid response; no partial results were saved.')

def get(storage,company_id,path,params=None):
    token,connection=access_token(storage,company_id)
    response=api_get(connection['realm_id'],connection['environment'],token,path,params)
    if response.status_code==401:
        replacement,connection=access_token(storage,company_id,force=True,used_token=token)
        response=api_get(connection['realm_id'],connection['environment'],replacement,path,params)
    return response_data(response)

def query_all(storage,company_id,entity,where):
    if entity not in (*ENTITIES,'Account'):raise ValueError('Unsupported QBO entity')
    records=[]
    for offset in range(1,5501,500):
        data=get(storage,company_id,'query',{'query':f'SELECT * FROM {entity} WHERE {where} STARTPOSITION {offset} MAXRESULTS 500'})
        query=data.get('QueryResponse')
        if not isinstance(query,dict):raise HTTPException(502,'QuickBooks did not return a query result; no partial results were saved.')
        page=query.get(entity,[])
        if not isinstance(page,list) or any(not isinstance(record,dict) for record in page):raise HTTPException(502,'QuickBooks returned an invalid entity list.')
        if 'startPosition' in query and (type(query['startPosition']) is not int or query['startPosition']!=offset):
            raise HTTPException(502,'QuickBooks returned an unexpected query page; no partial results were saved.')
        if 'maxResults' in query and (type(query['maxResults']) is not int or query['maxResults']!=len(page)):
            raise HTTPException(502,'QuickBooks returned an incomplete query page; no partial results were saved.')
        if 'totalCount' in query and (type(query['totalCount']) is not int or query['totalCount']<0):
            raise HTTPException(502,'QuickBooks returned an invalid query count; no partial results were saved.')
        records.extend(page)
        if len(records)>5000:raise HTTPException(422,'The query exceeds the 5,000-record pilot limit. Use a smaller date range.')
        if len(page)<500:
            if query.get('totalCount',len(records))>len(records):raise HTTPException(502,'QuickBooks query ended before all records were received; no partial results were saved.')
            return records
    raise HTTPException(422,'The query is too large. Use a smaller date range.')


class WriteError(Exception):
    """rejected means QBO answered this request with a definite validation refusal."""
    def __init__(self,message,uncertain=False,correlation_id=None,rejected=False):
        super().__init__(message);self.uncertain=uncertain;self.correlation_id=correlation_id;self.rejected=rejected


def write_enabled(environment):
    enabled=os.environ.get('QBO_WRITE_ENABLED','false').strip().lower()=='true'
    return enabled and (environment=='sandbox' or environment=='production' and os.environ.get('QBO_PRODUCTION_WRITE_ENABLED','false').strip().lower()=='true')


def write(storage,company_id,entity,payload,request_id,expected_binding):
    """Only explicit accounting operations; replay always keeps the same ID/body."""
    if entity not in ('Transfer','JournalEntry','Purchase','Deposit'):raise WriteError('Unsupported accounting write type.')
    if entity in ('Purchase','Deposit') and not payload.get('Id'):raise WriteError('Expense and deposit creation is outside the supported transfer posting treatments.')
    if payload.get('Id') and payload.get('SyncToken') is None:raise WriteError('A supported correction requires the current SyncToken.')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,50}',request_id):raise WriteError('Invalid durable QBO request identity.')
    if not write_enabled(expected_binding['environment']):raise WriteError('QBO writes are disabled for this environment.')
    try:token,conn=access_token(storage,company_id)
    except Exception:raise WriteError('QBO authorization is unavailable. Reconnect the same company before retrying this saved operation.')
    if (conn['realm_id'],conn['environment'])!=(expected_binding['realm_id'],expected_binding['environment']):raise WriteError('QBO company binding changed. Prepare a fresh plan.')
    if not re.fullmatch(r'\d{1,40}',conn['realm_id']):raise WriteError('Invalid QBO realm identity.')
    host='https://quickbooks.api.intuit.com' if conn['environment']=='production' else 'https://sandbox-quickbooks.api.intuit.com'
    refreshed=False
    for attempt in range(3):
        try:
            response=httpx.post(f"{host}/v3/company/{conn['realm_id']}/{entity.lower()}",json=payload,params={'requestid':request_id,'minorversion':75},
                headers={'Authorization':'Bearer '+token,'Accept':'application/json','Content-Type':'application/json'},timeout=30,follow_redirects=False)
        except httpx.RequestError:raise WriteError('QBO write outcome is unknown. Retry this saved operation; do not create a new request.',True)
        correlation=response.headers.get('intuit_tid','')[:100]
        if response.status_code==401 and not refreshed:
            try:token,conn=access_token(storage,company_id,force=True,used_token=token)
            except Exception:raise WriteError('QBO authorization could not be refreshed. Reconnect the same company before retrying.')
            refreshed=True
            if (conn['realm_id'],conn['environment'])!=(expected_binding['realm_id'],expected_binding['environment']):raise WriteError('QBO binding changed during authorization refresh.',True,correlation)
            continue
        if response.status_code==429:
            try:delay=max(0,float(response.headers.get('Retry-After',2**attempt)))
            except ValueError:
                try:delay=max(0,(parsedate_to_datetime(response.headers['Retry-After'])-datetime.now(timezone.utc)).total_seconds())
                except (ValueError,TypeError,KeyError):delay=2**attempt
            if attempt<2 and delay<=5:time.sleep(delay);continue
            raise WriteError('QBO rate limit reached. Retry this same operation later.',False,correlation)
        if response.status_code>=500:raise WriteError('QBO server error left the write outcome unknown. Retry this saved operation.',True,correlation)
        if response.status_code>=300:
            # Store codes, never arbitrary provider text that might echo secrets.
            codes=[]
            try:codes=[str(e.get('code',''))[:12] for e in response.json().get('Fault',{}).get('Error',[]) if isinstance(e,dict)]
            except (ValueError,TypeError,AttributeError):pass
            uncertain=bool(set(codes)&{'600','630'}) or response.status_code<400
            raise WriteError('QBO rejected the operation'+(' (codes '+', '.join(codes)+')' if codes else '')+'. Refresh the preview for validation or SyncToken conflicts.',uncertain,correlation,rejected=not uncertain)
        try:
            data=response.json();record=data[entity]
            if not isinstance(record,dict) or not record.get('Id') or record.get('SyncToken') is None or data.get('Fault'):raise ValueError()
        except (ValueError,KeyError,TypeError):raise WriteError('QBO returned an unverifiable write response. Retry this saved operation.',True,correlation)
        return record,correlation
    raise WriteError('QBO authorization could not be refreshed. Reconnect before retrying this saved operation.')
