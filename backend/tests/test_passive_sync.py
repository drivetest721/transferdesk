import json
from sqlalchemy import select
from backend.tests.test_admin import admin,company,account,PASSWORD
from backend.tests.test_pending_sync import mapping,payload,ingest,ORIGIN
from backend.app.pending_sync import PREFIX
from backend.app.database import pending_observations,qbo_fetches


def test_passive_scope_opt_in_validation_idempotency_and_no_qbo_requests(admin,monkeypatch):
    monkeypatch.setenv('QBO_PENDING_EXTENSION_ORIGINS',ORIGIN)
    monkeypatch.setenv('QBO_PENDING_PASSIVE_ENABLED','false')
    co=company(admin,'PASSIVE');bank=account(admin,co)
    mapping(admin,co,bank,'123456789','567')
    body=payload(co,'123456789');body.update(capture_method='PASSIVE_QBO_BROWSER',pending_view_confirmed=True)
    from backend.app import qbo_client
    def prohibited(*args,**kwargs):raise AssertionError('Passive ingestion must not contact QBO')
    monkeypatch.setattr(qbo_client,'api_get',prohibited);monkeypatch.setattr(qbo_client,'oauth_request',prohibited)
    assert ingest(admin,body).status_code==403
    monkeypatch.setenv('QBO_PENDING_PASSIVE_ENABLED','true')
    monkeypatch.setenv('QBO_PENDING_PASSIVE_REALM_ID','123456789')
    monkeypatch.setenv('QBO_PENDING_PASSIVE_BANK_ID','567')
    monkeypatch.setenv('QBO_API_ENVIRONMENT','production');assert ingest(admin,body).status_code==403
    monkeypatch.setenv('QBO_API_ENVIRONMENT','sandbox')
    assert ingest(admin,{**body,'pending_view_confirmed':False}).status_code==403
    assert ingest(admin,{**body,'realm_id':'999'}).status_code==403
    result=ingest(admin,body);assert result.status_code==200,result.text
    assert result.json()['complete'] and result.json()['inserted']==1
    assert ingest(admin,body).json()['unchanged']==1
    status=admin.get(PREFIX+'/status').json();assert status['passive_capture']['ready']
    assert status['items'][0]['source']=='Passive QBO browser responses'
    matched=admin.post(PREFIX+'/match',json={'company_id':co['id'],'capture_method':'PASSIVE_QBO_BROWSER','automatic':True})
    assert matched.status_code==200,matched.text
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    process_run(admin.app.state.storage,claim(admin.app.state.storage))
    result=admin.get('/api/runs/'+matched.json()['run_id']+'/transactions').json()['items'][0]['source']
    assert result['pendingObservation']['capture_method']=='PASSIVE_QBO_BROWSER'
    assert not result['postingApproved'] and result['otherAmount'] is None
    with admin.app.state.storage.connection() as db:
        row=json.loads(db.sa.execute(select(pending_observations.c.data)).scalar_one())
        assert row['capture_method']=='PASSIVE_QBO_BROWSER' and row['book_status']=='unknown'
        assert row['posting_instruction'] is False
        assert not db.sa.execute(select(qbo_fetches)).first()
    monkeypatch.setenv('QBO_PENDING_PASSIVE_ENABLED','false')
    assert admin.post(PREFIX+'/match',json={'company_id':co['id'],'capture_method':'PASSIVE_QBO_BROWSER','automatic':True}).status_code==403


def test_passive_configuration_is_not_exposed_to_other_customers(admin,monkeypatch):
    co=company(admin,'PASSIVE');bank=account(admin,co);mapping(admin,co,bank,'123456789','567')
    for key,value in {'QBO_PENDING_PASSIVE_ENABLED':'true','QBO_PENDING_PASSIVE_REALM_ID':'123456789','QBO_PENDING_PASSIVE_BANK_ID':'567','QBO_API_ENVIRONMENT':'sandbox'}.items():monkeypatch.setenv(key,value)
    admin.post('/api/admin/users',json={'username':'outside-passive','display_name':'Outside','password':PASSWORD,'role':'reviewer','team':{'customer_ids':[]}})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'outside-passive','password':PASSWORD})
    result=admin.get(PREFIX+'/status').json()
    assert not result['passive_capture']['ready'] and result['passive_capture']['realm_id']==''
    assert result['items']==[]
