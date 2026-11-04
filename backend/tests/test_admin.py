from io import BytesIO
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from backend.app.main import create_app
from backend.app.database import uploaded_files,observations,candidates,audit_events,request_logs
from backend.tests.test_api import run_sync

PASSWORD='A-long-admin-password-123'


@pytest.fixture
def admin(tmp_path):
    with TestClient(create_app(tmp_path,start_worker=False)) as client:
        assert client.get('/api/auth/setup-status').json()['needs_setup']
        assert client.post('/api/auth/bootstrap',json={'username':'admin','display_name':'Workspace Admin','password':PASSWORD}).status_code==201
        assert client.post('/api/auth/login',json={'username':'admin','password':PASSWORD}).status_code==200
        yield client


def company(client,code='NGASW'):
    response=client.post('/api/admin/companies',json={'code':code,'name':code+' Company','aliases':['NGA SW'] if code=='NGASW' else []})
    assert response.status_code==201,response.text
    return response.json()


def account(client,co,suffix='5354'):
    response=client.post(f'/api/admin/companies/{co["id"]}/accounts',json={'name':'Checking '+suffix,'bank_name':'Bank','last_four':suffix,'ownership_verified':True})
    assert response.status_code==201,response.text
    return response.json()


def batch(client,co,bank,other,other_bank):
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'role':'raw','bank_account_id':bank['id']},{'company':other['code'],'role':'raw','bank_account_id':other_bank['id']}]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('source.csv','Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx0143,-200.00\n')),
        ('files',('other.csv','Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx5354,200.00\n'))])
    return response


def test_bootstrap_auth_roles_logout_and_credentials_not_logged(admin):
    assert admin.post('/api/auth/bootstrap',json={'username':'second','display_name':'Second','password':PASSWORD}).status_code==409
    assert admin.get('/api/auth/me').json()['role']=='manager'
    assert admin.post('/api/admin/users',json={'username':'bookkeeper','display_name':'Accountant','password':PASSWORD,'role':'reviewer'}).status_code==201
    admin.post('/api/auth/logout')
    assert admin.get('/api/registry').status_code==401
    assert admin.post('/api/auth/login',json={'username':'bookkeeper','password':PASSWORD}).status_code==200
    assert admin.get('/api/registry').status_code==200
    assert admin.post('/api/admin/companies',json={'code':'X','name':'X'}).status_code==403
    assert admin.get('/api/admin/audit').status_code==403
    with admin.app.state.storage.connection() as db:
        log=json.dumps([dict(r) for r in db.sa.execute(select(audit_events)).mappings()])
        assert PASSWORD not in log and 'password_hash' not in log
        assert db.sa.execute(select(func.count()).select_from(request_logs)).scalar_one()>0


def test_company_and_account_crud_pause_resume_version_and_aliases(admin):
    co=company(admin);bank=account(admin,co,'0143')
    assert bank['last_four']=='0143'
    duplicate=admin.post('/api/admin/companies',json={'code':'OTHER','name':'Other','aliases':['NGA SW']})
    assert duplicate.status_code==409
    assert admin.post(f'/api/admin/companies/{co["id"]}/accounts',json={'name':'Duplicate','bank_name':'Other','last_four':'0143'}).status_code==409
    paused=admin.post(f'/api/admin/companies/{co["id"]}/status',json={'status':'paused','reason':'Temporarily inactive','expected_version':1})
    assert paused.status_code==200,paused.text
    registry=admin.get('/api/registry').json();assert not registry['accounts'][0]['effective_active'];assert registry['accounts'][0]['status']=='active'
    assert admin.post(f'/api/admin/companies/{co["id"]}/status',json={'status':'active','reason':'Resume','expected_version':1}).status_code==409
    assert admin.post(f'/api/admin/companies/{co["id"]}/status',json={'status':'active','reason':'Resume','expected_version':2}).status_code==200
    assert admin.get('/api/registry').json()['accounts'][0]['effective_active']
    changed=admin.post(f'/api/admin/accounts/{bank["id"]}',json={'name':'Renamed','bank_name':'Bank','currency':'USD','ownership_verified':True,'expected_version':1})
    assert changed.status_code==200
    assert admin.post(f'/api/admin/accounts/{bank["id"]}',json={'name':'X','bank_name':'Bank','last_four':'9999','expected_version':2}).status_code==422


def test_paused_account_blocks_import_and_already_validated_run_but_history_survives(admin):
    co=company(admin);bank=account(admin,co);other=company(admin,'JSB');other_bank=account(admin,other,'0143')
    imported=batch(admin,co,bank,other,other_bank);assert imported.json()['status']=='validated',imported.text
    completed=run_sync(admin,imported.json())
    assert admin.get(f'/api/runs/{completed}/transactions').status_code==200
    paused=admin.post(f'/api/admin/accounts/{bank["id"]}/status',json={'status':'paused','reason':'Statement investigation','expected_version':1})
    assert paused.status_code==200
    assert batch(admin,co,bank,other,other_bank).status_code==409
    assert admin.post('/api/runs',json={'import_id':imported.json()['id']}).status_code==409
    assert admin.get(f'/api/runs/{completed}/export.xlsx').status_code==200


def test_registry_cannot_be_bypassed_and_all_run_data_is_in_database(admin):
    co=company(admin);bank=account(admin,co);other=company(admin,'JSB');other_bank=account(admin,other,'0143')
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','bank_account_id':other_bank['id']}]}
    assert admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('bad.csv','Date,Description,Amount\n2026-06-10,Transfer,-1\n'))]).status_code==422
    imported=batch(admin,co,bank,other,other_bank).json();completed=run_sync(admin,imported)
    storage=admin.app.state.storage
    with storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(uploaded_files)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(observations)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(candidates)).scalar_one()==1
    run=storage.get_run(completed)
    from pathlib import Path
    Path(run['result_path']).unlink()
    assert admin.get(f'/api/runs/{completed}/transactions').json()['total']==1
    staged=storage.get_import(imported['id'])
    Path(staged['files'][0]['path']).unlink();storage.restore_files(staged)
    assert Path(staged['files'][0]['path']).exists()


def test_csrf_self_pause_and_persistent_failed_login_audit(admin):
    own=admin.get('/api/auth/me').json()
    assert admin.post(f'/api/admin/users/{own["id"]}/status',json={'status':'paused','reason':'Test','expected_version':1}).status_code==409
    assert admin.post('/api/admin/companies',json={'code':'X','name':'X'},headers={'Origin':'https://untrusted.example'}).status_code==403
    admin.post('/api/auth/logout')
    for _ in range(5):assert admin.post('/api/auth/login',json={'username':'admin','password':'wrong'}).status_code==401
    assert admin.post('/api/auth/login',json={'username':'admin','password':'wrong'}).status_code==429


def test_registered_description_account_is_identified_without_its_raw_file(admin):
    co=company(admin);bank=account(admin,co);other=company(admin,'JSB');account(admin,other,'0143')
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','bank_account_id':bank['id']}]}
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv','Date,Description,Amount\n2026-06-02,Transfer from CHECKING xxx0143,200.00\n'))])
    assert response.json()['status']=='validated',response.text
    run=run_sync(admin,response.json())
    row=admin.get('/api/runs/'+run+'/transactions').json()['items'][0]['source']
    assert row['otherCompany']=='JSB' and row['otherAccount']=='0143'
    assert row['otherAmount'] is None and row['matchStatus']=='account_identified_missing_transaction'


def test_raw_source_account_cannot_be_relabelled_by_wrong_account_selection(admin):
    co=company(admin);bank=account(admin,co)
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','bank_account_id':bank['id']}]}
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('wrong.csv','Date,Account,Description,Amount\n2026-06-10,5504,Transfer from CHECKING xxx0143,200.00\n'))])
    assert response.json()['status']=='invalid'
    assert 'differs' in response.json()['errors'][0]['error']


def test_legacy_batch_cannot_bypass_registry_pause_gates(admin):
    from backend.app.registry import validate_batch_active
    with pytest.raises(ValueError,match='Reimport older files'):
        validate_batch_active(admin.app.state.storage,{'registry_enforced':False})
def test_record_notes_preserve_long_descriptions(admin):
    note=' '.join(['Accounting workflow instructions']*60)
    response=admin.post('/api/admin/customers',json={'name':'Notes customer','notes':note})
    assert response.status_code==201,response.text
    customer=response.json()
    company_response=admin.post('/api/admin/companies',json={'code':'NOTES_CO','name':'Notes company','customer_id':customer['id'],'details':{'notes':note}})
    assert company_response.status_code==201,company_response.text
    co=company_response.json()
    bank_response=admin.post(f'/api/admin/companies/{co["id"]}/accounts',json={'name':'Operating','bank_name':'Example bank','last_four':'1234','details':{'notes':note}})
    assert bank_response.status_code==201,bank_response.text
    data=admin.get('/api/registry').json()
    assert next(c for c in data['customers'] if c['id']==customer['id'])['notes']==note
    assert next(c for c in data['companies'] if c['id']==co['id'])['details']['notes']==note
    assert next(b for b in data['accounts'] if b['id']==bank_response.json()['id'])['details']['notes']==note

