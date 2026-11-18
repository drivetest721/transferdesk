from datetime import datetime,timedelta,timezone
from backend.tests.test_admin import admin,company,account
from backend.app.audit import event


def test_activity_company_filter_accepts_list_scalar_and_nested_audit_records(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    bank=account(admin,a)
    with admin.app.state.storage.connection() as db:
        event(db,'settings.intercompany_accounts.updated','settings','intercompany_accounts',
              after=[{'company_a':a['id'],'company_b':b['id'],'account_a':'Due from JSB','account_b':'Due to NGASW'}])
        event(db,'settings.scalar.updated','settings','scalar',before='old',after=5)
        event(db,'bank_account.active','bank_account',bank['id'],details={'reason':'Verified source bank'})
    response=admin.get('/api/activity',params={'company':'NGASW','days':0,'page':1,'before':datetime.now(timezone.utc).isoformat()})
    assert response.status_code==200,response.text
    items=response.json()['items']
    pair=next(e for e in items if e.get('entity_id')=='intercompany_accounts')
    assert isinstance(pair['after'],list)
    assert any(e.get('entity_id')==bank['id'] for e in items)
    assert admin.get('/api/activity',params={'company':'JSB'}).status_code==200
    assert admin.get('/api/activity').status_code==200


def test_activity_before_is_a_stable_pagination_cutoff(admin):
    co=company(admin,'NGASW')
    cutoff=datetime.now(timezone.utc)
    with admin.app.state.storage.connection() as db:
        event(db,'company.updated','company',co['id'],after={'code':'NGASW'})
    response=admin.get('/api/activity',params={'company':'NGASW','before':(cutoff-timedelta(seconds=1)).isoformat()})
    assert response.status_code==200
    assert response.json()['items']==[]
    assert admin.get('/api/activity',params={'before':'not-a-date'}).status_code==422


def test_activity_cutoff_accepts_legacy_timestamp_without_timezone(admin):
    co=company(admin,'NGASW')
    from backend.app.database import audit_events
    with admin.app.state.storage.connection() as db:
        db.sa.execute(audit_events.update().where(audit_events.c.entity_id==co['id']).values(time='2026-06-10T12:00:00'))
    response=admin.get('/api/activity',params={'company':'NGASW','before':'2026-06-11T00:00:00Z'})
    assert response.status_code==200,response.text
    assert response.json()['total']==1


def test_activity_all_companies_respects_selected_customer(admin):
    co=company(admin,'NGASW')
    customer=admin.post('/api/admin/customers',json={'name':'Other customer'})
    assert customer.status_code==201,customer.text
    other=admin.post('/api/admin/companies',json={'code':'OTHERCO','name':'Other company','customer_id':customer.json()['id']})
    assert other.status_code==201,other.text
    data=admin.get('/api/activity',params={'customer_id':co['customer_id']}).json()
    assert any(e.get('entity_id')==co['id'] for e in data['items'])
    assert not any(e.get('entity_id') in (other.json()['id'],customer.json()['id']) for e in data['items'])
