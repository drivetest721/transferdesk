from datetime import datetime,timedelta,timezone
import pytest
from sqlalchemy import select
from backend.tests.test_admin import admin,company,account,batch,PASSWORD
from backend.tests.test_api import run_sync
from backend.app.auth import create_user
from backend.app.company_periods import business_expiry,period_status
from backend.app.services.reconciliation import process_run
from backend.app.database import notification_outbox,audit_events
from backend.app.inbox import visible_window

def window_company(admin):
    response=admin.post('/api/admin/companies',json={'code':'NGASW','name':'NGASW','details':{'posting_start_date':'2026-06-01','posting_end_date':'2026-06-30'}})
    assert response.status_code==201,response.text
    co=response.json();other=company(admin,'JSB')
    return co,account(admin,co),other,account(admin,other,'0143')

def test_business_permission_expiry_skips_weekends_and_invalidates_changed_window():
    friday=datetime(2026,11,6,9,tzinfo=timezone.utc)
    expiry=business_expiry(friday)
    assert expiry==datetime(2026,11,20,9,tzinfo=timezone.utc)
    co={'id':'c','code':'C','details':{'posting_start_date':'2026-06-01','posting_end_date':'2026-06-30'}}
    permission={'window':['2026-06-01','2026-06-30'],'expires_at':expiry.isoformat()}
    assert period_status(co,permission,friday)['permission_active']
    assert not period_status(co,permission,expiry)['matching_allowed']
    co['details']['posting_end_date']='2026-07-01'
    assert not period_status(co,permission,friday)['permission_active']

def test_closed_period_blocks_matching_until_reasoned_manager_permission(admin,monkeypatch):
    clock=datetime(2026,7,1,9,tzinfo=timezone.utc)
    monkeypatch.setattr('backend.app.company_periods.utc_now',lambda:clock)
    co,a,other,b=window_company(admin);data=batch(admin,co,a,other,b).json()
    response=admin.post('/api/runs',json={'import_id':data['id']})
    assert response.status_code==409 and '10-business-day' in response.text
    path=f'/api/admin/companies/{co["id"]}/period-permission'
    assert admin.post(path,json={'reason':'short','expected_version':1}).status_code==422
    permission=admin.post(path,json={'reason':'Customer approved the June cleanup.','expected_version':1})
    assert permission.status_code==200,permission.text
    assert permission.json()['permission_active']
    run=run_sync(admin,data)
    group=admin.get(f'/api/runs/{run}/transactions').json()['items'][0]
    review={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','note':'Period permission confirmed.','expected_version':0}
    assert admin.post(f'/api/runs/{run}/reviews',json=review).status_code==200
    assert admin.post(path,json={'reason':'Cleanup finished; close access again.','expected_version':1,'revoke':True}).status_code==200
    assert admin.post('/api/runs',json={'import_id':data['id']}).status_code==409
    assert admin.post(f'/api/runs/{run}/reviews',json={**review,'expected_version':1}).status_code==422
    with admin.app.state.storage.connection() as db:
        events=list(db.sa.execute(select(audit_events.c.action)).scalars())
    assert 'company.period_permission_granted' in events and 'company.period_permission_revoked' in events

def test_worker_rechecks_period_after_enqueue_and_reviewer_cannot_override(admin,monkeypatch):
    clock=[datetime(2026,6,15,9,tzinfo=timezone.utc)]
    monkeypatch.setattr('backend.app.company_periods.utc_now',lambda:clock[0])
    co,a,other,b=window_company(admin);data=batch(admin,co,a,other,b).json()
    queued=admin.post('/api/runs',json={'import_id':data['id']}).json()
    clock[0]=datetime(2026,7,1,9,tzinfo=timezone.utc)
    with pytest.raises(ValueError,match='closed'):process_run(admin.app.state.storage,admin.app.state.storage.get_run(queued['id']))
    create_user(admin.app.state.storage,'clerk','Clerk',PASSWORD,role='reviewer',team={'customer_ids':[co['customer_id']]})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'clerk','password':PASSWORD})
    assert admin.post(f'/api/admin/companies/{co["id"]}/period-permission',json={'reason':'Attempted reviewer override','expected_version':1}).status_code==403

def test_posting_date_validation_and_outside_date_approval_gate(admin,monkeypatch):
    assert admin.post('/api/admin/companies',json={'code':'BAD','name':'Bad','details':{'posting_start_date':'2026-06-01'}}).status_code==422
    assert admin.post('/api/admin/companies',json={'code':'BAD','name':'Bad','details':{'posting_start_date':'2026-07-01','posting_end_date':'2026-06-01'}}).status_code==422
    monkeypatch.setattr('backend.app.company_periods.utc_now',lambda:datetime(2026,6,15,tzinfo=timezone.utc))
    co,a,other,b=window_company(admin)
    from backend.app.company_periods import ensure_period_access
    with pytest.raises(ValueError,match='outside'):ensure_period_access(admin.app.state.storage,[co['code']],[(co['code'],'2026-05-31')])

def test_exception_conditions_and_actions_are_enforced_for_reviewer_and_manager(admin):
    co=company(admin);a=account(admin,co);other=company(admin,'JSB');b=account(admin,other,'0143')
    run=run_sync(admin,batch(admin,co,a,other,b).json());path=f'/api/runs/{run}/transactions'
    body={'name':'Large transfer check','source_account_id':a['id'],'target_account_id':b['id'],'action':'require_manager','condition':'amount_above','threshold':100,'expected_version':0}
    created=admin.post('/api/settings/bank-exceptions',json=body).json()['item'];code=created['code']
    row=admin.get(path).json()['items'][0]['source'];assert row['managerRequired'] and row['exceptionCodes']==[code]
    create_user(admin.app.state.storage,'clerk','Clerk',PASSWORD,role='reviewer',team={'customer_ids':[co['customer_id']]})
    review={'transaction_id':row['sourceId'],'candidate_id':row['id'],'decision':'Reviewed','note':'Checked with customer.','expected_version':0}
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'clerk','password':PASSWORD})
    response=admin.post(f'/api/runs/{run}/reviews',json=review)
    assert response.status_code==422 and 'Manager' in response.text
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'admin','password':PASSWORD})
    assert admin.post(f'/api/runs/{run}/reviews',json=review).status_code==200
    update='/api/settings/bank-exceptions/'+code
    assert admin.post(update,json={**body,'action':'block','expected_version':1}).status_code==200
    assert admin.post(f'/api/runs/{run}/reviews',json={**review,'expected_version':1}).status_code==422
    assert admin.post(update,json={**body,'action':'warn','condition':'amount_below','threshold':100,'expected_version':2}).status_code==200
    assert not admin.get(path).json()['items'][0]['source'].get('exceptionCodes')
    assert admin.post(update,json={**body,'action':'warn','condition':'description_contains','keyword':'CHECKING','expected_version':3}).status_code==200
    warning=admin.get(path).json()['items'][0]['source']
    assert warning['matchStatus']=='matched' and warning['exceptions'][0]['action']=='warn'
    assert admin.post(f'/api/runs/{run}/reviews',json={**review,'note':'','expected_version':1}).status_code==200

def test_inbox_two_month_window_archive_unread_and_recipient_isolation(admin):
    assert admin.post('/api/preferences/profile',json={'display_name':'Admin','email':'admin@example.test','expected_version':0}).status_code==200
    assert admin.post('/api/admin/notifications',json={'name':'New company','event_type':'company.created','recipients':['admin@example.test']}).status_code==201
    for code in ('ONE','TWO','THREE'):company(admin,code)
    storage=admin.app.state.storage
    with storage.connection() as db:
        ids=list(db.sa.execute(select(notification_outbox.c.id)).scalars())
        cutoff=datetime.fromisoformat(visible_window()[0])
        db.sa.execute(notification_outbox.update().where(notification_outbox.c.id==ids[0]).values(created=(cutoff-timedelta(seconds=1)).isoformat()))
        db.sa.execute(notification_outbox.update().where(notification_outbox.c.id==ids[1]).values(created=(cutoff+timedelta(hours=1)).isoformat()))
    initial=admin.get('/api/notifications').json();assert len(initial['items'])==2 and initial['unread']==2
    assert admin.get('/api/notifications/'+ids[0]).status_code==404
    identifier=ids[2]
    assert admin.post(f'/api/notifications/{identifier}/archive',json={}).status_code==200
    assert len(admin.get('/api/notifications').json()['items'])==1
    archived=admin.get('/api/notifications?archived=true').json();assert len(archived['items'])==1 and archived['unread']==1
    admin.post(f'/api/notifications/{identifier}/read',json={});admin.post(f'/api/notifications/{identifier}/unread',json={})
    assert not admin.get('/api/notifications/'+identifier).json()['read_at']
    admin.post(f'/api/notifications/{identifier}/unarchive',json={})
    assert len(admin.get('/api/notifications').json()['items'])==2
    create_user(storage,'other','Other',PASSWORD,role='viewer',email='other@example.test')
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'other','password':PASSWORD})
    for action in ('read','unread','archive','unarchive'):assert admin.post(f'/api/notifications/{identifier}/{action}',json={}).status_code==404

def test_notification_window_uses_kolkata_calendar_at_year_boundary():
    start,end=visible_window(datetime(2026,1,1,tzinfo=timezone.utc))
    assert start=='2025-11-30T18:30:00+00:00'
    assert end=='2026-01-31T18:30:00+00:00'
