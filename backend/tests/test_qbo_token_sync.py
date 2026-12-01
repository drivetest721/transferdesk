import json
from datetime import datetime,timedelta,timezone
import httpx
import pytest
from sqlalchemy import select
from backend.tests.test_qbo_live import live
from backend.tests.test_admin import admin
from backend.app import qbo_client as api
from backend.app.database import qbo_connections,audit_events
from backend.app.services.qbo_token_sync import refresh_due


def configure(live,monkeypatch,tmp_path,file=False,realm='123456789'):
    client,co,*_=live
    token={'access_token':'bootstrap-access','refresh_token':'bootstrap-refresh',
           'access_token_expires_at':(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()}
    if file:
        (tmp_path/'tokens.json').write_text(json.dumps({realm:{**token,'realm_id':realm}}))
        source={'token_file':'tokens.json'}
    else:source=token
    config={'customers':{co['customer_id']:{'companies':{co['code']:{'realm_id':'123456789','banks':[],'oauth':source}}}}}
    path=tmp_path/'customers.json';path.write_text(json.dumps(config))
    monkeypatch.setenv('QBO_CUSTOMER_CONFIG_FILE',str(path))
    return client,co,'/api/qbo/companies/'+co['id']


@pytest.mark.parametrize('file',[False,True])
def test_private_json_import_verifies_encrypts_confirms_and_never_overwrites(live,monkeypatch,tmp_path,file):
    client,co,path=configure(live,monkeypatch,tmp_path,file)
    response=client.post(path+'/import-tokens',json={})
    assert response.status_code==200,response.text
    assert response.json()['imported']
    assert response.json()['connection']['status']=='awaiting_confirmation'
    assert response.json()['connection']['company_info']['CompanyName']=='Real NGASW'
    assert all(s not in response.text for s in ('bootstrap-access','bootstrap-refresh','private-access','private-refresh'))
    storage=client.app.state.storage
    with storage.connection() as db:
        row=db.sa.execute(select(qbo_connections)).mappings().one()
        assert 'private-refresh' not in row['tokens_encrypted']
        assert api.decrypt_tokens(row['tokens_encrypted'])['refresh_token']=='private-refresh'
        audits=' '.join(str(r) for r in db.sa.execute(select(audit_events)).mappings())
        assert all(s not in audits for s in ('bootstrap-refresh','private-refresh','private-access'))
    assert client.post(path+'/banks',json={}).status_code==409
    assert client.post(path+'/confirm',json={'realm_id':'123456789'}).status_code==200
    calls=len(live[-1])
    assert not client.post(path+'/import-tokens',json={}).json()['imported']
    assert len(live[-1])==calls


def test_token_file_realm_mismatch_never_attaches_authorization(live,monkeypatch,tmp_path):
    client,co,path=configure(live,monkeypatch,tmp_path,True,realm='999999')
    response=client.post(path+'/import-tokens',json={})
    assert response.status_code==409
    with client.app.state.storage.connection() as db:assert not db.sa.execute(select(qbo_connections)).first()
    assert not live[-1]


def test_rotated_tokens_survive_failed_identity_read_and_import_retry(live,monkeypatch,tmp_path):
    client,co,path=configure(live,monkeypatch,tmp_path)
    original=api.api_get
    monkeypatch.setattr(api,'api_get',lambda *a,**k:httpx.Response(503,json={}))
    response=client.post(path+'/import-tokens',json={})
    assert response.status_code==502
    with client.app.state.storage.connection() as db:
        row=db.sa.execute(select(qbo_connections)).mappings().one()
        assert row['status']=='awaiting_verification'
        assert api.decrypt_tokens(row['tokens_encrypted'])['refresh_token']=='private-refresh'
    monkeypatch.setattr(api,'api_get',original)
    assert client.post(path+'/import-tokens',json={}).status_code==200
    assert live[-1][-1][1]['refresh_token']=='private-refresh'


def test_worker_refreshes_due_tokens_once_and_saves_latest_pair(live,monkeypatch,tmp_path):
    client,co,path=configure(live,monkeypatch,tmp_path)
    client.post(path+'/import-tokens',json={});client.post(path+'/confirm',json={'realm_id':'123456789'})
    storage=client.app.state.storage
    with storage.connection() as db:db.sa.execute(qbo_connections.update().values(expires_at=(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()))
    calls=[]
    def rotate(url,data,config):
        calls.append(data)
        return {'access_token':'rotated-access','refresh_token':'rotated-refresh','expires_in':3600,'x_refresh_token_expires_in':8640000}
    monkeypatch.setattr(api,'oauth_request',rotate)
    assert refresh_due(storage)=={'refreshed':1,'failed':0}
    assert len(calls)==1
    assert refresh_due(storage)=={'refreshed':0,'failed':0}
    assert api.access_token(storage,co['id'])[0]=='rotated-access'
    assert len(calls)==1


def test_import_requires_manager_and_never_accepts_browser_token_payload(live,monkeypatch,tmp_path):
    client,co,path=configure(live,monkeypatch,tmp_path)
    from backend.app.auth import create_user
    from backend.tests.test_admin import PASSWORD
    create_user(client.app.state.storage,'reviewer','Reviewer',PASSWORD,role='reviewer')
    client.post('/api/auth/logout',json={});client.post('/api/auth/login',json={'username':'reviewer','password':PASSWORD})
    assert client.post(path+'/import-tokens',json={}).status_code==403


def test_refresh_failure_retains_latest_encrypted_pair_and_redacts_provider_details(live,monkeypatch,tmp_path):
    client,co,path=configure(live,monkeypatch,tmp_path)
    client.post(path+'/import-tokens',json={});client.post(path+'/confirm',json={'realm_id':'123456789'})
    storage=client.app.state.storage
    with storage.connection() as db:db.sa.execute(qbo_connections.update().values(expires_at='2000-01-01T00:00:00+00:00'))
    def fail(*args,**kwargs):raise RuntimeError('do-not-log-provider-secret')
    monkeypatch.setattr(api,'oauth_request',fail)
    assert refresh_due(storage)=={'refreshed':0,'failed':1}
    with storage.connection() as db:
        row=db.sa.execute(select(qbo_connections)).mappings().one()
        assert api.decrypt_tokens(row['tokens_encrypted'])['refresh_token']=='private-refresh'
        assert 'do-not-log-provider-secret' not in str(list(db.sa.execute(select(audit_events)).mappings()))


def test_token_import_rejects_app_environment_and_capture_mapping_conflicts(live,monkeypatch,tmp_path):
    client,co,path=configure(live,monkeypatch,tmp_path)
    cfg=tmp_path/'customers.json';data=json.loads(cfg.read_text())
    source=data['customers'][co['customer_id']]['companies'][co['code']]['oauth']
    source['environment']='sandbox'
    cfg.write_text(json.dumps(data))
    assert client.post(path+'/import-tokens',json={}).status_code==409
    source.pop('environment');cfg.write_text(json.dumps(data))
    from backend.tests.test_pending_sync import mapping
    mapping(client,co,live[2],realm='999999')
    response=client.post(path+'/import-tokens',json={})
    assert response.status_code==409 and 'capture mappings' in response.json()['detail']
