from backend.tests.test_admin import admin,company,PASSWORD


def test_team_information_saved_validated_versioned_and_audited(admin):
    co=company(admin)
    body={'username':'reviewer','display_name':'Alex Lee','password':PASSWORD,'role':'reviewer','email':'alex@example.test',
          'team':{'assignment_mode':'selected','company_ids':[co['id']],'posting_mode':'limited','posting_limit_cents':5000000,'posting_currency':'USD','job_title':'Senior accountant'}}
    response=admin.post('/api/admin/users',json=body)
    assert response.status_code==201,response.text
    member=response.json();assert member['email']=='alex@example.test' and member['team']['company_ids']==[co['id']]
    details={'display_name':'Alex Lee','email':'new@example.test','team':member['team'],'expected_version':member['version']}
    changed=admin.post('/api/admin/users/'+member['id']+'/details',json=details)
    assert changed.status_code==200,changed.text
    assert changed.json()['version']==2
    assert admin.post('/api/admin/users/'+member['id']+'/details',json=details).status_code==409
    records=admin.get('/api/admin/users').json();assert not records['qbo_posting_enabled'] and not records['company_assignments_enforce_access']
    assert next(p for p in records['items'] if p['username']=='admin')['last_sign_in']
    event=admin.get('/api/admin/audit?action=user.details_updated').json()['items'][0]
    assert event['before_data']['email']=='alex@example.test' and event['after_data']['email']=='new@example.test'
    bad={**body,'username':'bad','team':{**body['team'],'company_ids':['missing']}}
    assert admin.post('/api/admin/users',json=bad).status_code==422
    assert admin.post('/api/admin/users',json={**body,'username':'badmail','email':'invalid'}).status_code==422


def test_viewer_has_no_posting_allowance_and_role_downgrade_normalizes_it(admin):
    member=admin.post('/api/admin/users',json={'username':'reviewer','display_name':'Reviewer','password':PASSWORD,'role':'reviewer','team':{'posting_mode':'unlimited'}}).json()
    changed=admin.post('/api/admin/users/'+member['id']+'/role',json={'role':'viewer','expected_version':1})
    assert changed.status_code==200
    assert changed.json()['team']['posting_mode']=='none'
    assert admin.post('/api/admin/users',json={'username':'viewer','display_name':'Viewer','password':PASSWORD,'role':'viewer','team':{'posting_mode':'limited','posting_limit_cents':10000}}).status_code==422
    assert admin.post('/api/admin/users',json={'username':'limit','display_name':'Limit','password':PASSWORD,'role':'reviewer','team':{'posting_mode':'limited'}}).status_code==422


def test_team_email_and_profile_email_share_one_value_and_detect_stale_changes(admin):
    current=admin.get('/api/auth/me').json();personal=admin.get('/api/preferences').json()
    edit=admin.post('/api/admin/users/'+current['id']+'/details',json={'display_name':'Workspace Admin','email':'admin@example.test','team':current['team'],'expected_version':current['version']})
    assert edit.status_code==200,edit.text
    assert admin.get('/api/preferences').json()['profile']['email']=='admin@example.test'
    stale={'display_name':'Old value','email':'old@example.test','expected_version':personal['version'],'expected_user_version':personal['profile']['user_version']}
    assert admin.post('/api/preferences/profile',json=stale).status_code==409
    fresh=admin.get('/api/preferences').json()
    result=admin.post('/api/preferences/profile',json={'display_name':'Updated profile','email':'profile@example.test','expected_version':fresh['version'],'expected_user_version':fresh['profile']['user_version']})
    assert result.status_code==200,result.text
    assert next(p for p in admin.get('/api/admin/users').json()['items'] if p['id']==current['id'])['email']=='profile@example.test'


def test_reviewers_cannot_edit_team_details(admin):
    member=admin.post('/api/admin/users',json={'username':'reviewer','display_name':'Reviewer','password':PASSWORD,'role':'reviewer'}).json()
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'reviewer','password':PASSWORD})
    assert admin.post('/api/admin/users/'+member['id']+'/details',json={'display_name':'New','email':'new@example.test','team':member['team'],'expected_version':1}).status_code==403
