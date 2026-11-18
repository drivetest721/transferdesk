"""Request-scoped customer authorization. Missing assignments deny customer access."""
import json
from fastapi import HTTPException
from sqlalchemy import select
from .database import companies,accounts,customers
from .audit import context

def current():return context.get().get('customer_scope')

def build(storage,user):
    if user['role'] in ('manager','developer'):return None
    assigned=set(json.loads(user.get('team_details') or '{}').get('customer_ids',[]))
    with storage.connection() as db:
        clients=set(db.sa.execute(select(customers.c.id).where(customers.c.id.in_(assigned))).scalars())
        cos={r['id']:dict(r) for r in db.sa.execute(select(companies.c.id,companies.c.code,companies.c.customer_id)).mappings()}
        banks=dict(db.sa.execute(select(accounts.c.id,accounts.c.company_id)).all())
    allowed={key for key,c in cos.items() if c['customer_id'] in clients}
    return {'user_id':user['id'],'customers':clients,'companies':allowed,'codes':{cos[key]['code'] for key in allowed},
            'all_companies':cos,'banks':banks}

def customer(identifier):
    scope=current()
    if scope is not None and identifier not in scope['customers']:raise HTTPException(403,'This customer is not assigned to your account. Ask a Manager or Developer for access.')

def company(identifier):
    scope=current()
    if scope is None:return
    if identifier not in scope['companies'] and identifier not in scope['codes']:raise HTTPException(403,'This company belongs to a customer you cannot access.')

def bank(identifier):
    scope=current()
    if scope is not None:company(scope['banks'].get(identifier,''))

def batch(value):
    if current() is None:return
    if value.get('focus_company'):company(value['focus_company'])
    for f in value.get('files',[]):company(f.get('company_id') or f.get('company',''))

def entity(storage,kind,identifier):
    scope=current()
    if scope is None:return
    if kind=='customer':customer(identifier)
    elif kind=='company':company(identifier)
    elif kind in ('account','bank_account'):bank(identifier)
    elif kind=='user' and identifier!=scope['user_id']:raise HTTPException(403,'This user record is outside your access.')
    elif kind=='transfer':
        run=storage.get_run(identifier.partition(':')[0])
        if not run:raise HTTPException(404,'Matching result not found')
    elif kind=='notification_rule':
        from .database import notification_rules
        with storage.connection() as db:rule=db.sa.execute(select(notification_rules).where(notification_rules.c.id==identifier)).mappings().first()
        if not rule:raise HTTPException(404,'Notification rule not found')
        if rule['company_id']:company(rule['company_id'])
        elif rule['customer_id']:customer(rule['customer_id'])
        else:raise HTTPException(403,'Global notification rules are administrator-only.')
    elif kind=='bank_exception':
        from .preferences import workspace
        rule=next((r for r in workspace(storage,'bank_exceptions',[])['value'] if r['code']==identifier),None)
        if not rule:raise HTTPException(404,'Exception not found')
        bank(rule['source_account_id']);bank(rule['target_account_id'])

def shares_customer(user):
    scope=current()
    return scope is None or user['id']==scope['user_id'] or user['role'] in ('manager','developer') or bool(set(json.loads(user.get('team_details') or '{}').get('customer_ids',[]))&scope['customers'])

def notification_allowed(storage,identifier):
    if current() is None:return True
    from .database import notification_outbox,audit_events
    with storage.connection() as db:
        row=db.sa.execute(select(notification_outbox).where(notification_outbox.c.id==identifier)).mappings().first()
        audit=db.sa.execute(select(audit_events).where(audit_events.c.id==row['event_id'])).mappings().first() if row else None
    return bool(audit and visible(storage,dict(audit)))

def rule_allowed(storage,identifier):
    try:entity(storage,'notification_rule',identifier);return True
    except HTTPException:return False

def entity_customers(storage,kind,identifier):
    with storage.connection() as db:
        cos={r['id']:dict(r) for r in db.sa.execute(select(companies.c.id,companies.c.code,companies.c.customer_id)).mappings()}
        banks=dict(db.sa.execute(select(accounts.c.id,accounts.c.company_id)).all())
    if kind=='customer':return {identifier}
    if kind=='company':return {cos[identifier]['customer_id']} if identifier in cos else set()
    if kind in ('account','bank_account'):return {cos[banks[identifier]]['customer_id']} if identifier in banks else set()
    if kind=='transfer':
        run=storage.get_run(identifier.partition(':')[0])
        value=json.loads(run['config']).get('_source_snapshot') or storage.get_import(run['import_id']) if run else {}
        codes={value.get('focus_company'),*[f.get('company') for f in value.get('files',[])]}
        return {c['customer_id'] for c in cos.values() if c['code'] in codes}
    if kind=='notification_rule':
        from .database import notification_rules
        with storage.connection() as db:rule=db.sa.execute(select(notification_rules).where(notification_rules.c.id==identifier)).mappings().first()
        return ({rule['customer_id']} if rule and rule['customer_id'] else {cos[rule['company_id']]['customer_id']} if rule and rule['company_id'] in cos else set())
    if kind=='bank_exception':
        from .preferences import workspace
        rule=next((r for r in workspace(storage,'bank_exceptions',[])['value'] if r['code']==identifier),{})
        return {cos[banks[rule[k]]]['customer_id'] for k in ('source_account_id','target_account_id') if rule.get(k) in banks}
    return set()

def visible(storage,record):
    """Filter mixed audit records without exposing another customer's metadata."""
    scope=current()
    if scope is None:return True
    from .activity import record_companies
    values=[]
    for key in ('transaction','before','after','details','before_data','after_data'):
        value=record.get(key)
        if isinstance(value,str):
            try:value=json.loads(value)
            except (ValueError,TypeError):pass
        values.append(value)
    codes={key:r['code'] for key,r in scope['all_companies'].items()}
    related=record_companies(values,codes)
    kind=record.get('entity_type');identifier=record.get('entity_id')
    try:
        if kind in ('customer','company','account','bank_account'):entity(storage,kind,identifier);return not related or related<=scope['codes']
        if kind=='transfer':entity(storage,kind,identifier);return True
        if kind in ('import','run'):
            value=storage.get_import(identifier) if kind=='import' else storage.get_run(identifier)
            return bool(value)
        if record.get('run_id') and record['run_id']!='null':
            if not storage.get_run(record['run_id']):return False
        if related:return related<=scope['codes']
    except HTTPException:return False
    return record.get('actor_id')==scope['user_id'] or record.get('entity_id')==scope['user_id']
