import json
import uuid
from datetime import datetime,timedelta,timezone
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from backend.tests.test_admin import admin,company,account
from backend.app.database import pending_observations,pending_batches,observations,qbo_fetches,runs
from backend.app.pending_sync import PREFIX,MAX_BYTES

ORIGIN='chrome-extension://'+'a'*32

@pytest.fixture(autouse=True)
def extension_origin(monkeypatch):monkeypatch.setenv('QBO_PENDING_EXTENSION_ORIGINS',ORIGIN)

def mapping(client,co,bank,realm='realm-a',external='567'):
    result=client.post(PREFIX+'/mapping',json={'company_id':co['id'],'bank_account_id':bank['id'],'realm_id':realm,'qbo_bank_account_id':external,'ownership_confirmed':True})
    assert result.status_code==200,result.text
    return result.json()

def setup(client):
    a,b=company(client,'NGASW'),company(client,'JSB')
    ba,bb=account(client,a,'5354'),account(client,b,'0143')
    mapping(client,a,ba);mapping(client,b,bb,'realm-b','567')
    return a,b,ba,bb

def payload(co,realm='realm-a',external='567',amount='-15000.00',suffix='0143',identifier='9448:ofx'):
    return {'batch_id':uuid.uuid4().hex,'company_id':co['id'],'realm_id':realm,'qbo_bank_account_id':external,'source_file_digest':'a'*64,'captured_at':datetime.now(timezone.utc).isoformat(),'capture_method':'USER_SUPPLIED_QBO_JSON','declared_total':1,'observed_item_count':1,'rows':[{'source_pending_id':identifier,'txn_date':'2026-06-10','amount':amount,'currency':'USD','orig_description':f'Transfer to CHECKING xxx{suffix}' if amount.startswith('-') else f'Transfer from CHECKING xxx{suffix}','accept_type':'ADD','category_source':'','suggestion_confidence':'ReadyToGo','assessment_status':'NEEDS_REVIEW'}]}


def test_mock_mode_is_opt_in_and_extended_observations_remain_unposted(admin,monkeypatch):
    monkeypatch.setenv('QBO_PENDING_MOCK_ENABLED','false')
    a,_,_,_=setup(admin);body=payload(a);body['capture_method']='MOCK_BROWSER'
    assert ingest(admin,body).status_code==403
    assert admin.get('/__qbo_mock__/').status_code==404
    monkeypatch.setenv('QBO_PENDING_MOCK_ENABLED','true')
    page=admin.get('/__qbo_mock__/');assert page.status_code==200 and 'Fictional local test data' in page.text
    body['rows'][0].update(olb_txn_date='2026-06-10T23:30:00-05:00',olb_txn_create_date='2026-06-11T08:30:00Z',
        open_balance='0.00',add_as_qbo_txn={'txnFdmName':'Transfer','details':[{'categoryId':'42'}]},
        linked_txn_details=[{'Id':'book-1'}],match_transactions_map={'book-1':['line-1']},
        txn_post_status='PENDING',txn_post_status_explanation='Suggestion only',enrichment_status='COMPLETE')
    response=ingest(admin,body);assert response.status_code==200,response.text
    assert response.json()['inserted']==1 and response.json()['complete']
    assert ingest(admin,body).json()['unchanged']==1
    status=admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()
    assert status['mock_browser_enabled'] and not status['live_capture_enabled'] and not status['qbo_write_back']
    assert status['items'][0]['source']=='Mock browser observations'
    row=status['items'][0]['rows'][0]
    assert row['add_as_qbo_txn']['details'][0]['categoryId']=='42'
    assert row['open_balance']=='0.00' and row['txn_post_status']=='PENDING'
    unsafe=json.loads(json.dumps(body));unsafe['rows'][0]['match_transactions_map']={'authorization':'never-store-me'}
    assert ingest(admin,unsafe).status_code==422
    with admin.app.state.storage.connection() as db:
        stored=json.loads(db.sa.execute(select(pending_observations.c.data)).scalar_one())
        assert stored['book_status']=='unknown' and not stored['posting_instruction']
        assert stored['capture_method']=='MOCK_BROWSER'
        assert 'never-store-me' not in json.dumps(stored)
        assert db.sa.execute(select(func.count()).select_from(qbo_fetches)).scalar_one()==0


def test_automatic_matching_excludes_partial_bank_captures(admin,monkeypatch):
    monkeypatch.setenv('QBO_PENDING_MOCK_ENABLED','true')
    a,b,_,_=setup(admin)
    first=payload(a);first['capture_method']='MOCK_BROWSER';assert ingest(admin,first).status_code==200
    second=payload(b,'realm-b',amount='15000.00',suffix='5354');second.update(capture_method='MOCK_BROWSER',declared_total=2)
    assert not ingest(admin,second).json()['complete']
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    def execute():
        response=admin.post(PREFIX+'/match',json={'company_id':a['id'],'automatic':True});assert response.status_code==200,response.text
        storage=admin.app.state.storage;process_run(storage,claim(storage))
        return admin.get('/api/runs/'+response.json()['run_id']+'/transactions').json()
    result=execute();assert result['items'][0]['source']['otherAmount'] is None
    second.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat(),declared_total=1)
    assert ingest(admin,second).json()['complete']
    result=execute();row=result['items'][0]['source'];assert row['matchStatus']=='matched' and row['otherCompany']=='JSB'
    assert not row['postingApproved']


def test_automatic_mock_matching_does_not_mix_user_json_or_disabled_mock_data(admin,monkeypatch):
    monkeypatch.setenv('QBO_PENDING_MOCK_ENABLED','true')
    a,b,_,_=setup(admin)
    left=payload(a);left['capture_method']='MOCK_BROWSER';assert ingest(admin,left).status_code==200
    assert ingest(admin,payload(b,'realm-b',amount='15000.00',suffix='5354')).status_code==200
    response=admin.post(PREFIX+'/match',json={'company_id':a['id'],'automatic':True,'capture_method':'MOCK_BROWSER'})
    assert response.status_code==200,response.text
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    storage=admin.app.state.storage;process_run(storage,claim(storage))
    state=admin.get(PREFIX+'/status').json()['processing_states'][a['id']]
    assert state=={'status':'completed','run_id':response.json()['run_id']}
    row=admin.get('/api/runs/'+response.json()['run_id']+'/transactions').json()['items'][0]['source']
    assert row['otherAmount'] is None
    monkeypatch.setenv('QBO_PENDING_MOCK_ENABLED','false')
    assert admin.post(PREFIX+'/match',json={'company_id':a['id'],'automatic':True,'capture_method':'MOCK_BROWSER'}).status_code==409

def ingest(client,body,**kwargs):return client.post(PREFIX+'/import',json=body,**kwargs)


def test_rule_rows_bypass_both_matching_sides_and_remain_counted(admin):
    a,b,_,_=setup(admin)
    left=payload(a)
    left['rows'].append({**left['rows'][0],'source_pending_id':'rule-row','rule_id':'rule-1'})
    left.update(declared_total=2,observed_item_count=2)
    assert ingest(admin,left).status_code==200
    right=payload(b,'realm-b',amount='15000.00',suffix='5354')
    right['rows'][0]['rule_name']='QBO transfer rule'
    assert ingest(admin,right).status_code==200
    status=admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()['items'][0]
    assert (status['observed'],status['rules_applied'],status['without_rules'])==(2,1,1)
    assert status['customer_id']==a['customer_id']
    assert status['daily_counts']=={'2026-06-10':{'total':2,'rules_applied':1}}
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    storage=admin.app.state.storage
    for co,expected in [(a,(1,1)),(b,(1,0))]:
        response=admin.post(PREFIX+'/match',json={'company_id':co['id']})
        assert response.status_code==200,response.text
        process_run(storage,claim(storage))
        identifier=response.json()['run_id']
        summary=admin.get('/api/runs/'+identifier).json()['summary']
        assert (summary['rules_applied'],summary['without_rules'])==expected
        groups=admin.get('/api/runs/'+identifier+'/transactions?include_rules=true').json()['items']
        assert len(groups)==sum(expected)
        visible=admin.get('/api/runs/'+identifier+'/transactions').json()['items']
        assert len(visible)==expected[1] and not any(g['source'].get('rulesApplied') for g in visible)
        assert all(g['source']['counterpartId'] is None for g in groups)
        assert sum(g['source'].get('rulesApplied',False) for g in groups)==expected[0]
    # Removing rule evidence makes the unchanged transfer eligible on a fresh run.
    right.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat())
    right['rows'][0]['rule_name']=''
    assert ingest(admin,right).status_code==200
    response=admin.post(PREFIX+'/match',json={'company_id':a['id']})
    process_run(storage,claim(storage))
    groups=admin.get('/api/runs/'+response.json()['run_id']+'/transactions').json()['items']
    assert any(g['source']['matchStatus']=='matched' for g in groups)


def test_auto_processing_setting_blocks_automatic_but_allows_manual_runs(admin):
    a,_,_,_=setup(admin)
    assert ingest(admin,payload(a)).status_code==200
    response=admin.post(PREFIX+'/processing-settings',json={'company_id':a['id'],'automatic':False,'expected_version':0})
    assert response.status_code==200,response.text
    assert admin.get(PREFIX+'/processing-settings',params={'company_id':a['id']}).json()['value']=={'automatic':False}
    assert admin.post(PREFIX+'/processing-settings',json={'company_id':a['id'],'automatic':True,'expected_version':0}).status_code==409
    response=admin.post(PREFIX+'/match',json={'company_id':a['id'],'automatic':True})
    assert response.json()['skipped'] and response.json()['run_id'] is None
    assert admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()['run_id']


def test_complete_extension_capture_queues_matching_without_a_second_request(admin,monkeypatch):
    monkeypatch.setenv('QBO_PENDING_PASSIVE_ENABLED','true')
    a,b,_,_=setup(admin)
    body=payload(a)
    body.update(capture_method='PASSIVE_QBO_BROWSER',pending_view_confirmed=True)
    saved=ingest(admin,body)
    assert saved.status_code==200,saved.text
    run_id=saved.json()['auto_processing']['run_id']
    assert saved.json()['auto_processing']['status']=='queued'
    assert admin.get(PREFIX+'/status').json()['processing_states'][a['id']]=={'status':'queued','run_id':run_id}
    with admin.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(runs)).scalar_one()==1
    # A later complete sweep of the same rows keeps the original run.
    body.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat())
    repeated=ingest(admin,body)
    assert repeated.status_code==200,repeated.text
    assert repeated.json()['auto_processing']['run_id']==run_id
    with admin.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(runs)).scalar_one()==1
        db.sa.execute(runs.update().where(runs.c.id==run_id).values(status='failed',error='Matching input could not be read'))
    failed=admin.get(PREFIX+'/status').json()['processing_states'][a['id']]
    assert failed=={'status':'failed','run_id':run_id,'error':'Matching input could not be read'}
    retried=admin.post(PREFIX+'/match',json={'company_id':a['id'],'automatic':True,'capture_method':'PASSIVE_QBO_BROWSER'})
    assert retried.status_code==200,retried.text
    assert retried.json()['run_id']!=run_id


def test_duplicate_capture_reports_no_new_and_preserves_processing_readiness(admin):
    a,_,_,_=setup(admin)
    body=payload(a)
    assert ingest(admin,body).status_code==200
    def state():return admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()
    assert state()['processing_states'][a['id']]['status']=='not_processed'
    # A repeat capture is unchanged, but must remain processable until a run exists.
    body.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat())
    assert ingest(admin,body).json()['unchanged']==1
    assert state()['items'][0]['no_new_transactions']
    assert state()['processing_states'][a['id']]['status']=='not_processed'
    identifier=admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()['run_id']
    assert state()['processing_states'][a['id']]=={'status':'queued','run_id':identifier}
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    storage=admin.app.state.storage
    process_run(storage,claim(storage))
    with storage.connection() as db:db.sa.execute(runs.update().where(runs.c.id==identifier).values(status='completed'))
    assert state()['processing_states'][a['id']]['status']=='completed'
    # Timestamp/batch changes do not make identical rows new work.
    body.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat())
    ingest(admin,body)
    assert state()['processing_states'][a['id']]['status']=='completed'
    # Changed rule evidence must re-enable processing even without new source IDs.
    body['rows'][0]['rule_id']='new-rule'
    body.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat())
    assert ingest(admin,body).json()['updated']==1
    assert not state()['items'][0]['no_new_transactions']
    assert state()['processing_states'][a['id']]['status']=='not_processed'


def test_new_counterpart_bank_data_reenables_company_processing(admin):
    a,b,_,_=setup(admin)
    ingest(admin,payload(a))
    identifier=admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()['run_id']
    assert admin.get(PREFIX+'/status').json()['processing_states'][a['id']]['status']=='queued'
    ingest(admin,payload(b,'realm-b',amount='15000.00',suffix='5354'))
    result=admin.get(PREFIX+'/status').json()
    assert result['processing_states'][a['id']]['status']=='not_processed'
    assert result['processing_states'][b['id']]['status']=='not_processed'


@pytest.mark.parametrize('row,expected',[
    ({'rule_id':'0'},False),({'rule_id':'-1'},False),({'accept_type':'MATCH','category_id':'1'},False),
    ({'rule_id':'r1'},True),({'rule_name':'Transfer rule'},True),({'category_source':'Bank Rule'},True),
    ({'category_source':'Manual'},False),
])
def test_rule_evidence_is_explicit(row,expected):
    from backend.app.pending_rules import rule_applied
    assert rule_applied(row)==expected

def test_idempotent_distinct_observations_changes_and_no_posting(admin):
    a,b,_,_=setup(admin);body=payload(a);body['declared_total']=559
    result=ingest(admin,body);assert result.status_code==200,result.text
    assert result.json()['inserted']==1 and not result.json()['complete']
    retry=ingest(admin,body).json();assert retry['unchanged']==1 and retry['inserted']==0
    changed=json.loads(json.dumps(body));changed['batch_id']=uuid.uuid4().hex;changed['captured_at']=datetime.now(timezone.utc).isoformat();changed['rows'][0].update(category_id='77',assessment_status='NEEDS_REVIEW')
    assert ingest(admin,changed).json()['updated']==1
    distinct=payload(a,identifier='9449:ofx');assert ingest(admin,distinct).json()['inserted']==1
    other=payload(b,'realm-b',amount='15000.00',suffix='5354');assert ingest(admin,other).json()['inserted']==1
    storage=admin.app.state.storage
    with storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(pending_observations)).scalar_one()==3
        assert db.sa.execute(select(func.count()).select_from(qbo_fetches)).scalar_one()==0
        data=[json.loads(v) for v in db.sa.execute(select(pending_observations.c.data)).scalars()]
    assert all(r['book_status']=='unknown' and not r['posting_instruction'] for r in data)
    assert any(r['accept_type']=='ADD' and r['assessment_status']=='NEEDS_REVIEW' for r in data)

def test_cross_company_match_uses_existing_engine_and_reuses_run(admin):
    a,b,_,_=setup(admin)
    for co,realm,amount,suffix in [(a,'realm-a','-15000.00','0143'),(b,'realm-b','15000.00','5354')]:assert ingest(admin,payload(co,realm,amount=amount,suffix=suffix)).status_code==200
    response=admin.post(PREFIX+'/match',json={'company_id':a['id']});assert response.status_code==200,response.text
    identifier=response.json()['run_id']
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    storage=admin.app.state.storage;run=claim(storage);process_run(storage,run)
    result=admin.get(f'/api/runs/{identifier}/transactions').json()
    assert result['focus_company']=='NGASW' and result['total']==1
    row=result['items'][0]['source'];assert row['kind']=='Intercompany' and row['otherAmount']==15000
    assert row['pendingObservation']['source_pending_id']=='9448:ofx' and row['postingApproved'] is False
    assert row['pendingObservation']['book_status']=='unknown'
    assert admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()=={'run_id':identifier,'reused':True}
    assert admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()['items'][0]['match_run_id']==identifier
    with storage.connection() as db:assert db.sa.execute(select(func.count()).select_from(runs)).scalar_one()==1

def test_unknown_zero_partial_gaps_and_stale(admin):
    a,_,_,_=setup(admin)
    status=lambda:admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()['items'][0]
    assert status()['observed'] is None and status()['complete'] is None
    body=payload(a);body.update(declared_total=559,page_start=300,has_more=True,pagination_gaps=True)
    assert not ingest(admin,body).json()['complete']
    assert status()['observed']==1 and status()['declared']==559
    old=payload(a,identifier='older');old['captured_at']=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat();assert ingest(admin,old).status_code==200
    # Latest source is selected by capture time, never import-arrival order.
    assert not status()['stale']
    zero=payload(a);zero.update(rows=[],observed_item_count=0,declared_total=0)
    assert ingest(admin,zero).json()['complete']
    assert status()['observed']==0 and status()['rows']==[] and status()['retained_observations']==2
    assert admin.post(PREFIX+'/match',json={'company_id':a['id']}).status_code==409

def test_invalid_payloads_scoping_and_secret_redaction(admin):
    a,b,ba,bb=setup(admin)
    body=payload(a)
    assert ingest(admin,{**body,'realm_id':'wrong'}).status_code==403
    assert ingest(admin,{**body,'qbo_bank_account_id':'unknown'}).status_code==403
    assert ingest(admin,{**body,'company_id':b['id']}).status_code==403
    assert ingest(admin,{**body,'realm_id':''}).status_code==422
    assert admin.post(PREFIX+'/import',content='{bad',headers={'Content-Type':'application/json'}).status_code==422
    oversized=admin.post(PREFIX+'/import',content=b' '* (MAX_BYTES+1),headers={'Content-Type':'application/json'});assert oversized.status_code==413
    malicious={**body,'authorization':'do-not-reflect-this-secret'};response=ingest(admin,malicious)
    assert response.status_code==422 and 'do-not-reflect' not in response.text
    assert ingest(admin,{**body,'rows':[dict(body['rows'][0],qbo_bank_account_id='564')]}).status_code==422
    assert ingest(admin,{**body,'rows':[body['rows'][0],body['rows'][0]],'observed_item_count':2,'declared_total':2}).status_code==422
    assert ingest(admin,{**body,'rows':[dict(body['rows'][0],amount='NaN')]}).status_code==422

def test_pair_scope_one_time_expiry_and_revocation(admin):
    a,b,_,_=setup(admin)
    code=admin.post(PREFIX+'/pair',json={'company_ids':[a['id']]}).json()['pairing_code']
    assert admin.post(PREFIX+'/exchange',json={'code':code}).status_code==403
    exchanged=admin.post(PREFIX+'/exchange',json={'code':code},headers={'Origin':ORIGIN});assert exchanged.status_code==200,exchanged.text
    token=exchanged.json()['access_token'];headers={'Origin':ORIGIN,'Authorization':'Bearer '+token}
    assert admin.post(PREFIX+'/exchange',json={'code':code},headers={'Origin':ORIGIN}).status_code==401
    result=admin.get(PREFIX+'/status',headers=headers);assert result.status_code==200
    assert admin.get(PREFIX+'/status',headers={'Authorization':'Bearer '+token,'X-Transfer-Desk-Extension':ORIGIN}).status_code==200
    assert {r['company_id'] for r in result.json()['items']}=={a['id']}
    assert ingest(admin,payload(b,'realm-b'),headers=headers).status_code==403
    assert admin.post(PREFIX+'/pair',json={'company_ids':[b['id']]},headers=headers).status_code==403
    assert admin.get('/api/registry',headers=headers).status_code==200  # Cookie, not bearer, authenticates legacy route.
    admin.post('/api/auth/logout')
    assert admin.get(PREFIX+'/status',headers=headers).status_code==401
    assert admin.get('/api/registry',headers=headers).status_code==401
    assert ingest(admin,payload(a)).status_code==401

def test_access_token_is_bound_to_the_extension_that_exchanged_it(admin,monkeypatch):
    a,_,_,_=setup(admin)
    other='chrome-extension://'+'b'*32
    monkeypatch.setenv('QBO_PENDING_EXTENSION_ORIGINS',ORIGIN+','+other)
    code=admin.post(PREFIX+'/pair',json={'company_ids':[a['id']]}).json()['pairing_code']
    response=admin.post(PREFIX+'/exchange',json={'code':code},headers={'Origin':ORIGIN})
    assert response.status_code==200
    authorization='Bearer '+response.json()['access_token']
    assert admin.get(PREFIX+'/status',headers={'Origin':ORIGIN,'Authorization':authorization}).status_code==200
    assert admin.get(PREFIX+'/status',headers={'Origin':other,'Authorization':authorization}).status_code==401


def test_reset_ends_old_extension_capture_authorization(admin):
    from backend.reset_test_data import reset
    a,_,_,_=setup(admin)
    code=admin.post(PREFIX+'/pair',json={'company_ids':[a['id']]}).json()['pairing_code']
    exchanged=admin.post(PREFIX+'/exchange',json={'code':code},headers={'Origin':ORIGIN})
    assert exchanged.status_code==200
    headers={'Origin':ORIGIN,'Authorization':'Bearer '+exchanged.json()['access_token']}
    assert admin.get(PREFIX+'/status',headers=headers).status_code==200
    reset(admin.app.state.storage,apply=True)
    assert admin.get(PREFIX+'/status',headers=headers).status_code==401
    assert ingest(admin,payload(a),headers=headers).status_code==401
    assert admin.get(PREFIX+'/status').json()['items'][0]['source']=='Not captured yet'

def test_extension_bridge_requires_https_when_enabled(admin,monkeypatch):
    monkeypatch.setenv('QBO_PENDING_REQUIRE_HTTPS','true')
    response=admin.post(PREFIX+'/exchange',json={'code':'x'*32},headers={'Origin':ORIGIN})
    assert response.status_code==403
    assert response.json()['detail']=='Pending synchronization requires HTTPS'

def test_concurrent_same_batch_inserts_once(admin):
    a,_,_,_=setup(admin);body=payload(a)
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:ingest(admin,body),range(2)))
    assert all(r.status_code==200 for r in results),[r.text for r in results]
    assert sum(r.json()['inserted'] for r in results)==1

def test_selected_company_assignments_and_viewer_cannot_ingest(admin):
    a,b,_,_=setup(admin)
    from backend.app.auth import create_user
    storage=admin.app.state.storage
    create_user(storage,'scoped','Scoped reviewer','A-long-scoped-password-123',role='reviewer',team={'customer_ids':[a['customer_id']],'assignment_mode':'selected','company_ids':[a['id']]})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'scoped','password':'A-long-scoped-password-123'})
    assert {r['company_id'] for r in admin.get(PREFIX+'/status').json()['items']}=={a['id']}
    assert ingest(admin,payload(b,'realm-b')).status_code==403
    assert admin.post(PREFIX+'/mapping',json={'company_id':a['id'],'bank_account_id':'0'*32,'realm_id':'x','qbo_bank_account_id':'1','ownership_confirmed':True}).status_code==403
    create_user(storage,'view','Viewer','A-long-viewer-password-123',role='viewer')
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'view','password':'A-long-viewer-password-123'})
    assert ingest(admin,payload(a)).status_code==403
    assert admin.post(PREFIX+'/pair',json={'company_ids':[a['id']]}).status_code==403

def test_duplicate_amount_ids_stay_ambiguous_and_old_capture_not_overwrite(admin):
    a,b,_,_=setup(admin);left=payload(a);left['rows'].append({**left['rows'][0],'source_pending_id':'duplicate-economic-looking'});left.update(observed_item_count=2,declared_total=2)
    assert ingest(admin,left).json()['inserted']==2
    assert ingest(admin,payload(b,'realm-b',amount='15000.00',suffix='5354')).status_code==200
    older=payload(a);older['captured_at']=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat();older['rows'][0]['amount']='-1.00'
    assert ingest(admin,older).json()['rejected']==1
    identifier=admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()['run_id']
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    process_run(admin.app.state.storage,claim(admin.app.state.storage))
    groups=admin.get(f'/api/runs/{identifier}/transactions').json()['items']
    assert len(groups)==2 and all(g['source']['matchStatus']=='suggested' for g in groups)


def test_extension_cors_expiry_and_stale_captures(admin):
    a,_,_,_=setup(admin)
    response=admin.options(PREFIX+'/exchange',headers={'Origin':ORIGIN,'Access-Control-Request-Method':'POST','Access-Control-Request-Headers':'authorization,content-type'})
    assert response.status_code==204 and response.headers['access-control-allow-origin']==ORIGIN
    assert admin.options('/api/runs',headers={'Origin':ORIGIN,'Access-Control-Request-Method':'POST'}).status_code==400
    assert admin.get(PREFIX+'/status',headers={'Origin':'chrome-extension://'+'b'*32}).status_code==403
    body=payload(a);body['captured_at']=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat();assert ingest(admin,body).status_code==200
    assert admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()['items'][0]['stale']
    assert admin.post(PREFIX+'/match',json={'company_id':a['id']}).status_code==409
    code=admin.post(PREFIX+'/pair',json={'company_ids':[a['id']]}).json()['pairing_code']
    from backend.app.database import pending_tokens
    with admin.app.state.storage.connection() as db:db.sa.execute(pending_tokens.update().values(expires=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()))
    assert admin.post(PREFIX+'/exchange',json={'code':code},headers={'Origin':ORIGIN}).status_code==401


def test_pending_runs_and_import_blobs_protected_on_legacy_routes(admin):
    a,b,_,_=setup(admin)
    ingest(admin,payload(a));ingest(admin,payload(b,'realm-b',amount='15000.00',suffix='5354'))
    run_id=admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()['run_id']
    import_id=admin.app.state.storage.get_run(run_id)['import_id']
    from backend.app.auth import create_user
    create_user(admin.app.state.storage,'limited','Limited reviewer','A-long-limited-password-123',role='reviewer',team={'customer_ids':[a['customer_id']],'assignment_mode':'selected','company_ids':[a['id']]})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'limited','password':'A-long-limited-password-123'})
    assert admin.get('/api/runs/'+run_id).status_code==403
    assert admin.get('/api/imports/'+import_id).status_code==403
    assert admin.get('/api/runs').json()['items']==[]
