"""One-time private JSON token handoff into the existing encrypted OAuth store."""
import json
from datetime import datetime,timedelta,timezone
from pathlib import Path
from fastapi import HTTPException
from sqlalchemy import select
from .. import qbo_client as api
from ..customer_config import ConfigError,config_path,profile_for
from ..database import qbo_connections,pending_mappings
from ..qbo_routes import local_company,preserve_posting_binding,public_connection
from ..storage import now
from ..audit import event


def instant(value,label):
    try:
        result=datetime.fromisoformat(value.replace('Z','+00:00'))
        if result.tzinfo is None:raise ValueError()
        return result
    except (ValueError,TypeError,AttributeError):
        raise HTTPException(422,label+' must be an ISO timestamp including its timezone.')


def configured_source(storage,company_id):
    co=local_company(storage,company_id,True)
    try:profile=profile_for(storage,co['customer_id'])
    except ConfigError:raise HTTPException(503,'Private customer token configuration could not be loaded.')
    company=(profile or {}).get('companies',{}).get(co['code'],{})
    source=company.get('oauth')
    if not source:raise HTTPException(409,'Configure this company oauth token_file or inline tokens in the private customer JSON.')
    return co,company,source


def source_tokens(source,realm,config):
    record=source
    if source.get('token_file'):
        path=Path(source['token_file'])
        if not path.is_absolute():path=config_path().parent/path
        try:
            if path.stat().st_size>4*1024*1024:raise ValueError()
            raw=json.loads(path.read_text(encoding='utf-8-sig'))
            record=raw.get(realm)
        except (OSError,ValueError,AttributeError):raise HTTPException(422,'The configured token file could not be read as a bounded company-token JSON object.')
        if not isinstance(record,dict) or str(record.get('realm_id',''))!=realm:
            raise HTTPException(409,'The token file has no record for this exact configured company realm.')
    for name in ('client_id','environment'):
        declared=record.get(name) or source.get(name)
        if declared and declared!=config[name]:raise HTTPException(409,'The token source app or environment does not match this customer configuration.')
    if not all(isinstance(record.get(k),str) and 0<len(record[k].strip())<=20000 for k in ('access_token','refresh_token')):
        raise HTTPException(422,'The private token source needs a nonempty access_token and refresh_token.')
    expires=instant(record.get('access_token_expires_at'),'access_token_expires_at')
    refresh_expires=record.get('refresh_token_expires_at')
    if refresh_expires and instant(refresh_expires,'refresh_token_expires_at')<=datetime.now(timezone.utc):
        raise HTTPException(409,'The supplied refresh token has expired. Reauthorize this company.')
    return {'access_token':record['access_token'],'refresh_token':record['refresh_token'],
            '_client_id':config['client_id'],'_refresh_expires_at':refresh_expires},expires


def import_tokens(storage,company_id):
    co,company,source=configured_source(storage,company_id)
    config=api.ready(co['customer_id']);realm=company['realm_id']
    preserve_posting_binding(storage,company_id,config['environment'],realm)
    expected=json.loads(co.get('details') or '{}').get('qbo_realm_id')
    if expected and expected!=realm:raise HTTPException(409,'The configured realm conflicts with the company registry.')
    # One import owner. An already imported/connected company is never overwritten
    # with the now-stale bootstrap file, including after restart or rotation.
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        mapped_realms=set(db.sa.execute(select(pending_mappings.c.realm_id).where(pending_mappings.c.company_id==company_id)).scalars())
        if mapped_realms-{realm}:raise HTTPException(409,'The configured realm conflicts with this company capture mappings. Resolve the company mapping before importing tokens.')
        prior=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id).with_for_update()).mappings().first()
        if prior:
            if (prior['realm_id'],prior['environment'])!=(realm,config['environment']):raise HTTPException(409,'A different QBO binding already exists. Resolve it before importing tokens.')
            if prior['status'] in ('connected','awaiting_confirmation'):
                return {'imported':False,'connection':public_connection(prior)}
            if prior['status']!='awaiting_verification':raise HTTPException(409,'This connection was disconnected. Use Connect QuickBooks to explicitly reauthorize; old JSON tokens are not reimported.')
        other=db.sa.execute(select(qbo_connections.c.company_id).where(qbo_connections.c.realm_id==realm,qbo_connections.c.environment==config['environment'])).first()
        if other and other[0]!=company_id:raise HTTPException(409,'This realm is already connected to another local company.')
        if not prior:
            tokens,expires=source_tokens(source,realm,config)
            row={'company_id':company_id,'realm_id':realm,'environment':config['environment'],
                 'status':'awaiting_verification','tokens_encrypted':api.encrypt_tokens(tokens),
                 'expires_at':expires.isoformat(),'company_info':'{}','created':now(),'updated':now()}
            db.sa.execute(qbo_connections.insert().values(**row))
    # Persist every rotated refresh token before any subsequent provider read.
    # If identity verification fails, retry resumes from this encrypted state.
    with storage.connection(immediate=True) as db:
        current=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id).with_for_update()).mappings().one()
        if current['status']!='awaiting_verification':return {'imported':False,'connection':public_connection(current)}
        tokens=api.decrypt_tokens(current['tokens_encrypted'])
        if tokens['_client_id']!=config['client_id']:raise HTTPException(409,'The configured Intuit app changed during token import.')
        # Refresh via the official endpoint before importing even a valid access
        # token: this verifies the refresh grant against the selected Intuit app.
        refreshed=api.oauth_request(api.TOKEN_URL,{'grant_type':'refresh_token','refresh_token':tokens['refresh_token']},config)
        refreshed['_client_id']=config['client_id']
        refreshed['_refresh_expires_at']=refresh_deadline(refreshed)
        tokens=refreshed;expires=instant(api.expiry(tokens),'access token expiry')
        db.sa.execute(qbo_connections.update().where(qbo_connections.c.company_id==company_id).values(tokens_encrypted=api.encrypt_tokens(tokens),expires_at=expires.isoformat(),updated=now()))
    info=api.response_data(api.api_get(realm,config['environment'],tokens['access_token'],'companyinfo/'+realm)).get('CompanyInfo')
    if not isinstance(info,dict) or not info.get('CompanyName'):raise HTTPException(502,'QBO company identity could not be verified. Retry import to verify the saved authorization.')
    safe_info={key:info.get(key) for key in ('Id','CompanyName','LegalName','Country')}
    with storage.connection(immediate=True) as db:
        current=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id).with_for_update()).mappings().one()
        if current['status']!='awaiting_verification':return {'imported':False,'connection':public_connection(current)}
        db.sa.execute(qbo_connections.update().where(qbo_connections.c.company_id==company_id).values(status='awaiting_confirmation',company_info=json.dumps(safe_info),updated=now()))
        row={**dict(current),'status':'awaiting_confirmation','company_info':json.dumps(safe_info)}
        event(db,'qbo.tokens_imported','company',company_id,details={'realm_id':realm,'environment':config['environment'],'status':'awaiting_confirmation'})
    return {'imported':True,'connection':public_connection(row)}


def refresh_deadline(tokens):
    seconds=tokens.get('x_refresh_token_expires_in')
    if seconds is None:return None
    return (datetime.now(timezone.utc)+timedelta(seconds=int(seconds))).isoformat()


def refresh_due(storage):
    """Worker maintenance; existing row locks serialize it with posting/fetches."""
    deadline=datetime.now(timezone.utc)+timedelta(minutes=5)
    with storage.connection() as db:
        records=list(db.sa.execute(select(qbo_connections.c.company_id,qbo_connections.c.expires_at).where(qbo_connections.c.status=='connected')).mappings())
    result={'refreshed':0,'failed':0}
    for record in records:
        try:
            if instant(record['expires_at'],'access token expiry')>deadline:continue
            api.access_token(storage,record['company_id'],min_validity_seconds=300)
            result['refreshed']+=1
        except Exception:
            # Provider messages and token values never enter logs or audit data.
            result['failed']+=1
            with storage.connection() as db:event(db,'qbo.token_refresh_failed','company',record['company_id'],outcome='failure',details={'reason':'Authorization refresh unavailable; check connection status.'})
    return result
