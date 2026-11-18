"""Event-triggered, escaped HTML emails with a transactional outbox and SMTP worker."""
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from email.message import EmailMessage
from html import escape
import json
import os
import smtplib
import uuid
from sqlalchemy import select,or_
from .database import notification_rules,notification_outbox,companies,accounts,imports,runs
from .storage import now

EVENTS={'auth.login':'User signed in','auth.login_failed':'Sign-in failed','customer.created':'Customer added','customer.updated':'Customer edited',
        'company.created':'Company added','company.updated':'Company edited','company.paused':'Company paused',
        'bank_account.created':'Bank account added','bank_account.updated':'Bank account edited','bank_account.paused':'Bank account paused',
        'bank_account.inactive':'Bank account inactive','bank_account.closed':'Bank account closed',
        'import.invalid':'Import validation failed','run.completed':'Matching completed','run.failed':'Matching failed','review.saved':'Transaction review changed'}
METRICS={'event':'Every matching event','missing_count':'Missing counterpart count','suggestion_count':'Suggestion row count',
         'maximum_amount':'Largest transaction amount (absolute)','transaction_amount':'Reviewed transaction amount (absolute)'}


def smtp_config():
    # Support both common .env conventions as complete configuration groups.
    prefix='SMTP_' if os.environ.get('SMTP_HOST','').strip() else 'MAIL_'
    def value(smtp,mail,default=''):
        return os.environ.get(prefix+(smtp if prefix=='SMTP_' else mail),default).strip()
    ssl=value('SSL','SSL','false').lower() in ('true','1','yes')
    return {'host':value('HOST','SERVER'),'port':int(value('PORT','PORT','465' if ssl else '587')),
            'user':value('USER','USERNAME'),'password':os.environ.get(prefix+('PASSWORD'),''),
            'sender':value('FROM','FROM'),'ssl':ssl,'tls':value('STARTTLS','TLS','true').lower() in ('true','1','yes')}


def smtp_status():
    config=smtp_config()
    return {'configured':bool(config['host'] and config['sender']),
            'sender':config['sender'],'transport':'SMTP','automatic_delivery':True}


def event_context(db,event):
    details=json.loads(event.get('details') or '{}');after=json.loads(event.get('after_data') or '{}')
    context={'actor':event['actor_name'],'time':event['time'],'event':EVENTS.get(event['action'],event['action']),
             'action':event['action'],'company':'All companies','company_id':None,'customer_id':None,
             'outcome':event['outcome'],'reference':event['request_id'] or event['id']}
    co_id=None
    if event['entity_type']=='company':co_id=event['entity_id']
    elif event['entity_type']=='customer':context['customer_id']=event['entity_id']
    elif event['entity_type']=='bank_account':
        co_id=db.sa.execute(select(accounts.c.company_id).where(accounts.c.id==event['entity_id'])).scalar_one_or_none()
    run_id=event['entity_id'] if event['entity_type']=='run' else details.get('run_id')
    if run_id:
        imported=db.sa.execute(select(imports.c.data).join(runs,runs.c.import_id==imports.c.id).where(runs.c.id==run_id)).scalar_one_or_none()
        if imported:
            batch=json.loads(imported);co_id=db.sa.execute(select(companies.c.id).where(companies.c.code==batch['focus_company'])).scalar_one_or_none()
    if co_id:
        co=db.sa.execute(select(companies).where(companies.c.id==co_id)).mappings().first()
        if co:context.update(company=co['pseudoname'] or co['name'],company_id=co['id'],customer_id=co['customer_id'])
    transaction=details.get('transaction') or {}
    context['transaction_amount']=abs(Decimal(str(transaction['amount']))) if transaction.get('amount') is not None else None
    statuses=details.get('statuses',{})
    context['missing_count']=details.get('missing_count',statuses.get('account_identified_missing_transaction',0)+statuses.get('unresolved',0)) if event['action']=='run.completed' else None
    context['suggestion_count']=statuses.get('suggested') if event['action']=='run.completed' else None
    context['maximum_amount']=details.get('maximum_amount')
    return context


def condition_matches(condition,context):
    if condition['metric']=='event':return True
    actual=context.get(condition['metric'])
    if actual is None:return False
    left,right=Decimal(str(actual)),Decimal(str(condition['threshold']))
    return {'gt':left>right,'gte':left>=right,'lt':left<right,'lte':left<=right,'eq':left==right,'ne':left!=right}[condition['operator']]


def render_email(rule,context):
    condition=json.loads(rule['condition']) if isinstance(rule['condition'],str) else rule['condition']
    metric=condition['metric'];actual=context.get(metric)
    summary='The configured event occurred.' if metric=='event' else f"{METRICS[metric]}: {actual} {condition['operator']} {condition['threshold']}"
    subject=rule['subject'].replace('{rule}',rule['name']).replace('{company}',context['company']).replace('{event}',context['event'])
    subject=subject[:200]
    fields=[('Rule',rule['name']),('Event',context['event']),('Company',context['company']),('Who',context['actor']),
            ('When (UTC)',datetime.fromisoformat(context['time'].replace('Z','+00:00')).astimezone(timezone.utc).strftime('%d %b %Y - %a, %I:%M:%S %p')),('Condition',summary),('Outcome',context['outcome']),('Reference',context['reference'])]
    rows=''.join(f'<tr><td style="padding:12px;border-bottom:1px solid #e3e8eb;color:#5f707b;width:150px">{escape(k)}</td><td style="padding:12px;border-bottom:1px solid #e3e8eb">{escape(str(v))}</td></tr>' for k,v in fields)
    html=f'''<!doctype html><html><body style="margin:0;background:#f3f6f3;font-family:Arial,sans-serif;color:#263b30"><table role="presentation" style="width:100%;padding:28px"><tr><td><table role="presentation" style="max-width:680px;margin:auto;width:100%;background:white;border:1px solid #dce6db;border-radius:8px"><tr><td style="padding:26px;background:#237c1d;color:white;font-size:24px;font-weight:bold">Transfer Desk notification</td></tr><tr><td style="padding:26px"><h1 style="font-size:22px;margin-top:0">{escape(rule['name'])}</h1><p style="font-size:16px;line-height:1.7">Your notification condition has been met.</p><table style="width:100%;border-collapse:collapse;font-size:15px">{rows}</table><p style="font-size:14px;color:#687a6f;line-height:1.7;margin-top:24px">This notification reports a recorded event. It does not post or approve a QuickBooks transaction. Amounts use the source units; no currency conversion is assumed.</p></td></tr></table></td></tr></table></body></html>'''
    text='Transfer Desk notification\n\n'+'\n'.join(f'{k}: {v}' for k,v in fields)
    return subject,html,text


def enqueue_for_event(db,event):
    if event['action'] not in EVENTS:return
    rules=db.sa.execute(select(notification_rules).where(notification_rules.c.active==True,
        notification_rules.c.event_type.in_([event['action'],'*']))).mappings().all()
    if not rules:return
    context=event_context(db,event)
    for rule in rules:
        if rule['customer_id'] and rule['customer_id']!=context['customer_id']:continue
        if rule['company_id'] and rule['company_id']!=context['company_id']:continue
        condition=json.loads(rule['condition'])
        if not condition_matches(condition,context):continue
        subject,html,text=render_email(rule,context)
        for recipient in json.loads(rule['recipients']):
            if db.sa.execute(select(notification_outbox.c.id).where(notification_outbox.c.rule_id==rule['id'],notification_outbox.c.event_id==event['id'],notification_outbox.c.recipient_key==recipient)).first():continue
            db.sa.execute(notification_outbox.insert().values(id=uuid.uuid4().hex,rule_id=rule['id'],event_id=event['id'],recipient_key=recipient,
                recipients=json.dumps([recipient]),subject=subject,html_body=html,text_body=text,status='pending' if smtp_status()['configured'] else 'waiting_configuration',
                attempts=0,last_error=None,next_attempt=now(),created=now(),sent_at=None))


def send_email(row):
    config=smtp_config()
    message=EmailMessage();message['From']=config['sender'];message['To']=row['recipient_key'];message['Subject']=row['subject']
    message['Message-ID']=f'<{row["id"]}@transfer-desk.local>';message.set_content(row['text_body']);message.add_alternative(row['html_body'],subtype='html')
    factory=smtplib.SMTP_SSL if config['ssl'] else smtplib.SMTP
    with factory(config['host'],config['port'],timeout=20) as client:
        if not config['ssl'] and config['tls']:client.starttls()
        if config['user']:client.login(config['user'],config['password'])
        refused=client.send_message(message)
        if refused:raise RuntimeError('Recipient was rejected by the mail server')


def deliver_one(storage):
    if not smtp_status()['configured']:return False
    with storage.connection(immediate=True) as db:
        statement=select(notification_outbox).join(notification_rules,notification_rules.c.id==notification_outbox.c.rule_id).where(notification_rules.c.active==True,notification_outbox.c.status.in_(['pending','waiting_configuration','failed']),
            notification_outbox.c.attempts<5,or_(notification_outbox.c.next_attempt==None,notification_outbox.c.next_attempt<=now())).order_by(notification_outbox.c.created).limit(1).with_for_update(skip_locked=storage.mysql)
        row=db.sa.execute(statement).mappings().first()
        if not row:return False
        row=dict(row);db.sa.execute(notification_outbox.update().where(notification_outbox.c.id==row['id']).values(status='sending',attempts=row['attempts']+1))
    from .audit import event
    try:
        send_email(row)
        with storage.connection() as db:
            db.sa.execute(notification_outbox.update().where(notification_outbox.c.id==row['id']).values(status='sent',sent_at=now(),last_error=None))
            event(db,'notification.sent','notification',row['id'],details={'rule_id':row['rule_id'],'recipient':row['recipient_key']})
    except Exception as exc:
        with storage.connection() as db:
            db.sa.execute(notification_outbox.update().where(notification_outbox.c.id==row['id']).values(status='failed',last_error=type(exc).__name__+': delivery failed',
                next_attempt=(datetime.now(timezone.utc)+timedelta(seconds=60*2**row['attempts'])).isoformat()))
            event(db,'notification.failed','notification',row['id'],details={'rule_id':row['rule_id'],'error_type':type(exc).__name__},outcome='failure')
    return True
