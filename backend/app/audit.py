from contextvars import ContextVar
import json
import uuid
from .database import audit_events
from .storage import now

context=ContextVar('audit_context',default={})
SENSITIVE={'password','current_password','new_password','confirm_password','password_hash','token','token_hash','content','data','result_data','config','database_url','account_number','account_number_encrypted','smtp_password','access_token','refresh_token','tokens_encrypted','client_secret','authorization_code','state_hash','session_hash'}


def clean(value):
    if isinstance(value,dict):return {k:clean(v) for k,v in value.items() if k not in SENSITIVE}
    if isinstance(value,(list,tuple)):return [clean(v) for v in value]
    return value


def event(db,action,entity_type,entity_id=None,before=None,after=None,details=None,outcome='success'):
    actor=context.get()
    values={'id':uuid.uuid4().hex,'time':now(),'request_id':actor.get('request_id'),'actor_id':actor.get('user_id'),
            'actor_name':actor.get('username','system'),'action':action,'entity_type':entity_type,
            'entity_id':entity_id,'outcome':outcome,'before_data':json.dumps(clean(before),default=str) if before is not None else None,
            'after_data':json.dumps(clean(after),default=str) if after is not None else None,
            'details':json.dumps(clean(details),default=str) if details is not None else None,'ip_address':actor.get('ip')}
    db.sa.execute(audit_events.insert().values(**values))
    from .notifications import enqueue_for_event
    enqueue_for_event(db,values)
    return values['id']
