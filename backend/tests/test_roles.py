import pytest
from fastapi.testclient import TestClient
from backend.tests.test_admin import admin,PASSWORD,company,account,batch
from backend.tests.test_api import run_sync
from backend.app.auth import create_user


@pytest.mark.parametrize('role,write_status,admin_status,logs_status',[
    ('viewer',403,200,403),('reviewer',404,403,403),('manager',404,200,403),('developer',404,200,200)])
def test_role_permissions_enforced_on_api(admin,role,write_status,admin_status,logs_status):
    create_user(admin.app.state.storage,'person','Person',PASSWORD,role=role)
    admin.post('/api/auth/logout')
    assert admin.post('/api/auth/login',json={'username':'person','password':PASSWORD}).json()['role']==role
    assert admin.get('/api/registry').status_code==200
    assert admin.get('/api/admin/users').status_code==admin_status
    assert admin.get('/api/admin/request-logs').status_code==logs_status
    assert admin.post('/api/runs/nonexistent/reviews',json={'transaction_id':'t','candidate_id':'c','decision':'Reviewed','note':'','expected_version':0}).status_code==write_status
    assert admin.post('/api/runs',json={'import_id':'nonexistent'}).status_code==(403 if role=='viewer' else 404)
    assert admin.post('/api/preferences/profile',json={'display_name':'Person updated','expected_version':0}).status_code==(403 if role=='viewer' else 200)


def test_role_changes_revoke_sessions_are_audited_and_versioned(admin):
    member=admin.post('/api/admin/users',json={'username':'viewer','display_name':'Viewer','password':PASSWORD,'role':'viewer'}).json()
    with TestClient(admin.app) as viewer:
        assert viewer.post('/api/auth/login',json={'username':'viewer','password':PASSWORD}).status_code==200
        path=f'/api/admin/users/{member["id"]}/role'
        result=admin.post(path,json={'role':'reviewer','expected_version':1})
        assert result.status_code==200,result.text
        assert viewer.get('/api/auth/me').status_code==401
        assert admin.post(path,json={'role':'manager','expected_version':1}).status_code==409
        assert admin.post(path,json={'role':'developer','expected_version':2}).status_code==200
        assert admin.post('/api/admin/users',json={'username':'dev','display_name':'Dev','password':PASSWORD,'role':'developer'}).status_code==201
    events=admin.get('/api/admin/audit?action=user.role_changed').json()['items']
    assert any(e['before_data']['role']=='viewer' and e['after_data']['role']=='reviewer' for e in events)
    own=admin.get('/api/auth/me').json()
    assert admin.post(f'/api/admin/users/{own["id"]}/role',json={'role':'viewer','expected_version':own['version']}).status_code==200
    assert admin.get('/api/auth/me').status_code==401


def test_viewer_can_read_and_export_but_cannot_change_review(admin):
    co=company(admin);bank=account(admin,co);other=company(admin,'JSB');other_bank=account(admin,other,'0143')
    run=run_sync(admin,batch(admin,co,bank,other,other_bank).json())
    create_user(admin.app.state.storage,'reader','Reader',PASSWORD,role='viewer',team={'customer_ids':[co['customer_id']]})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'reader','password':PASSWORD})
    assert admin.get(f'/api/runs/{run}/transactions').status_code==200
    assert admin.get(f'/api/runs/{run}/export.xlsx').status_code==200
    assert admin.get('/api/activity/export.xlsx').status_code==404
    assert admin.post(f'/api/runs/{run}/reviews',json={}).status_code==403


def test_manager_can_change_own_role_when_another_manager_remains(admin):
    own=admin.get('/api/auth/me').json()
    assert admin.post(f'/api/admin/users/{own["id"]}/role',json={'role':'viewer','expected_version':own['version']}).status_code==409
    create_user(admin.app.state.storage,'second-manager','Second Manager',PASSWORD,role='manager')
    own=admin.get('/api/auth/me').json()
    result=admin.post(f'/api/admin/users/{own["id"]}/role',json={'role':'reviewer','expected_version':own['version']})
    assert result.status_code==200,result.text
    assert result.json()['role']=='reviewer'
    assert admin.get('/api/auth/me').status_code==401
    assert admin.post('/api/auth/login',json={'username':'admin','password':PASSWORD}).json()['role']=='reviewer'
    assert admin.get('/api/admin/users').status_code==403


def test_team_email_uses_email_username_only_when_contact_email_is_empty(admin):
    create_user(admin.app.state.storage,'person@example.com','Person',PASSWORD,role='reviewer')
    member=next(m for m in admin.get('/api/admin/users').json()['items'] if m['username']=='person@example.com')
    assert member['email']=='person@example.com'
    result=admin.post(f'/api/admin/users/{member["id"]}/details',json={'display_name':'Person','email':'contact@example.com','expected_version':member['version'],'team':member['team']})
    assert result.status_code==200,result.text
    assert result.json()['email']=='contact@example.com'
