import hashlib
import json
from urllib.parse import parse_qs,urlparse
from datetime import datetime,timedelta,timezone
import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import select,func
from backend.tests.test_admin import admin,company,account,PASSWORD
from backend.app import qbo_client as api
from backend.app.database import qbo_connections,qbo_oauth_states,qbo_fetches,audit_events,companies,imports
from backend.app.qbo_normalize import bank_legs

@pytest.fixture
def live(admin,monkeypatch):
    for key,value in {'QBO_API_ENVIRONMENT':'production','QBO_CLIENT_ID':'test-id','QBO_CLIENT_SECRET':'test-secret-do-not-log','QBO_REDIRECT_URI':'http://testserver/api/qbo/callback','QBO_FRONTEND_URL':'https://localhost:5185','QBO_OAUTH_DATA_KEY':Fernet.generate_key().decode()}.items():monkeypatch.setenv(key,value)
    # HTTPS is required for non-localhost configuration, including a test host.
    monkeypatch.setenv('QBO_REDIRECT_URI','https://testserver/api/qbo/callback')
    co=company(admin);bank=account(admin,co)
    records={'Account':[{'Id':'31','Name':'Real Checking','FullyQualifiedName':'Bank:Real Checking','AccountType':'Bank','Active':True,'AcctNum':'1000','CurrencyRef':{'value':'USD'}}]}
    calls=[]
    def oauth(url,data,config=None):
        calls.append((url,dict(data)))
        return {} if url==api.REVOKE_URL else {'access_token':'private-access','refresh_token':'private-refresh','expires_in':3600,'x_refresh_token_expires_in':8640000}
    def get(realm,environment,token,path,params=None):
        if path.startswith('companyinfo/'):
            return httpx.Response(200,json={'CompanyInfo':{'Id':'1','CompanyName':'Real NGASW','LegalName':'NGASW LLC','Country':'USA'}})
        entity=params['query'].split('FROM ')[1].split()[0]
        return httpx.Response(200,json={'QueryResponse':{entity:records.get(entity,[])}})
    monkeypatch.setattr(api,'oauth_request',oauth);monkeypatch.setattr(api,'api_get',get)
    return admin,co,bank,records,calls

def begin(live,realm='123456789'):
    client,co,*_=live
    response=client.post('/api/qbo/companies/'+co['id']+'/authorize',json={})
    assert response.status_code==200,response.text
    state=parse_qs(urlparse(response.json()['authorization_url']).query)['state'][0]
    callback=client.get('/api/qbo/callback',params={'state':state,'code':'private-code','realmId':realm})
    return state,callback


def test_authorize_rejects_callback_host_mismatch_before_creating_state(live,monkeypatch):
    client,co,*_=live
    monkeypatch.setenv('QBO_REDIRECT_URI','https://localhost:8012/api/qbo/callback')
    response=client.post('/api/qbo/companies/'+co['id']+'/authorize',json={})
    assert response.status_code==409
    assert 'same hostname' in response.json()['detail']
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(qbo_oauth_states)).scalar_one()==0


def test_production_callback_requires_https_before_authorization(live,monkeypatch):
    client,co,*_=live
    monkeypatch.setenv('QBO_REDIRECT_URI','http://localhost:8012/api/qbo/callback')
    response=client.get('/api/qbo/companies/'+co['id'])
    assert response.status_code==200
    assert response.json()['setup']['ready'] is False
    assert any('HTTPS' in problem for problem in response.json()['setup']['problems'])
    response=client.post('/api/qbo/companies/'+co['id']+'/authorize',json={})
    assert response.status_code==503
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(qbo_oauth_states)).scalar_one()==0


def test_callback_without_session_explains_recovery_without_exchanging_tokens(live):
    client,co,bank,records,calls=live
    client.post('/api/auth/logout')
    response=client.get('/api/qbo/callback',params={'code':'do-not-render-this-code','state':'private-state','realmId':'123'})
    assert response.status_code==401
    assert 'same hostname' in response.text
    assert 'do-not-render-this-code' not in response.text and 'private-state' not in response.text
    assert '/favicon.svg' in response.text
    assert not calls

def connected(live):
    client,co,*_=live;state,response=begin(live)
    assert 'Authorized.' in response.text,response.text
    response=client.post('/api/qbo/companies/'+co['id']+'/confirm',json={'realm_id':'123456789'})
    assert response.status_code==200,response.text

def test_customer_app_is_used_for_authorization_refresh_and_disconnect(live,monkeypatch,tmp_path):
    client,co,*_=live
    path=tmp_path/'customer-apps.json'
    path.write_text(json.dumps({'customers':{co['customer_id']:{'client_id':'customer-app','client_secret':'customer-secret','environment':'production'}}}))
    monkeypatch.setenv('QBO_CUSTOMER_CREDENTIALS_FILE',str(path))
    original=api.oauth_request;profiles=[]
    def oauth(url,data,config=None):
        profiles.append((url,config['client_id']))
        return original(url,data,config)
    monkeypatch.setattr(api,'oauth_request',oauth)
    connected(live)
    api.access_token(client.app.state.storage,co['id'],force=True,used_token='private-access')
    assert profiles==[(api.TOKEN_URL,'customer-app'),(api.TOKEN_URL,'customer-app')]
    status=client.get('/api/qbo/companies/'+co['id'])
    assert 'customer-secret' not in status.text
    assert client.post('/api/qbo/companies/'+co['id']+'/disconnect',json={}).status_code==200
    assert profiles[-1]==(api.REVOKE_URL,'customer-app')

def mapped(live):
    connected(live);client,co,bank,*_=live
    response=client.post('/api/qbo/companies/'+co['id']+'/bank-mapping',json={'qbo_account_id':'31','bank_account_id':bank['id']})
    assert response.status_code==200,response.text

def test_real_oauth_state_company_confirmation_encryption_and_redaction(live):
    client,co,bank,records,calls=live
    state,response=begin(live)
    assert response.headers['cache-control']=='no-store'
    status=client.get('/api/qbo/companies/'+co['id']).json()
    assert status['connection']['status']=='awaiting_confirmation'
    assert status['connection']['company_info']['CompanyName']=='Real NGASW'
    assert status['connection']['realm_id']=='123456789'
    assert client.post('/api/qbo/companies/'+co['id']+'/banks',json={}).status_code==409
    assert client.post('/api/qbo/companies/'+co['id']+'/confirm',json={'realm_id':'999'}).status_code==409
    assert client.post('/api/qbo/companies/'+co['id']+'/confirm',json={'realm_id':'123456789'}).status_code==200
    assert 'Authorization expired' in client.get('/api/qbo/callback',params={'state':state,'code':'private-code','realmId':'123456789'}).text
    with client.app.state.storage.connection() as db:
        encrypted=db.sa.execute(select(qbo_connections.c.tokens_encrypted)).scalar_one()
        assert 'private-access' not in encrypted and api.decrypt_tokens(encrypted)['access_token']=='private-access'
        assert db.sa.execute(select(qbo_oauth_states.c.state_hash)).scalar_one()==hashlib.sha256(state.encode()).hexdigest()
        logs=json.dumps([dict(r) for r in db.sa.execute(select(audit_events)).mappings()])
    for secret in ['private-access','private-refresh','private-code','test-secret-do-not-log',state]:assert secret not in logs and secret not in json.dumps(status)

def test_book_fetch_signed_legs_are_separate_from_raw_pipeline(live):
    mapped(live);client,co,bank,records,_=live
    common={'Id':'7','TxnDate':'2026-11-04','CurrencyRef':{'value':'USD'},'SyncToken':'2','MetaData':{'LastUpdatedTime':'2026-11-04T09:00:00Z'}}
    records.update({'Transfer':[{**common,'Amount':100,'FromAccountRef':{'value':'31'},'ToAccountRef':{'value':'99'},'PrivateNote':'Book transfer'}],
        'Purchase':[{**common,'TotalAmt':20,'AccountRef':{'value':'31'}}],
        'Deposit':[{**common,'TotalAmt':50,'DepositToAccountRef':{'value':'31'}}],
        'JournalEntry':[{**common,'Line':[{'Id':'1','Amount':30,'Description':'Bank line','JournalEntryLineDetail':{'PostingType':'Debit','AccountRef':{'value':'31'}}},{'Id':'2','Amount':30,'JournalEntryLineDetail':{'PostingType':'Credit','AccountRef':{'value':'99'}}}]}],
        'BillPayment':[{**common,'TotalAmt':10,'Check':{'BankAccountRef':{'value':'31'}}}],
        'Payment':[{**common,'TotalAmt':40,'DepositToAccountRef':{'value':'31'}}],
        'SalesReceipt':[{**common,'TotalAmt':60,'DepositToAccountRef':{'value':'31'}}],
        'RefundReceipt':[{**common,'TotalAmt':15,'DepositToAccountRef':{'value':'31'}}]})
    result=client.post('/api/qbo/companies/'+co['id']+'/fetch',json={'start_date':'2026-11-01','end_date':'2026-11-05','qbo_account_ids':['31']})
    assert result.status_code==200,result.text
    data=result.json();assert data['row_count']==8 and len({r['id'] for r in data['rows']})==8
    amounts={r['entity_type']:float(r['amount']) for r in data['rows']}
    assert amounts=={'Transfer':-100,'Purchase':-20,'Deposit':50,'JournalEntry':30,'BillPayment':-10,'Payment':40,'SalesReceipt':60,'RefundReceipt':-15}
    assert all(row['book_status']=='already_recorded' and row['feed_origin']=='unknown' and row['bank_rule_origin']=='not_exposed' and 'raw_entity' not in row for row in data['rows'])
    assert client.get('/api/qbo/companies/'+co['id']+'/fetches/'+data['id']).json()['row_count']==8
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(imports)).scalar_one()==0
        raw=json.loads(db.sa.execute(select(qbo_fetches.c.details)).scalar_one())
        assert raw['rows'][0]['raw_entity']['Id']=='7'

def test_wrong_realm_expired_state_and_duplicate_realm_are_blocked(live):
    client,co,*_=live
    with client.app.state.storage.connection() as db:db.sa.execute(companies.update().where(companies.c.id==co['id']).values(details=json.dumps({'qbo_realm_id':'999'})))
    _,response=begin(live);assert 'does not match' in response.text
    assert client.get('/api/qbo/companies/'+co['id']).json()['connection'] is None
    with client.app.state.storage.connection() as db:db.sa.execute(companies.update().where(companies.c.id==co['id']).values(details='{}'))
    response=client.post('/api/qbo/companies/'+co['id']+'/authorize',json={});state=parse_qs(urlparse(response.json()['authorization_url']).query)['state'][0]
    with client.app.state.storage.connection() as db:db.sa.execute(qbo_oauth_states.update().values(expires='2000-01-01T00:00:00+00:00'))
    assert 'expired' in client.get('/api/qbo/callback',params={'state':state,'code':'x','realmId':'123'}).text
    connected(live);other=company(client,'OTHER')
    original=live[1];live2=(client,other,*live[2:]);_,response=begin(live2)
    assert 'different local company' in response.text

def test_fetch_partial_failure_does_not_save_partial_rows(live,monkeypatch):
    mapped(live);client,co,*_=live;original=api.query_all
    def fail(storage,identifier,entity,where):
        if entity=='Deposit':raise HTTPException(429,'Rate limited')
        return original(storage,identifier,entity,where)
    monkeypatch.setattr(api,'query_all',fail)
    response=client.post('/api/qbo/companies/'+co['id']+'/fetch',json={'start_date':'2026-11-01','end_date':'2026-11-05','qbo_account_ids':['31']})
    assert response.status_code==429
    item=client.get('/api/qbo/companies/'+co['id']).json()['history'][0]
    assert item['status']=='failed' and item['row_count']==0
    assert client.get('/api/qbo/companies/'+co['id']+'/fetches/'+item['id']).json()['rows']==[]

def test_mapping_must_use_active_same_company_and_fetch_limits(live):
    connected(live);client,co,bank,*_=live
    other=company(client,'OTHER');other_bank=account(client,other,'1234')
    path='/api/qbo/companies/'+co['id']
    assert client.post(path+'/bank-mapping',json={'qbo_account_id':'31','bank_account_id':other_bank['id']}).status_code==422
    body={'start_date':'2026-11-01','end_date':'2026-11-05','qbo_account_ids':['31']}
    assert client.post(path+'/fetch',json=body).status_code==422
    assert client.post(path+'/bank-mapping',json={'qbo_account_id':'31','bank_account_id':bank['id']}).status_code==200
    assert client.post(path+'/fetch',json={**body,'qbo_account_ids':['31','31']}).status_code==422
    assert client.post(path+'/fetch',json={**body,'end_date':'2027-11-01'}).status_code==422
    assert client.post(path+'/fetch',json={**body,'start_date':'2026-11-06'}).status_code==422

def test_token_refresh_and_disconnect_revoke(live):
    connected(live);client,co,bank,records,calls=live
    with client.app.state.storage.connection() as db:db.sa.execute(qbo_connections.update().values(expires_at='2000-01-01T00:00:00+00:00'))
    path='/api/qbo/companies/'+co['id']
    assert client.post(path+'/banks',json={}).status_code==200
    assert len([call for call in calls if call[1].get('grant_type')=='refresh_token'])==1
    assert client.post(path+'/banks',json={}).status_code==200
    assert len([call for call in calls if call[1].get('grant_type')=='refresh_token'])==1
    assert client.post(path+'/disconnect',json={}).status_code==200
    assert calls[-1][0]==api.REVOKE_URL
    assert client.get(path).json()['connection'] is None

def test_viewer_and_reviewer_cannot_manage_connections(live):
    connected(live);client,co,*_=live
    for role in ('viewer','reviewer'):
        username='qbo-'+role
        assert client.post('/api/admin/users',json={'username':username,'display_name':username,'password':PASSWORD,'role':role,'team':{'customer_ids':[co['customer_id']]}}).status_code==201
    for role in ('viewer','reviewer'):
        client.post('/api/auth/logout');client.post('/api/auth/login',json={'username':'qbo-'+role,'password':PASSWORD})
        path='/api/qbo/companies/'+co['id']
        assert client.get(path).status_code==200
        for endpoint in ('authorize','confirm','disconnect','bank-mapping'):assert client.post(path+'/'+endpoint,json={}).status_code==403
        assert client.post(path+'/banks',json={}).status_code==(403 if role=='viewer' else 200)

def test_missing_setup_never_creates_fake_connection(live,monkeypatch):
    client,co,*_=live;monkeypatch.setenv('QBO_CLIENT_SECRET','')
    status=client.get('/api/qbo/companies/'+co['id']).json()
    assert not status['setup']['ready'] and 'client_secret' in status['setup']['missing'] and status['connection'] is None
    assert client.post('/api/qbo/companies/'+co['id']+'/authorize',json={}).status_code==503

def test_oauth_state_is_bound_to_the_original_session(live):
    client,co,*_=live
    response=client.post('/api/qbo/companies/'+co['id']+'/authorize',json={})
    state=parse_qs(urlparse(response.json()['authorization_url']).query)['state'][0]
    client.post('/api/auth/logout')
    login=client.post('/api/auth/login',json={'username':'admin','password':PASSWORD})
    assert 'SameSite=lax' in login.headers['set-cookie']
    response=client.get('/api/qbo/callback',params={'state':state,'code':'private-code','realmId':'123456789'})
    assert 'another session' in response.text
    assert client.get('/api/qbo/companies/'+co['id']).json()['connection'] is None

def test_disconnect_failure_preserves_connection_for_retry(live,monkeypatch):
    connected(live);client,co,*_=live;original=api.oauth_request
    def failure(url,data,config=None):
        if url==api.REVOKE_URL:raise HTTPException(502,'Intuit unavailable')
        return original(url,data)
    monkeypatch.setattr(api,'oauth_request',failure)
    assert client.post('/api/qbo/companies/'+co['id']+'/disconnect',json={}).status_code==502
    assert client.get('/api/qbo/companies/'+co['id']).json()['connection']['status']=='connected'

def test_pagination_does_not_stop_at_first_page(live,monkeypatch):
    connected(live);client,co,*_=live;seen=[]
    def get(realm,environment,token,path,params=None):
        seen.append(params['query']);rows=[{'Id':str(i)} for i in range(500)] if 'STARTPOSITION 1 ' in params['query'] else [{'Id':'500'}]
        return httpx.Response(200,json={'QueryResponse':{'Account':rows}})
    monkeypatch.setattr(api,'api_get',get)
    rows=api.query_all(client.app.state.storage,co['id'],'Account',"AccountType = 'Bank'")
    assert len(rows)==501 and 'STARTPOSITION 501 ' in seen[1]

def test_normalizer_preserves_transfer_both_legs_and_journal_line_identity():
    record={'Id':'9','TxnDate':'2026-11-04','Amount':'12.34','FromAccountRef':{'value':'1'},'ToAccountRef':{'value':'2'}}
    rows=bank_legs('Transfer',record,{'1','2'},'123','production')
    assert [row['amount'] for row in rows]==['-12.34','12.34'] and rows[0]['id']!=rows[1]['id']
    assert all(row['currency'] is None for row in rows)
    journal={'Id':'9','TxnDate':'2026-11-04','Line':[{'Id':'1','Amount':10,'JournalEntryLineDetail':{'AccountRef':{'value':'1'},'PostingType':'Credit'}},{'Id':'2','Amount':10,'JournalEntryLineDetail':{'AccountRef':{'value':'1'},'PostingType':'Credit'}}]}
    rows=bank_legs('JournalEntry',journal,{'1'},'123','production')
    assert len({row['id'] for row in rows})==2 and all(row['amount']=='-10' for row in rows)
