import json
import os
from unittest.mock import patch
from cryptography.fernet import Fernet
from sqlalchemy import select
from backend.tests.test_admin import admin,company,PASSWORD
from backend.app.database import accounts,audit_events,notification_outbox
from backend.app.notifications import deliver_one,condition_matches,enqueue_for_event


def test_bank_numbers_encrypted_masked_and_reveals_audited(admin,monkeypatch):
    monkeypatch.setenv('QBO_BANK_DATA_KEY',Fernet.generate_key().decode())
    co=company(admin)
    response=admin.post(f'/api/admin/companies/{co["id"]}/accounts',json={
        'name':'Operating checking','pseudoname':'Payroll','bank_name':'Bank','last_four':'0143',
        'account_number':'123456780143','details':{'feed_type':'manual','manager':'Alex','qbo_account_id':'42'}})
    assert response.status_code==201,response.text
    bank=response.json()
    assert bank['display_name']=='Payroll' and bank['account_number_present']
    assert '123456780143' not in admin.get('/api/registry').text
    with admin.app.state.storage.connection() as db:
        encrypted=db.sa.execute(select(accounts.c.account_number_encrypted)).scalar_one()
        assert encrypted!='123456780143'
        assert Fernet(os.environ['QBO_BANK_DATA_KEY']).decrypt(encrypted.encode()).decode()=='123456780143'
    revealed=admin.get(f'/api/admin/accounts/{bank["id"]}/number')
    assert revealed.json()['account_number']=='123456780143'
    assert revealed.headers['cache-control']=='no-store'
    bad=admin.post(f'/api/admin/companies/{co["id"]}/accounts',json={'name':'Wrong','bank_name':'Bank','last_four':'9999','account_number':'123456780143'})
    assert bad.status_code==422
    with admin.app.state.storage.connection() as db:
        logs=[dict(r) for r in db.sa.execute(select(audit_events)).mappings()]
    assert any(r['action']=='bank_account.number_revealed' for r in logs)
    assert '123456780143' not in json.dumps(logs)
    admin.post('/api/admin/users',json={'username':'clerk','display_name':'Clerk','role':'reviewer','password':PASSWORD})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'clerk','password':PASSWORD})
    assert admin.get(f'/api/admin/accounts/{bank["id"]}/number').status_code==403


def test_customers_metadata_context_and_pause(admin):
    first=admin.post('/api/admin/customers',json={'name':'First customer','pseudoname':'First'}).json()
    second=admin.post('/api/admin/customers',json={'name':'Second customer'}).json()
    assert admin.post('/api/admin/companies',json={'code':'N','name':'N'}).status_code==422
    co=admin.post('/api/admin/companies',json={'customer_id':first['id'],'code':'N','name':'Legal company','pseudoname':'North',
        'details':{'company_type':'LLC','summary':'Construction','manager':'Alex','handled_by':'Sam','tools':[{'name':'QBO','status':'planned'}]}}).json()
    assert co['display_name']=='North' and co['details']['manager']=='Alex'
    assert admin.get('/api/registry').json()['companies'][0]['customer_name']=='First customer'
    assert admin.post(f'/api/admin/customers/{first["id"]}/status',json={'status':'paused','reason':'On hold','expected_version':1}).status_code==200
    assert not admin.get('/api/registry').json()['companies'][0]['customer_active']
    assert first['id']!=second['id']


def test_notification_scope_outbox_idempotence_pause_and_html(admin,monkeypatch):
    monkeypatch.delenv('SMTP_HOST',raising=False);monkeypatch.delenv('SMTP_FROM',raising=False);monkeypatch.delenv('MAIL_SERVER',raising=False)
    body={'name':'Company <added>','event_type':'company.created','recipients':['manager@example.test'],
          'condition':{'metric':'event'},'subject':'Notice: {company}'}
    created=admin.post('/api/admin/notifications',json=body)
    assert created.status_code==201,created.text
    rule=created.json();co=company(admin)
    storage=admin.app.state.storage
    with storage.connection() as db:
        row=dict(db.sa.execute(select(notification_outbox)).mappings().one())
        event=dict(db.sa.execute(select(audit_events).where(audit_events.c.action=='company.created')).mappings().one())
        enqueue_for_event(db,event)
        assert len(db.sa.execute(select(notification_outbox)).all())==1
    assert row['status']=='waiting_configuration'
    assert '&lt;added&gt;' in row['html_body'] and '<added>' not in row['html_body']
    assert not deliver_one(storage)
    paused=admin.post('/api/admin/notifications/'+rule['id'],json={**body,'active':False,'expected_version':1})
    assert paused.status_code==200
    monkeypatch.setenv('SMTP_HOST','smtp.example.test');monkeypatch.setenv('SMTP_FROM','desk@example.test')
    with patch('backend.app.notifications.send_email') as send:
        assert not deliver_one(storage);send.assert_not_called()
        assert admin.post('/api/admin/notifications/'+rule['id'],json={**body,'active':True,'expected_version':2}).status_code==200
        assert deliver_one(storage);send.assert_called_once()
        assert not deliver_one(storage)
    assert admin.get('/api/admin/notifications/deliveries').json()['items'][0]['status']=='sent'
    assert admin.post('/api/admin/notifications/deliveries/'+row['id']+'/retry',json={}).status_code==409
    assert admin.post('/api/admin/notifications',json={**body,'event_type':'auth.login','condition':{'metric':'missing_count'}}).status_code==422
    activity=admin.get('/api/activity').json()['items']
    assert any(e['action']=='Auth Login' for e in activity)
    assert any(e.get('after',{} ) and e['after'].get('name')==co['name'] for e in activity)


def test_notification_numeric_conditions_and_failed_delivery(admin,monkeypatch):
    assert condition_matches({'metric':'transaction_amount','operator':'gte','threshold':200},{'transaction_amount':200})
    assert not condition_matches({'metric':'missing_count','operator':'gt','threshold':5},{'missing_count':5})
    monkeypatch.setenv('SMTP_HOST','smtp.example.test');monkeypatch.setenv('SMTP_FROM','desk@example.test')
    admin.post('/api/admin/notifications',json={'name':'Login','event_type':'auth.login','recipients':['admin@example.test']})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'admin','password':PASSWORD})
    with patch('backend.app.notifications.send_email',side_effect=RuntimeError('private SMTP credential')):
        assert deliver_one(admin.app.state.storage)
    row=admin.get('/api/admin/notifications/deliveries').json()['items'][0]
    assert row['status']=='failed' and row['attempts']==1
    assert 'private' not in row['last_error']
