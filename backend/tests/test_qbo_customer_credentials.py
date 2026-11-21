import json
import pytest
from fastapi import HTTPException
from backend.app.qbo_client import configuration,setup_status
from backend.app.qbo_credentials import customer_credentials

def test_profiles_never_fall_back_to_another_customers_app(monkeypatch,tmp_path):
    path=tmp_path/'profiles.json'
    path.write_text(json.dumps({'customers':{'a':{'client_id':'a-id','client_secret':'a-secret','environment':'sandbox'},'b':{'client_id':'b-id','client_secret':'b-secret','environment':'production'}}}))
    monkeypatch.setenv('QBO_CUSTOMER_CREDENTIALS_FILE',str(path))
    monkeypatch.setenv('QBO_CLIENT_SECRET','global-secret')
    assert configuration('a')['client_secret']=='a-secret'
    assert configuration('b')['client_secret']=='b-secret'
    assert configuration('missing')['client_secret']==''
    public=setup_status('a')
    assert 'a-secret' not in json.dumps(public)
    assert public['environment']=='sandbox'
    path.write_text('not json')
    with pytest.raises(HTTPException) as error:customer_credentials('a')
    assert error.value.status_code==503

def test_legacy_single_app_setup_remains_supported(monkeypatch):
    monkeypatch.delenv('QBO_CUSTOMER_CREDENTIALS_FILE',raising=False)
    monkeypatch.setenv('QBO_CLIENT_ID','shared-app')
    assert configuration('any-customer')['client_id']=='shared-app'
