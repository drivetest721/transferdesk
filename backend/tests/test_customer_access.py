from fastapi.testclient import TestClient
from backend.tests.test_admin import admin,account,PASSWORD
from backend.tests.test_transfer_scope import matching_run


def setup_customers(client):
    result=[]
    for name in ('Alpha','Beta'):
        customer=client.post('/api/admin/customers',json={'name':name}).json()
        cos=[client.post('/api/admin/companies',json={'code':name+str(i),'name':name+str(i),'customer_id':customer['id']}).json() for i in (1,2)]
        banks=[account(client,cos[0],'5354'),account(client,cos[1],'0143')]
        run=matching_run(client,cos[0]['code'],cos,banks)
        result.append((customer,cos,banks,run))
    return result


def login(client,username):
    client.post('/api/auth/logout')
    assert client.post('/api/auth/login',json={'username':username,'password':PASSWORD}).status_code==200


def test_customer_scope_blocks_direct_ids_lists_exports_notes_and_raw_open(admin):
    (a,ac,ab,ar),(b,bc,bb,br)=setup_customers(admin)
    foreign_import=admin.app.state.storage.get_run(br)['import_id']
    foreign_row=admin.get('/api/transactions',params={'customer_id':b['id']}).json()['items'][0]
    member=admin.post('/api/admin/users',json={'username':'limited','display_name':'Limited','password':PASSWORD,'role':'reviewer','team':{'customer_ids':[a['id']]}}).json()
    login(admin,'limited')
    registry=admin.get('/api/registry').json()
    assert {r['id'] for r in registry['customers']}=={a['id']}
    assert {r['id'] for r in registry['companies']}=={r['id'] for r in ac}
    assert {r['id'] for r in registry['accounts']}=={r['id'] for r in ab}
    assert [r['id'] for r in admin.get('/api/runs').json()['items']]==[ar]
    for path in [f'/api/runs/{br}',f'/api/imports/{foreign_import}',f'/api/runs/{br}/transactions',f'/api/runs/{br}/export.xlsx',f'/api/qbo/companies/{bc[0]["id"]}',f'/api/notes?entity_type=company&entity_id={bc[0]["id"]}',f'/api/transfers?customer_id={b["id"]}',f'/api/transactions?customer_id={b["id"]}']:
        response=admin.get(path);assert response.status_code==403,(path,response.text)
    assert admin.post('/api/transactions/'+foreign_row['id']+'/opened',json={}).status_code==403
    assert set(admin.get('/api/settings/company-periods').json()['items'])=={r['code'] for r in ac}
    assert len(admin.get('/api/settings/intercompany-accounts').json()['value'])==1
    assert set(admin.get('/api/registry/bank-activity').json()['items'])=={r['id'] for r in ab}
    assert admin.get('/api/storage-metrics').json()['restricted']
    events=admin.get('/api/activity').json()['items']
    assert all(not (e.get('transaction') or {}).get('company','').startswith('Beta') for e in events)
    assert admin.post('/api/admin/users/'+member['id']+'/details',json={'display_name':'Limited','team':{'customer_ids':[b['id']]},'expected_version':1}).status_code==403


def test_unassigned_user_sees_no_customer_data_and_cannot_self_assign(admin):
    (a,_,_,run),_=setup_customers(admin)
    admin.post('/api/admin/users',json={'username':'unassigned','display_name':'Unassigned','password':PASSWORD,'role':'viewer'})
    login(admin,'unassigned')
    assert admin.get('/api/registry').json()=={'customers':[],'companies':[],'accounts':[]}
    assert admin.get('/api/runs').json()['items']==[]
    assert admin.get('/api/runs/'+run).status_code==403
    assert admin.get('/api/transactions',params={'customer_id':a['id']}).status_code==403
    assert admin.post('/api/preferences/profile',json={'customer_ids':[a['id']]}).status_code==403


def test_assignment_change_revokes_session_then_new_login_sees_new_scope(admin):
    (a,_,_,ar),(b,_,_,br)=setup_customers(admin)
    member=admin.post('/api/admin/users',json={'username':'reassigned','display_name':'Reassigned','password':PASSWORD,'role':'reviewer','team':{'customer_ids':[a['id']]}}).json()
    with TestClient(admin.app) as limited:
        assert limited.post('/api/auth/login',json={'username':'reassigned','password':PASSWORD}).status_code==200
        assert limited.get('/api/runs/'+ar).status_code==200
        updated=admin.post('/api/admin/users/'+member['id']+'/details',json={'display_name':member['display_name'],'email':'','team':{**member['team'],'customer_ids':[b['id']]},'expected_version':member['version']})
        assert updated.status_code==200,updated.text
        assert limited.get('/api/registry').status_code==401
        assert limited.post('/api/auth/login',json={'username':'reassigned','password':PASSWORD}).status_code==200
        assert limited.get('/api/runs/'+ar).status_code==403
        assert limited.get('/api/runs/'+br).status_code==200


def test_manager_and_developer_always_have_all_customers(admin):
    (a,_,_,_),(b,_,_,_)=setup_customers(admin)
    assert len(admin.get('/api/registry').json()['customers'])==2
    response=admin.post('/api/admin/users',json={'username':'developer-all','display_name':'Developer','password':PASSWORD,'role':'developer','team':{'customer_ids':[a['id']]}})
    assert response.status_code==201,response.text
    login(admin,'developer-all')
    assert {r['id'] for r in admin.get('/api/registry').json()['customers']}=={a['id'],b['id']}


def test_revoked_customer_cannot_receive_old_mentions_or_run_queued_work(admin):
    import pytest
    from backend.app.services.reconciliation import process_run
    (a,ac,_,ar),(b,_,_,_)=setup_customers(admin)
    member=admin.post('/api/admin/users',json={'username':'queued-reviewer','display_name':'Queued Reviewer','password':PASSWORD,'role':'reviewer','team':{'customer_ids':[a['id']]}}).json()
    assert admin.post('/api/notes',json={'entity_type':'company','entity_id':ac[0]['id'],'body':'@Queued Reviewer verify the customer.','mention_ids':[member['id']]}).status_code==200
    import_id=admin.app.state.storage.get_run(ar)['import_id']
    with TestClient(admin.app) as limited:
        limited.post('/api/auth/login',json={'username':'queued-reviewer','password':PASSWORD})
        notice=limited.get('/api/notifications').json()['items'][0]['id']
        queued=limited.post('/api/runs',json={'import_id':import_id})
        assert queued.status_code==202,queued.text
        assert admin.post('/api/admin/users/'+member['id']+'/details',json={'display_name':member['display_name'],'email':'','team':{**member['team'],'customer_ids':[b['id']]},'expected_version':1}).status_code==200
        limited.post('/api/auth/login',json={'username':'queued-reviewer','password':PASSWORD})
        assert limited.get('/api/notifications').json()['items']==[]
        assert limited.get('/api/notifications/'+notice).status_code==404
    with pytest.raises(ValueError,match='no longer has access'):
        process_run(admin.app.state.storage,admin.app.state.storage.get_run(queued.json()['id']))
