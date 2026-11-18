import json
from fastapi.testclient import TestClient
from sqlalchemy import select
from backend.tests.test_admin import admin,PASSWORD
from backend.app.database import users,audit_events,request_logs

def member(client,name='managed',**values):
    result=client.post('/api/admin/users',json={'username':name,'display_name':'Managed user','password':PASSWORD,'role':'reviewer',**values})
    assert result.status_code==201,result.text
    return result.json()

def login(client,username,password=PASSWORD):
    result=client.post('/api/auth/login',json={'username':username,'password':password})
    assert result.status_code==200,result.text
    return result.json()


def test_anonymous_session_check_is_not_an_authentication_error(admin):
    admin.post('/api/auth/logout')
    assert admin.get('/api/auth/session').json()=={'authenticated':False,'user':None}
    assert admin.get('/api/auth/me').status_code==401


def test_managed_password_change_enforced_sessions_revoked_and_audited(admin):
    person=member(admin,must_change_password=True)
    admin.post('/api/auth/logout');assert login(admin,'managed')['must_change_password']
    assert admin.get('/api/registry').status_code==403
    assert admin.get('/api/auth/session').json()['user']['must_change_password']
    new='A-new-private-user-password-123'
    assert admin.post('/api/auth/password',json={'current_password':PASSWORD,'new_password':new,'confirm_password':'wrong-long-confirmation'}).status_code==422
    assert admin.post('/api/auth/password',json={'current_password':'wrong','new_password':new,'confirm_password':new}).status_code==422
    response=admin.post('/api/auth/password',json={'current_password':PASSWORD,'new_password':new,'confirm_password':new});assert response.status_code==200,response.text
    assert admin.get('/api/auth/me').status_code==401
    assert not login(admin,'managed',new)['must_change_password']
    assert admin.get('/api/registry').status_code==200
    with admin.app.state.storage.connection() as db:
        event=db.sa.execute(select(audit_events).where(audit_events.c.action=='auth.password_changed')).mappings().one()
        assert PASSWORD not in json.dumps(dict(event)) and new not in json.dumps(dict(event))
        assert db.sa.execute(select(request_logs.c.actor_id).where(request_logs.c.route=='/api/auth/login',request_logs.c.status==200).order_by(request_logs.c.time.desc())).scalars().first()==person['id']


def test_admin_reset_invalidates_old_sessions_and_requires_new_password(admin):
    person=member(admin)
    peer=TestClient(admin.app);peer.cookies.update(admin.cookies);login(peer,'managed')
    temp='Temporary-reset-password-123'
    body={'new_password':temp,'confirm_password':temp,'reason':'User requested a local reset','expected_version':person['version']}
    result=admin.post(f"/api/admin/users/{person['id']}/password",json=body);assert result.status_code==200,result.text
    assert result.json()['must_change_password'] and 'password_hash' not in result.text
    assert peer.get('/api/auth/me').status_code==401
    assert peer.post('/api/auth/login',json={'username':'managed','password':PASSWORD}).status_code==401
    assert login(peer,'managed',temp)['must_change_password']
    assert peer.get('/api/registry').status_code==403
    assert admin.post(f"/api/admin/users/{person['id']}/password",json=body).status_code==409


def test_archive_and_restore_preserve_user_identity_and_block_sign_in(admin):
    person=member(admin)
    body={'reason':'Account no longer needed','expected_version':person['version']}
    response=admin.post(f"/api/admin/users/{person['id']}/archive",json=body);assert response.status_code==200,response.text
    archived=response.json();assert archived['status']=='archived'
    assert admin.post('/api/auth/login',json={'username':'managed','password':PASSWORD}).status_code==401
    assert admin.post(f"/api/admin/users/{person['id']}/status",json={'status':'active','reason':'Resume account','expected_version':archived['version']}).status_code==409
    restored=admin.post(f"/api/admin/users/{person['id']}/restore",json={**body,'expected_version':archived['version']}).json()
    assert restored['id']==person['id'] and restored['status']=='paused'
    assert admin.post(f"/api/admin/users/{person['id']}/status",json={'status':'active','reason':'Access reviewed','expected_version':restored['version']}).status_code==200
    assert login(admin,'managed')['id']==person['id']


def test_self_archive_and_reset_protected_and_password_spaces_preserved(admin):
    own=admin.get('/api/auth/me').json()
    assert admin.post(f"/api/admin/users/{own['id']}/archive",json={'reason':'Test archive attempt','expected_version':own['version']}).status_code==409
    assert admin.post(f"/api/admin/users/{own['id']}/password",json={'new_password':PASSWORD,'confirm_password':PASSWORD,'reason':'Reset attempt','expected_version':own['version']}).status_code==409
    significant='  A-long-space-sensitive-password  '
    member(admin,'space-user',password=significant)
    assert login(admin,'space-user',significant)['username']=='space-user'


def test_viewer_can_change_own_password_but_not_manage_other_accounts(admin):
    person=member(admin,'view',role='viewer')
    admin.post('/api/auth/logout');login(admin,'view')
    assert admin.post(f"/api/admin/users/{person['id']}/archive",json={'reason':'No access','expected_version':1}).status_code==403
    assert admin.post('/api/auth/password',json={'current_password':PASSWORD,'new_password':'Viewer-new-private-password-123','confirm_password':'Viewer-new-private-password-123'}).status_code==200


def test_password_validation_never_reflects_password_inputs(admin):
    value='Sensitive123'
    response=admin.post('/api/auth/password',json={'current_password':value,'new_password':'x','confirm_password':'x'})
    assert response.status_code==422 and value not in response.text and '"input"' not in response.text
