"""Company/account registry and pause gates. Historical results are never rewritten."""
import json
import uuid
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .database import companies,accounts,customers
from .storage import now
from .audit import event


def resolve_customer(db,identifier=None):
    if identifier:
        record=db.sa.execute(select(customers).where(customers.c.id==identifier)).mappings().first()
        if not record or record['status']!='active':raise HTTPException(422,'Choose an active customer')
        return identifier
    records=db.sa.execute(select(customers)).mappings().all()
    if len(records)>1:raise HTTPException(422,'Choose the customer for this company')
    if records:return resolve_customer(db,records[0]['id'])
    identifier='00000000000000000000000000000001'
    db.sa.execute(customers.insert().values(id=identifier,name='Existing customer',pseudoname='',contact_name='',email='',status='active',version=1,created=now(),updated=now()))
    return identifier


def save_customer(storage,request,identifier=None):
    values=request.model_dump(exclude={'expected_version'})
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        before=None
        if identifier:
            before=db.sa.execute(select(customers).where(customers.c.id==identifier).with_for_update()).mappings().first()
            if not before:raise HTTPException(404,'Customer not found')
            if before['version']!=request.expected_version:raise HTTPException(409,'Customer changed. Refresh before saving.')
            record={**dict(before),**values,'version':before['version']+1,'updated':now()}
            db.sa.execute(customers.update().where(customers.c.id==identifier).values(**record))
        else:
            identifier=uuid.uuid4().hex
            record={**values,'id':identifier,'status':'active','version':1,'created':now(),'updated':now()}
            db.sa.execute(customers.insert().values(**record))
        event(db,'customer.updated' if before else 'customer.created','customer',identifier,before=dict(before) if before else None,after=record)
    return record


def protect_account_number(number,last_four):
    normalized=number.replace(' ','').replace('-','')
    if not normalized.endswith(last_four):raise HTTPException(422,'The full bank number must end with the registered last four digits')
    from .bank_security import encrypt_number
    return encrypt_number(normalized)


def reveal_account_number(storage,identifier):
    from .bank_security import decrypt_number
    with storage.connection() as db:
        record=db.sa.execute(select(accounts).where(accounts.c.id==identifier)).mappings().first()
        if not record:raise HTTPException(404,'Bank account not found')
        event(db,'bank_account.number_revealed','bank_account',identifier,details={'last_four':record['last_four']})
        return {'account_number':decrypt_number(record['account_number_encrypted']) if record['account_number_encrypted'] else None}


def company_public(row):
    value=dict(row);value['aliases']=json.loads(value['aliases']);value['details']=json.loads(value.get('details') or '{}');value['details'].setdefault('inhouse_manager',value['details'].get('manager',''));value['display_name']=value.get('pseudoname') or value['name'];return value


def account_public(row,company):
    value=dict(row);value['account_number_present']=bool(value.pop('account_number_encrypted',None));value['details']=json.loads(value.get('details') or '{}');value['display_name']=value.get('pseudoname') or value['name'];value.update(company_code=company['code'],company_name=company.get('pseudoname') or company['name'],customer_id=company.get('customer_id'),
        effective_active=value['status']=='active' and company['status']=='active' and company.get('customer_active',True),
        paused_by_company=company['status']!='active')
    return value


def list_registry(storage):
    with storage.connection() as db:
        clients=[dict(r) for r in db.sa.execute(select(customers).order_by(customers.c.name)).mappings()]
        cos=[dict(r) for r in db.sa.execute(select(companies).order_by(companies.c.name)).mappings()]
        banks=[dict(r) for r in db.sa.execute(select(accounts).order_by(accounts.c.name)).mappings()]
    from .access import current
    scope=current()
    if scope is not None:
        clients=[c for c in clients if c['id'] in scope['customers']]
        cos=[c for c in cos if c['id'] in scope['companies']]
        banks=[a for a in banks if a['company_id'] in scope['companies']]
    client_lookup={c['id']:c for c in clients}
    for co in cos:
        client=client_lookup.get(co.get('customer_id'));co['customer_name']=client['name'] if client else 'Unassigned';co['customer_pseudoname']=client.get('pseudoname','') if client else '';co['customer_active']=bool(client and client['status']=='active')
    lookup={c['id']:c for c in cos}
    return {'customers':clients,'companies':[company_public(c) for c in cos],
            'accounts':[account_public(a,lookup[a['company_id']]) for a in banks]}


def validate_aliases(db,values,exclude=None):
    claimed={str(x).strip().casefold() for x in [values['code'],values['name'],values.get('legal_name'),*values['aliases']] if x and str(x).strip()}
    for row in db.sa.execute(select(companies)).mappings():
        if row['id']==exclude:continue
        if values.get('customer_id') and row.get('customer_id')!=values['customer_id']:continue
        existing={x.casefold() for x in [row['code'],row['name'],row['legal_name'],*json.loads(row['aliases'])] if x}
        if claimed & existing:raise HTTPException(409,'This company code, name or alias is already in use')


def create_company(storage,request):
    values=request.model_dump();values['aliases']=list(dict.fromkeys(a.strip() for a in values['aliases'] if a.strip()))
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        values['customer_id']=resolve_customer(db,values.get('customer_id'))
        validate_aliases(db,values)
        values['details']=json.dumps(values['details'])
        record={**values,'id':uuid.uuid4().hex,'aliases':json.dumps(values['aliases']),
                'status':'active','pause_reason':None,'version':1,'created':now(),'updated':now()}
        try:db.sa.execute(companies.insert().values(**record))
        except IntegrityError:raise HTTPException(409,'Company code already exists')
        event(db,'company.created','company',record['id'],after=company_public(record))
    return company_public(record)


def update_company(storage,identifier,request):
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        old=db.sa.execute(select(companies).where(companies.c.id==identifier).with_for_update()).mappings().first()
        if not old:raise HTTPException(404,'Company not found')
        if old['version']!=request.expected_version:raise HTTPException(409,'Company changed. Refresh before saving.')
        changes=request.model_dump(exclude={'expected_version'});validate_aliases(db,{**dict(old),**changes},identifier)
        values={**changes,'details':json.dumps(changes['details']),'aliases':json.dumps(changes['aliases']),'updated':now(),'version':old['version']+1}
        db.sa.execute(companies.update().where(companies.c.id==identifier).values(**values))
        record={**dict(old),**values};event(db,'company.updated','company',identifier,before=company_public(old),after=company_public(record))
    return company_public(record)


def create_account(storage,company_id,request):
    with storage.connection(immediate=True) as db:
        co=db.sa.execute(select(companies).where(companies.c.id==company_id).with_for_update()).mappings().first()
        if not co:raise HTTPException(404,'Company not found')
        if co['status']!='active':raise HTTPException(409,'Resume the company before adding an account')
        values=request.model_dump();number=values.pop('account_number',None);status=values.pop('initial_status','active');values['details']=json.dumps(values['details'])
        if number:values['account_number_encrypted']=protect_account_number(number,values['last_four'])
        record={**values,'id':uuid.uuid4().hex,'company_id':company_id,'status':status,
                'pause_reason':None,'version':1,'created':now(),'updated':now()}
        try:db.sa.execute(accounts.insert().values(**record))
        except IntegrityError:raise HTTPException(409,'This bank account suffix is already registered for the company')
        event(db,'bank_account.created','bank_account',record['id'],after=account_public(record,co))
    return account_public(record,co)


def update_account(storage,identifier,request):
    with storage.connection(immediate=True) as db:
        old=db.sa.execute(select(accounts).where(accounts.c.id==identifier).with_for_update()).mappings().first()
        if not old:raise HTTPException(404,'Bank account not found')
        if old['version']!=request.expected_version:raise HTTPException(409,'Bank account changed. Refresh before saving.')
        changes=request.model_dump(exclude={'expected_version'});number=changes.pop('account_number',None);changes['details']=json.dumps(changes['details'])
        if number:changes['account_number_encrypted']=protect_account_number(number,old['last_four'])
        values={**changes,'updated':now(),'version':old['version']+1}
        db.sa.execute(accounts.update().where(accounts.c.id==identifier).values(**values))
        record={**dict(old),**values};event(db,'bank_account.updated','bank_account',identifier,before=dict(old),after=record)
        co=db.sa.execute(select(companies).where(companies.c.id==record['company_id'])).mappings().one()
    return account_public(record,co)


def change_status(storage,entity_type,identifier,request):
    table=customers if entity_type=='customer' else companies if entity_type=='company' else accounts
    with storage.connection(immediate=True) as db:
        old=db.sa.execute(select(table).where(table.c.id==identifier).with_for_update()).mappings().first()
        if not old:raise HTTPException(404,'Record not found')
        if old['version']!=request.expected_version:raise HTTPException(409,'Record changed. Refresh before saving.')
        values={'status':request.status,'pause_reason':request.reason if request.status=='paused' else None,
                'version':old['version']+1,'updated':now()}
        db.sa.execute(table.update().where(table.c.id==identifier).values(**values))
        record={**dict(old),**values};event(db,f'{entity_type}.{request.status}',entity_type,identifier,before=company_public(old) if entity_type=='company' else dict(old),after=company_public(record) if entity_type=='company' else record,
                                       details={'reason':request.reason})
    return company_public(record) if entity_type=='company' else record


def prepare_manifest(storage,manifest):
    registry=list_registry(storage)
    by_code={c['code']:c for c in registry['companies']}
    by_id={a['id']:a for a in registry['accounts']}
    for code in {manifest.focus_company,*[f.company for f in manifest.files]}:
        co=by_code.get(code)
        if not co:raise HTTPException(422,f'Add company {code} in Administration before importing')
        if co['status']!='active' or not co['customer_active']:raise HTTPException(409,f'Company {code} or its customer is inactive')
    focus_customer=by_code[manifest.focus_company]['customer_id']
    if any(by_code[f.company]['customer_id']!=focus_customer for f in manifest.files):raise HTTPException(422,'Do not mix companies from different customers in one import')
    seen_banks=set()
    for f in manifest.files:
        if f.bank_account_id in seen_banks:raise HTTPException(422,'Only one raw transaction file per bank account is allowed in a check')
        seen_banks.add(f.bank_account_id)
        if f.role=='coa':continue
        if not f.bank_account_id:raise HTTPException(422,'Choose a registered bank account for each transaction file')
        account=by_id.get(f.bank_account_id)
        if not account or account['company_code']!=f.company:raise HTTPException(422,'The bank account does not belong to the selected company')
        if account['account_type']!='Bank':raise HTTPException(422,'Choose a bank account, not a credit card, for raw bank imports')
        if not account['effective_active']:raise HTTPException(409,f'Bank account {account["last_four"]} is paused')
        f.account=account['last_four'];f.account_type=account['account_type']
        f.currency=account['currency'] or '';f.ownership_verified=account['ownership_verified']
    return {**registry,'companies':[c for c in registry['companies'] if c['customer_id']==focus_customer],'accounts':[a for a in registry['accounts'] if a['customer_id']==focus_customer]}


def validate_batch_active(storage,batch):
    if not batch.get('registry_enforced'):
        if getattr(storage,'registry_required',False):
            raise ValueError('Reimport older files with registered company/account settings before starting a new run')
        return
    registry=list_registry(storage);companies_by_code={c['code']:c for c in registry['companies']};banks={a['id']:a for a in registry['accounts']}
    for f in batch['files']:
        co=companies_by_code.get(f['company'])
        if not co or co['status']!='active' or not co.get('customer_active',True):raise ValueError(f'Company {f["company"]} is paused or unavailable')
        if co['version']!=f.get('company_version'):
            raise ValueError(f'Company {f["company"]} settings changed. Reimport the files before starting a new run.')
        if f['role']!='coa':
            account=banks.get(f.get('bank_account_id'))
            if not account or not account['effective_active']:raise ValueError(f'Account {f.get("account")} is paused or unavailable')
            if account['version']!=f.get('account_version'):
                raise ValueError(f'Account {f.get("account")} settings changed. Reimport the files before starting a new run.')


def validate_loaded_accounts(storage,batch,engine):
    if not batch.get('registry_enforced'):return
    registry=list_registry(storage);banks={(a['company_code'],a['last_four']):a for a in registry['accounts']}
    for t in engine.transactions:
        if t['account_type']!='Bank':continue
        account=banks.get((t['company'],t['account']))
        if not account or not account['effective_active']:
            raise ValueError(f'Bank account {t["company"]} {t["account"]} is not active in Administration')
