"""Company date windows and auditable ten-business-day permissions."""
from datetime import date,datetime,timedelta,timezone
from zoneinfo import ZoneInfo
import json
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select
from .database import companies,workspace_preferences
from .preferences import require_admin
from .storage import now
from .audit import event

router=APIRouter(prefix='/api')
KEY='company_period_permissions'

def utc_now():return datetime.now(timezone.utc)
def business_expiry(start,days=10):
    result=start
    for _ in range(days):
        result+=timedelta(days=1)
        while result.weekday()>4:result+=timedelta(days=1)
    return result

def period_status(company,permission=None,at=None):
    at=at or utc_now();details=json.loads(company.get('details') or '{}') if isinstance(company.get('details'),str) else (company.get('details') or {})
    start,end=details.get('posting_start_date',''),details.get('posting_end_date','')
    today=at.astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat()
    configured=bool(start and end)
    state='not_configured' if not configured else 'not_started' if today<start else 'closed' if today>end else 'open'
    valid=bool(permission and configured and permission.get('window')==[start,end] and not permission.get('revoked') and datetime.fromisoformat(permission['expires_at'])>at)
    return {'company_id':company['id'],'company_code':company['code'],'start_date':start,'end_date':end,'state':state,
            'matching_allowed':state in ('not_configured','open') or valid,'permission':permission,'permission_active':valid,'business_days':10,'business_day_basis':'Monday-Friday; holidays are not excluded'}

def periods(storage):
    with storage.connection() as db:
        records=db.sa.execute(select(companies)).mappings().all()
        saved=db.sa.execute(select(workspace_preferences.c.data).where(workspace_preferences.c.key==KEY)).scalar_one_or_none()
    permissions=json.loads(saved) if saved else {}
    from .access import current
    scope=current()
    return {co['code']:period_status(dict(co),permissions.get(co['id'])) for co in records if scope is None or co['id'] in scope['companies']}

def ensure_period_access(storage,codes,dated_entries=None):
    statuses=periods(storage);used=[]
    for code in set(codes):
        status=statuses.get(code)
        if not status:continue
        if not status['matching_allowed']:raise ValueError(f"{code}: company period {status['start_date']} to {status['end_date']} is {status['state'].replace('_',' ')}. A Manager must grant a reasoned 10-business-day permission before matching or approval.")
        if status['permission_active']:used.append({'company':code,**status['permission']})
    for code,entry_date in dated_entries or []:
        status=statuses.get(code)
        if status and status['start_date'] and status['end_date'] and entry_date and not status['start_date']<=str(entry_date)[:10]<=status['end_date'] and not status['permission_active']:
            raise ValueError(f"{code}: transaction date {entry_date} is outside {status['start_date']} to {status['end_date']}. Ask a Manager for a reasoned 10-business-day permission.")
    return used

@router.get('/settings/company-periods')
def get_periods(request:Request):return {'items':periods(request.app.state.storage),'timezone':'Asia/Kolkata'}

class PermissionBody(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    reason:str=Field(min_length=10,max_length=5000)
    expected_version:int=Field(ge=1)
    revoke:bool=False

@router.post('/admin/companies/{identifier}/period-permission')
def grant_permission(identifier:str,request:Request,body:PermissionBody):
    require_admin(request);storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        co=db.sa.execute(select(companies).where(companies.c.id==identifier)).mappings().first()
        if not co:raise HTTPException(404,'Company not found')
        if co['version']!=body.expected_version:raise HTTPException(409,'Company changed. Refresh before granting permission.')
        status=period_status(dict(co))
        if not status['start_date'] or not status['end_date']:raise HTTPException(422,'Set both company posting dates before granting a permission')
        saved=db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key==KEY)).mappings().first()
        values=json.loads(saved['data']) if saved else {};before=values.get(identifier)
        permission={'reason':body.reason,'window':[status['start_date'],status['end_date']],'granted_at':now(),
                    'expires_at':business_expiry(utc_now()).isoformat(),'granted_by':request.state.user['username'],'revoked':body.revoke}
        values[identifier]=permission
        record={'key':KEY,'data':json.dumps(values),'version':saved['version']+1 if saved else 1,'updated':now()}
        if saved:db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key==KEY).values(**record))
        else:db.sa.execute(workspace_preferences.insert().values(**record))
        event(db,'company.period_permission_revoked' if body.revoke else 'company.period_permission_granted','company',identifier,before=before,after=permission)
    return period_status(dict(co),permission)
