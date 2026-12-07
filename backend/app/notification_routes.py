from datetime import datetime
from .pagination import snapshot_before
import json
import re
import uuid
from fastapi import APIRouter,Request,HTTPException,Query
from pydantic import BaseModel,Field,ConfigDict,model_validator
from typing import Literal
from sqlalchemy import select,func
from .database import notification_rules,notification_outbox,companies,customers
from .admin_routes import admin,read_admin
from .storage import now
from .audit import event
from .notifications import EVENTS,METRICS,smtp_status,render_email

router=APIRouter(prefix='/api/admin/notifications')


class Condition(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    metric:Literal['event','missing_count','suggestion_count','maximum_amount','transaction_amount']='event'
    operator:Literal['gt','gte','lt','lte','eq','ne']='gte'
    threshold:float=0


class RuleBody(BaseModel):
    notes:str=Field(default='',max_length=5000)
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=160,pattern=r'^[^\r\n]+$')
    active:bool=True
    customer_id:str|None=None
    company_id:str|None=None
    event_type:str
    condition:Condition=Field(default_factory=Condition)
    recipients:list[str]=Field(min_length=1,max_length=20)
    subject:str=Field(default='Transfer Desk: {rule}',min_length=1,max_length=200,pattern=r'^[^\r\n]+$')
    expected_version:int|None=None

    @model_validator(mode='after')
    def valid_rule(self):
        if self.event_type not in {*EVENTS,'*'}:raise ValueError('Choose a supported event')
        for address in self.recipients:
            if len(address)>254 or not re.fullmatch(r'[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+',address):raise ValueError('Enter valid recipient email addresses')
        self.recipients=list(dict.fromkeys(self.recipients))
        if self.condition.metric in ('missing_count','suggestion_count','maximum_amount') and self.event_type!='run.completed':raise ValueError('Run metrics require the Matching completed event')
        if self.condition.metric=='transaction_amount' and self.event_type!='review.saved':raise ValueError('Transaction amount requires the Transaction review changed event')
        return self


def public_rule(row):
    value=dict(row)
    for k in ('condition','recipients'):value[k]=json.loads(value[k])
    return value


@router.get('')
def rules(request:Request):
    storage=read_admin(request)
    with storage.connection() as db:items=[public_rule(r) for r in db.sa.execute(select(notification_rules).order_by(notification_rules.c.name)).mappings()]
    from .access import rule_allowed
    items=[r for r in items if rule_allowed(storage,r['id'])]
    return {'items':items,'events':EVENTS,'metrics':METRICS,'delivery':smtp_status()}


def save_rule(storage,body,identifier=None):
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        if body.customer_id and not db.sa.execute(select(customers.c.id).where(customers.c.id==body.customer_id)).first():raise HTTPException(422,'Customer not found')
        if body.company_id:
            company=db.sa.execute(select(companies).where(companies.c.id==body.company_id)).mappings().first()
            if not company or body.customer_id and company['customer_id']!=body.customer_id:raise HTTPException(422,'Choose a company belonging to the selected customer')
        before=db.sa.execute(select(notification_rules).where(notification_rules.c.id==identifier)).mappings().first() if identifier else None
        if identifier and not before:raise HTTPException(404,'Notification rule not found')
        if before and before['version']!=body.expected_version:raise HTTPException(409,'Rule changed. Reload before saving.')
        values=body.model_dump(exclude={'expected_version'});values.update(condition=json.dumps(values['condition']),recipients=json.dumps(values['recipients']),
            id=identifier or uuid.uuid4().hex,version=before['version']+1 if before else 1,created=before['created'] if before else now(),updated=now())
        if before:db.sa.execute(notification_rules.update().where(notification_rules.c.id==identifier).values(**values))
        else:db.sa.execute(notification_rules.insert().values(**values))
        event(db,'notification_rule.updated' if before else 'notification_rule.created','notification_rule',values['id'],before=public_rule(before) if before else None,after=public_rule(values))
    return public_rule(values)


@router.post('',status_code=201)
def create(request:Request,body:RuleBody):return save_rule(admin(request),body)


@router.post('/preview')
def preview(request:Request,body:RuleBody):
    admin(request)
    context={'company':'Example company','actor':request.state.user['username'],'time':now(),'event':EVENTS.get(body.event_type,'Example event'),
             'outcome':'success','reference':'PREVIEW ONLY','missing_count':6,'suggestion_count':12,'maximum_amount':12500,'transaction_amount':12500}
    subject,html,text=render_email(body.model_dump(),context)
    return {'subject':subject,'html':html,'text':text,'preview_only':True}


@router.post('/{identifier}')
def update(identifier:str,request:Request,body:RuleBody):return save_rule(admin(request),body,identifier)


@router.get('/deliveries')
def deliveries(request:Request,page:int=Query(1,ge=1),before:datetime|None=None):
    storage=read_admin(request);before=snapshot_before(before)
    with storage.connection() as db:
        records=[dict(r) for r in db.sa.execute(select(notification_outbox).where(notification_outbox.c.created<=before.isoformat()).order_by(notification_outbox.c.created.desc(),notification_outbox.c.id.desc())).mappings()]
    from .access import notification_allowed
    visible=[r for r in records if notification_allowed(storage,r['id'])]
    total=len(visible);items=visible[(page-1)*50:page*50]
    for item in items:item.pop('html_body');item.pop('text_body');item['recipients']=json.loads(item['recipients'])
    return {'items':items,'total':total,'delivery':smtp_status(),'snapshot_before':before.isoformat()}


@router.get('/deliveries/{identifier}/preview')
def delivery_preview(identifier:str,request:Request):
    storage=read_admin(request)
    from .access import notification_allowed
    if not notification_allowed(storage,identifier):raise HTTPException(404,'Notification not found')
    with storage.connection() as db:row=db.sa.execute(select(notification_outbox).where(notification_outbox.c.id==identifier)).mappings().first()
    if not row:raise HTTPException(404,'Notification not found')
    return {'subject':row['subject'],'html':row['html_body']}


@router.post('/deliveries/{identifier}/retry')
def retry(identifier:str,request:Request):
    storage=admin(request)
    with storage.connection(immediate=True) as db:
        row=db.sa.execute(select(notification_outbox).where(notification_outbox.c.id==identifier).with_for_update()).mappings().first()
        if not row:raise HTTPException(404,'Notification not found')
        if row['status'] in ('sent','sending'):raise HTTPException(409,'This notification was already sent or is being sent')
        db.sa.execute(notification_outbox.update().where(notification_outbox.c.id==identifier).values(status='pending',attempts=0,next_attempt=now(),last_error=None))
        event(db,'notification.retry_requested','notification',identifier)
    return {'message':'Queued for delivery' if smtp_status()['configured'] else 'Waiting for SMTP configuration'}
