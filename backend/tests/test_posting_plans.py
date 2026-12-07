"""Posting preflight acceptance. QBO is mocked; accounting writes must never occur."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import select,func
from backend.tests.test_admin import admin,company,account,PASSWORD
from backend.tests.test_api import run_sync
from backend.app import qbo_client as api
from backend.app.database import (accounts,companies,customers,reviews,qbo_connections,qbo_bank_links,
    posting_intents,posting_operations,posting_source_links,posting_attempts,workspace_preferences,observations)
from backend.app.storage import now


@pytest.fixture
def posting(admin,monkeypatch):
    for key,value in {'QBO_CUSTOMER_CREDENTIALS_FILE':'','QBO_API_ENVIRONMENT':'sandbox','QBO_CLIENT_ID':'test-app',
                      'QBO_CLIENT_SECRET':'test-secret','QBO_REDIRECT_URI':'https://testserver/api/qbo/callback',
                      'QBO_FRONTEND_URL':'http://localhost:5185','QBO_OAUTH_DATA_KEY':Fernet.generate_key().decode()}.items():
        monkeypatch.setenv(key,value)
    co=company(admin);out=account(admin,co,'5504');incoming=account(admin,co,'5354')
    storage=admin.app.state.storage
    with storage.connection() as db:
        db.sa.execute(accounts.update().values(currency='USD'))
        db.sa.execute(qbo_connections.insert().values(company_id=co['id'],environment='sandbox',realm_id='123456',status='connected',
            tokens_encrypted=api.encrypt_tokens({'access_token':'private-access','refresh_token':'private-refresh','_client_id':'test-app'}),
            expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),company_info='{}',created=now(),updated=now()))
        for bank,qbo_id in [(out,'31'),(incoming,'32')]:
            db.sa.execute(qbo_bank_links.insert().values(company_id=co['id'],qbo_account_id=qbo_id,bank_account_id=bank['id'],updated=now()))
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':b['id']} for b in (out,incoming)]}
    imported=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('out.csv','Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx5354,-900.00\n')),
        ('files',('in.csv','Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx5504,900.00\n'))]).json()
    run=run_sync(admin,imported)
    group=admin.get(f'/api/runs/{run}/transactions').json()['items'][0]
    approved=admin.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],
        'decision':'Reviewed','note':'Both bank entries checked','expected_version':0})
    assert approved.status_code==200,approved.text
    body={'run_id':run,'transaction_id':group['id'],'candidate_id':group['source']['id'],'expected_version':1}
    records={'Account':[{'Id':qbo_id,'Active':True,'AccountType':'Bank','CurrencyRef':{'value':'USD'}} for qbo_id in ('31','32')]}
    calls=[]
    def query(storage,company_id,entity,where):
        calls.append((company_id,entity,where))
        return records.get(entity,[])
    monkeypatch.setattr(api,'query_all',query)
    # No accounting HTTP POST is permitted by any preflight path.
    monkeypatch.setattr('httpx.post',lambda *a,**kw:pytest.fail('Preflight attempted an HTTP POST'))
    return admin,body,records,calls,co,out,incoming,imported


def transfer(identifier='7',**changes):
    return {'Id':identifier,'SyncToken':'2','TxnDate':'2026-06-10','CurrencyRef':{'value':'USD'},
            'Amount':900,'FromAccountRef':{'value':'31'},'ToAccountRef':{'value':'32'},**changes}


def prepare(posting):
    client,body,*_=posting
    response=client.post('/api/qbo/posting-plans',json=body)
    assert response.status_code==200,response.text
    return response.json()


def test_missing_entry_preview_queries_all_entities_persists_and_never_posts(posting):
    client,body,records,calls,*_=posting
    plan=prepare(posting);op=plan['operations'][0]
    assert plan['status']=='preview' and not plan['executable']
    assert plan['bank_feed_status']=='requires_qbo_ui_matching'
    assert op['action']=='create-missing' and op['evidence']['complete']
    assert {entity for _,entity,_ in calls}=={'Account',*api.ENTITIES}
    assert op['payload']['FromAccountRef']=={'value':'31'} and op['payload']['ToAccountRef']=={'value':'32'}
    assert op['payload']['Amount']=='900' and op['payload']['TxnDate']=='2026-06-10'
    assert 'AV_' in op['payload']['PrivateNote']
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_intents)).scalar_one()==1
        assert db.sa.execute(select(func.count()).select_from(posting_source_links)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(posting_attempts)).scalar_one()==0
        operation=db.sa.execute(select(posting_operations)).mappings().one()
        assert operation['status']=='planned' and len(operation['request_id'])<=50
        assert 'private-access' not in operation['data'] and 'test-secret' not in operation['data']
    assert client.get('/api/qbo/posting-plans/'+plan['id']).json()['approval_current']
    timeline=client.get(f"/api/activity/transactions/{body['run_id']}/{body['transaction_id']}").json()['items']
    assert any(item['action']=='QBO posting plan prepared' for item in timeline)
    assert all(not g['source']['postingApproved'] for g in client.get(f"/api/runs/{body['run_id']}/transactions").json()['items'])


def test_captured_pending_ids_supply_stable_bank_references(posting):
    client,body,*_=posting
    with client.app.state.storage.connection() as db:
        rows=list(db.sa.execute(select(observations).where(observations.c.run_id==body['run_id'])).mappings())
        assert len(rows)==2
        for index,row in enumerate(rows):
            value=json.loads(row['data'])
            value['pending_observation']={'source_pending_id':f'bank-row-{index}','accept_type':'ADD'}
            db.sa.execute(observations.update().where(observations.c.id==row['id']).values(data=json.dumps(value)))
    plan=prepare(posting)
    assert {s['bank_reference'] for s in plan['statement_dates']}=={'pending:bank-row-0','pending:bank-row-1'}


def test_existing_correct_transfer_is_candidate_not_a_new_create_or_posted_receipt(posting):
    posting[2]['Transfer']=[transfer()]
    plan=prepare(posting);op=plan['operations'][0]
    assert op['action']=='link-existing' and op['payload'] is None
    assert op['existing_entry']['qbo_id']=='7' and op['blockers']
    assert not plan['executable']


@pytest.mark.parametrize('entity,records',[
    ('Transfer',[transfer(),transfer('8')]),
    ('Transfer',[transfer(ToAccountRef={'value':'99'})]),
    ('Purchase',[{'Id':'9','SyncToken':'1','TxnDate':'2026-06-10','TotalAmt':900,'AccountRef':{'value':'31'}}]),
    ('Transfer',[transfer(CurrencyRef={'value':'EUR'})]),
])
def test_ambiguous_or_wrong_coding_never_becomes_create_missing(posting,entity,records):
    posting[2][entity]=records
    plan=prepare(posting)
    assert plan['status']=='blocked'
    assert plan['operations'][0]['action']=='blocked' and plan['operations'][0]['payload'] is None


@pytest.mark.parametrize('error',[HTTPException(429,'QuickBooks rate limit reached.'),HTTPException(502,'Missing API page.'),HTTPException(422,'Query exceeds pilot limit.')])
def test_incomplete_reads_are_saved_as_blocked_not_absence(posting,monkeypatch,error):
    original=api.query_all
    def fail(storage,company_id,entity,where):
        if entity=='Deposit':raise error
        return original(storage,company_id,entity,where)
    monkeypatch.setattr(api,'query_all',fail)
    plan=prepare(posting);op=plan['operations'][0]
    assert plan['status']=='blocked' and not op['evidence']['complete'] and op['payload'] is None
    assert error.detail in op['blockers']


def test_duplicate_checks_and_repeat_matching_share_one_intent(posting):
    client,body,*_=posting
    first=prepare(posting);second=prepare(posting)
    assert second['id']==first['id'] and second['revision']==2
    run=run_sync(client,posting[-1])
    group=client.get(f'/api/runs/{run}/transactions').json()['items'][0]
    approved=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','expected_version':0})
    assert approved.status_code==200,approved.text
    body.update(run_id=run,transaction_id=group['id'],candidate_id=group['source']['id'])
    third=prepare(posting)
    assert third['id']==first['id'] and third['revision']==3
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_intents)).scalar_one()==1
        assert db.sa.execute(select(func.count()).select_from(posting_source_links)).scalar_one()==2


def test_concurrent_checks_serialize_one_identity(posting):
    client,body,*_=posting
    from backend.app.posting_routes import PlanRequest
    from backend.app.services.posting_plans import build_plan
    user=client.get('/api/auth/me').json()
    def check():return build_plan(client.app.state.storage,PlanRequest(**body),user)
    with ThreadPoolExecutor(max_workers=2) as pool:plans=list(pool.map(lambda _:check(),range(2)))
    assert len({p['id'] for p in plans})==1
    assert sorted(p['revision'] for p in plans)==[1,2]


def test_stale_or_unapproved_selection_is_rejected_before_qbo(posting):
    client,body,_,calls,*_=posting
    body['expected_version']=2
    assert client.post('/api/qbo/posting-plans',json=body).status_code==409
    body['expected_version']=1
    with client.app.state.storage.connection() as db:db.sa.execute(reviews.update().values(decision='Held for review'))
    assert client.post('/api/qbo/posting-plans',json=body).status_code==409
    assert not calls


def test_approval_changes_during_network_read_are_not_persisted(posting,monkeypatch):
    client,body,*_=posting;original=api.query_all;changed=False
    def query(storage,company_id,entity,where):
        nonlocal changed
        if not changed:
            changed=True
            with storage.connection() as db:db.sa.execute(reviews.update().values(version=2))
        return original(storage,company_id,entity,where)
    monkeypatch.setattr(api,'query_all',query)
    response=client.post('/api/qbo/posting-plans',json=body)
    assert response.status_code==409 and 'Approval changed' in response.text
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_intents)).scalar_one()==0


@pytest.mark.parametrize('change',['missing_mapping','unknown_currency','inactive_bank','changed_currency'])
def test_live_bank_validation_blocks_plan(posting,change):
    client,body,records,*_=posting
    if change=='missing_mapping':
        with client.app.state.storage.connection() as db:db.sa.execute(qbo_bank_links.delete())
        assert client.post('/api/qbo/posting-plans',json=body).status_code==409
    else:
        if change=='unknown_currency':records['Account'][0].pop('CurrencyRef')
        if change=='inactive_bank':records['Account'][0]['Active']=False
        if change=='changed_currency':records['Account'][0]['CurrencyRef']={'value':'EUR'}
        assert prepare(posting)['status']=='blocked'


def test_saved_plan_reports_changed_approval_and_viewer_cannot_prepare(posting):
    client,body,*_=posting;plan=prepare(posting)
    with client.app.state.storage.connection() as db:db.sa.execute(reviews.update().values(version=2))
    saved=client.get('/api/qbo/posting-plans/'+plan['id']).json()
    assert not saved['approval_current'] and saved['status']=='stale'
    assert client.post('/api/admin/users',json={'username':'plan-viewer','display_name':'Viewer','password':PASSWORD,'role':'viewer'}).status_code==201
    client.post('/api/auth/logout');client.post('/api/auth/login',json={'username':'plan-viewer','password':PASSWORD})
    assert client.post('/api/qbo/posting-plans',json=body).status_code==403


def test_started_operation_cannot_receive_a_fresh_request_id(posting):
    client,body,*_=posting;plan=prepare(posting)
    with client.app.state.storage.connection() as db:db.sa.execute(posting_operations.update().values(status='uncertain'))
    response=client.post('/api/qbo/posting-plans',json=body)
    assert response.status_code==409 and 'already started' in response.text


@pytest.mark.parametrize('started',[False,True])
def test_changed_pair_can_replace_only_an_untouched_draft(posting,started):
    client,body,_,_,co,out,incoming,*_=posting
    first=prepare(posting)
    if started:
        with client.app.state.storage.connection() as db:db.sa.execute(posting_operations.update().values(status='uncertain'))
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':incoming['id']}]}
    imported=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('revised-in.csv','Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx5504 updated reference,900.00\n'))]).json()
    run=run_sync(client,imported)
    group=next(g for g in client.get(f'/api/runs/{run}/transactions').json()['items'] if g['source']['matchStatus']=='matched')
    approved=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','expected_version':0})
    assert approved.status_code==200,approved.text
    body.update(run_id=run,transaction_id=group['id'],candidate_id=group['source']['id'])
    response=client.post('/api/qbo/posting-plans',json=body)
    if started:
        assert response.status_code==409 and 'already started' in response.text
    else:
        assert response.status_code==200,response.text
        assert response.json()['id']!=first['id']
        assert client.get('/api/qbo/posting-plans/'+first['id']).json()['status']=='superseded'


def test_reset_preserves_posting_duplicate_prevention_history(posting):
    from backend.reset_test_data import reset
    client=posting[0]
    plan=prepare(posting)
    before=client.get('/api/qbo/posting-plans/'+plan['id']).json()
    assert client.get('/api/data-state').json()=={'reset_at':''}
    result=reset(client.app.state.storage,apply=True)
    assert plan['run_id'] in result['preserved_posting_runs']
    assert result['cleared']['runs']==0
    assert result['remaining_total']['runs']==result['preserved_counts']['runs']==1
    assert result['remaining_total']['transaction_observations']>0
    assert client.get('/api/data-state').json()=={'reset_at':result['current_data_reset_at']}
    saved=client.get('/api/qbo/posting-plans/'+plan['id'])
    assert saved.status_code==200
    assert saved.json()==before
    company=posting[4]
    params={'customer_id':company['customer_id'],'company':company['code']}
    assert client.get('/api/transfers',params=params).json()['total']==0
    assert client.get('/api/transactions',params=params).json()['total']==0
    assert client.get('/api/runs',params=params).json()['items']==[]
    assert all(value is None for value in client.get('/api/registry/bank-activity').json()['items'].values())
    assert client.get('/api/registry/statements',params={'company':company['code']}).json()['items']==[]
    assert client.get('/api/runs/'+plan['run_id']).status_code==200
    repeated=reset(client.app.state.storage,apply=True)
    assert repeated['cleared']['runs']==0 and repeated['remaining_total']['runs']==1
    assert repeated['current_data_reset_at']>result['current_data_reset_at']
    assert client.get('/api/runs',params=params).json()['items']==[]


def test_plan_read_checks_customer_access(posting):
    client,body,_,_,co,*_=posting;plan=prepare(posting)
    created=client.post('/api/admin/users',json={'username':'other-reviewer','display_name':'Other','password':PASSWORD,'role':'reviewer'})
    assert created.status_code==201
    from backend.app.database import users
    with client.app.state.storage.connection() as db:
        db.sa.execute(users.update().where(users.c.id==created.json()['id']).values(team_details=json.dumps({'customer_ids':[]})))
    client.post('/api/auth/logout');client.post('/api/auth/login',json={'username':'other-reviewer','password':PASSWORD})
    assert client.get('/api/qbo/posting-plans/'+plan['id']).status_code==403


def test_different_statement_dates_require_an_explicit_accounting_date(posting):
    client,body,_,_,co,out,incoming,*_=posting
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':incoming['id']}]}
    imported=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('different-date.csv','Date,Description,Amount\n2026-06-10,Ordinary receipt,1.00\n2026-06-11,Transfer from CHECKING xxx5504,900.00\n'))]).json()
    run=run_sync(client,imported)
    group=next(g for g in client.get(f'/api/runs/{run}/transactions').json()['items'] if g['source']['matchStatus']=='matched')
    approved=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','expected_version':0})
    assert approved.status_code==200,approved.text
    body.update(run_id=run,transaction_id=group['id'],candidate_id=group['source']['id'])
    plan=prepare(posting)
    assert plan['status']=='blocked'
    assert plan['operations'][0]['payload']['TxnDate'] is None
    assert len({t['date'] for t in plan['statement_dates']})==2


def test_split_journal_bank_effect_is_a_possible_existing_entry(posting):
    posting[2]['JournalEntry']=[{'Id':'22','SyncToken':'1','TxnDate':'2026-06-10','CurrencyRef':{'value':'USD'},'Line':[
        {'Id':'1','Amount':450,'JournalEntryLineDetail':{'PostingType':'Credit','AccountRef':{'value':'31'}}},
        {'Id':'2','Amount':450,'JournalEntryLineDetail':{'PostingType':'Credit','AccountRef':{'value':'31'}}},
        {'Id':'3','Amount':900,'JournalEntryLineDetail':{'PostingType':'Debit','AccountRef':{'value':'32'}}},
    ]}]
    plan=prepare(posting)
    assert plan['status']=='blocked'
    candidate=plan['operations'][0]['evidence']['candidates'][0]
    assert candidate['entity_type']=='JournalEntry' and len(candidate['legs'])==3


@pytest.mark.parametrize('change',['bank','realm','settings'])
def test_configuration_changes_during_preflight_invalidate_the_check(posting,monkeypatch,change):
    client,body,*_=posting;original=api.query_all;changed=False
    def query(storage,company_id,entity,where):
        nonlocal changed
        if not changed:
            changed=True
            with storage.connection() as db:
                if change=='bank':db.sa.execute(accounts.update().values(version=2))
                elif change=='realm':db.sa.execute(qbo_connections.update().values(realm_id='987654'))
                else:db.sa.execute(workspace_preferences.insert().values(key='changed-during-check',data='{}',version=1,updated=now()))
        return original(storage,company_id,entity,where)
    monkeypatch.setattr(api,'query_all',query)
    response=client.post('/api/qbo/posting-plans',json=body)
    assert response.status_code==409 and 'changed' in response.text.lower()


def test_intercompany_checks_both_realms_and_never_proposes_two_transfers(posting):
    client,body,records,calls,co,out,*_=posting
    other=company(client,'OTHER');other_bank=account(client,other,'0143');storage=client.app.state.storage
    with storage.connection() as db:
        db.sa.execute(accounts.update().where(accounts.c.id==other_bank['id']).values(currency='USD'))
        db.sa.execute(qbo_connections.insert().values(company_id=other['id'],environment='sandbox',realm_id='654321',status='connected',
            tokens_encrypted='not-used-in-query-double',expires_at=now(),company_info='{}',created=now(),updated=now()))
        db.sa.execute(qbo_bank_links.insert().values(company_id=other['id'],qbo_account_id='33',bank_account_id=other_bank['id'],updated=now()))
    records['Account'].append({'Id':'33','Active':True,'AccountType':'Bank','CurrencyRef':{'value':'USD'}})
    manifest={'focus_company':co['code'],'files':[{'company':c['code'],'bank_account_id':b['id']} for c,b in [(co,out),(other,other_bank)]]}
    imported=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('interco-out.csv','Date,Description,Amount\n2026-06-10,Transfer to OTHER CHECKING xxx0143,-900.00\n')),
        ('files',('interco-in.csv','Date,Description,Amount\n2026-06-10,Transfer from NGASW CHECKING xxx5504,900.00\n'))]).json()
    run=run_sync(client,imported)
    group=next(g for g in client.get(f'/api/runs/{run}/transactions').json()['items'] if g['source'].get('otherCompany')=='OTHER')
    approved=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','expected_version':0})
    assert approved.status_code==200,approved.text
    body.update(run_id=run,transaction_id=group['id'],candidate_id=group['source']['id'])
    # One side already has a possible purchase. It must not authorize another create.
    records['Purchase']=[{'Id':'9','SyncToken':'1','TxnDate':'2026-06-10','TotalAmt':900,'AccountRef':{'value':'31'}}]
    plan=prepare(posting)
    assert plan['status']=='blocked' and len(plan['operations'])==2
    assert {o['realm_id'] for o in plan['operations']}=={'123456','654321'}
    assert all(o['entity_type']=='JournalEntry' and o['payload'] is None for o in plan['operations'])
    assert all(o['evidence']['complete'] for o in plan['operations'])
    assert any(o['evidence']['candidates'] for o in plan['operations'])


def test_additive_migration_preserves_existing_records_and_can_be_reversed(tmp_path):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine,inspect,text
    from backend.app.database import metadata,application_state
    from pathlib import Path
    url='sqlite+pysqlite:///'+str(tmp_path/'migration.sqlite3')
    engine=create_engine(url)
    names={'qbo_posting_intents','qbo_posting_operations','qbo_posting_source_links','qbo_posting_attempts'}
    metadata.create_all(engine,tables=[t for t in metadata.sorted_tables if t.name not in names])
    with engine.begin() as db:db.execute(application_state.insert().values(id=1,version=7))
    config=Config(str(Path('backend/alembic.ini').resolve()));config.attributes['database_url']=url
    command.stamp(config,'0013_statement_transactions');command.upgrade(config,'head')
    assert names<=set(inspect(engine).get_table_names())
    with engine.connect() as db:
        assert db.execute(select(application_state.c.version)).scalar_one()==7
        assert db.execute(text('SELECT version_num FROM alembic_version')).scalar_one()=='0017_pending_capture_index'
    command.downgrade(config,'0013_statement_transactions')
    assert not names&set(inspect(engine).get_table_names())
    engine.dispose()


def test_book_queries_read_every_page_and_reject_partial_metadata(monkeypatch):
    offsets=[]
    def get(storage,company_id,path,params):
        offset=int(params['query'].split('STARTPOSITION ')[1].split()[0]);offsets.append(offset)
        page=[{'Id':str(i)} for i in range(offset,min(502,offset+500))]
        return {'QueryResponse':{'Transfer':page,'startPosition':offset,'maxResults':len(page),'totalCount':501}}
    monkeypatch.setattr(api,'get',get)
    assert len(api.query_all(None,'company','Transfer',"TxnDate = '2026-06-10'"))==501
    assert offsets==[1,501]
    for metadata in ({'maxResults':500},{'startPosition':501},{'totalCount':10}):
        monkeypatch.setattr(api,'get',lambda *a,**kw:{'QueryResponse':{'Transfer':[{'Id':'1'}],**metadata}})
        with pytest.raises(HTTPException) as error:api.query_all(None,'company','Transfer',"TxnDate = '2026-06-10'")
        assert error.value.status_code==502
