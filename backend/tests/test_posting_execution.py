"""Full accounting cycle against a deterministic, idempotent QBO test double."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import threading
import httpx
import openpyxl
import pytest
from sqlalchemy import select,func
from backend.tests.test_admin import admin,company,account,PASSWORD
from backend.tests.test_api import run_sync
from backend.tests.test_posting_plans import posting,prepare,transfer
from backend.app import qbo_client as api
from backend.app.database import (users,workspace_preferences,posting_operations,posting_receipts,posting_attempts,
    posting_aliases,posting_identities,qbo_connections,qbo_bank_links,accounts,runs,observations)
from backend.app.storage import now


@pytest.fixture
def execution(posting,monkeypatch):
    client,body,records,calls,co,*_=posting;storage=client.app.state.storage
    with storage.connection() as db:
        db.sa.execute(users.update().values(team_details=json.dumps({'posting_mode':'unlimited'})))
        db.sa.execute(workspace_preferences.insert().values(key='posting_policy',data=json.dumps({'second_approval':False}),version=1,updated=now()))
    monkeypatch.setenv('QBO_WRITE_ENABLED','true');monkeypatch.setenv('QBO_PRODUCTION_WRITE_ENABLED','false')
    books={};requests={};writes=[];lock=threading.Lock();state={'lose_response':False,'bad_receipt':False,'reject_realm':None,'read_failure':False,'closed':None,'on_post':None}
    original_query=api.query_all
    def realm(company_id):
        with storage.connection() as db:return db.sa.execute(select(qbo_connections.c.realm_id).where(qbo_connections.c.company_id==company_id)).scalar_one()
    def query(storage,company_id,entity,where):
        base=original_query(storage,company_id,entity,where)
        if entity=='Account':return base
        return base+[deepcopy(r) for (r_realm,r_entity,_),r in books.items() if r_realm==realm(company_id) and r_entity==entity]
    def get(storage,company_id,path,params=None):
        if path=='preferences':return {'Preferences':{'AccountingInfoPrefs':{'BookCloseDate':state['closed']} if state['closed'] else {},'CurrencyPrefs':{'HomeCurrency':{'value':'USD'}}}}
        entity_name,identifier=path.split('/')
        entity=next(e for e in api.ENTITIES if e.lower()==entity_name)
        record=books.get((realm(company_id),entity,identifier)) or next((r for r in records.get(entity,[]) if str(r.get('Id'))==identifier),None)
        if state['read_failure']:raise api.HTTPException(502,'Verification temporarily unavailable.')
        if record is None:raise api.HTTPException(404,'Record not found.')
        record=deepcopy(record)
        if state['bad_receipt']:record['TxnDate']='2026-06-12'
        return {entity:record}
    def post(url,*,payload=None,params=None,headers=None,**kwargs):
        # Parsed URL and request identities are inspected without real transport.
        parts=url.split('/');target_realm=parts[-2];entity=next(e for e in api.ENTITIES if e.lower()==parts[-1])
        assert url.startswith('https://sandbox-quickbooks.api.intuit.com/v3/company/')
        if state['on_post']:state['on_post']()
        if state['reject_realm']==target_realm:return httpx.Response(400,json={'Fault':{'Error':[{'code':'2020'}]}})
        key=(target_realm,params['requestid'])
        with lock:
            if key in requests:
                assert requests[key][0]==payload,'A retried request changed its payload'
                return httpx.Response(200,json={entity:deepcopy(requests[key][1])})
            identifier=str(payload.get('Id') or 100+len(writes))
            existing=books.get((target_realm,entity,identifier)) or next((r for r in records.get(entity,[]) if str(r.get('Id'))==identifier),{})
            if payload.get('Id') and str(payload.get('SyncToken'))!=str(existing.get('SyncToken')):
                return httpx.Response(400,json={'Fault':{'Error':[{'code':'2020'}]}})
            record={**deepcopy(existing),**deepcopy(payload),'Id':identifier,'SyncToken':str(int(existing.get('SyncToken','-1'))+1)}
            record.pop('sparse',None)
            requests[key]=(deepcopy(payload),record);books[(target_realm,entity,identifier)]=record
            writes.append((target_realm,entity,params['requestid'],deepcopy(payload)))
        if state['lose_response']:
            state['lose_response']=False
            raise httpx.ReadTimeout('Response lost after successful create')
        return httpx.Response(200,json={entity:deepcopy(record)},headers={'intuit_tid':'test-correlation'})
    # A named JSON parameter must remain named json for httpx compatibility.
    def transport(url,**kwargs):return post(url,payload=kwargs.pop('json'),**kwargs)
    monkeypatch.setattr(api,'query_all',query);monkeypatch.setattr(api,'get',get);monkeypatch.setattr('httpx.post',transport)
    return posting,state,books,writes,requests


def configure(execution,plan=None,**changes):
    posting=execution[0];client=posting[0];plan=plan or prepare(posting)
    options={'expected_revision':plan['revision'],'operations':[{'company_id':o['company_id'],'mode':'create'} for o in plan['operations']],
        'source_references':{s['source_id']:s.get('bank_reference') or 'BANK-'+s['account']+'-'+str(i) for i,s in enumerate(plan['statement_dates'])},
        'reason':'Verified bank references and accounting treatment.','identities_confirmed':True,'absence_confirmed':True}
    options.update(changes)
    response=client.post('/api/qbo/posting-plans/'+plan['id']+'/configure',json=options)
    assert response.status_code==200,response.text
    return response.json(),options


def execute(execution,plan,retry=False):
    return execution[0][0].post('/api/qbo/posting-plans/'+plan['id']+'/execute',json={'expected_revision':plan['revision'],'confirmation_hash':plan['confirmation_hash'],'retry':retry})


def test_import_match_approve_post_verify_export_and_repeated_click(execution):
    posting,state,books,writes,_=execution;client,body,*_=posting
    plan,_=configure(execution)
    response=execute(execution,plan)
    assert response.status_code==200,response.text
    result=response.json();assert result['status']=='posted'
    assert len(writes)==1
    assert result['operations'][0]['receipt']['qbo_id']=='100'
    assert execute(execution,plan).json()['status']=='posted' and len(writes)==1
    groups=client.get(f"/api/runs/{body['run_id']}/transactions").json()['items']
    assert all(g['source']['postingApproved'] and g['source']['qboPosting']['status']=='posted' for g in groups)
    timeline=client.get(f"/api/activity/transactions/{body['run_id']}/{body['transaction_id']}").json()['items']
    assert any(item['action']=='QBO accounting verified' for item in timeline)
    download=client.get(f"/api/runs/{body['run_id']}/export.xlsx",params={'review_status':'posted'})
    workbook=openpyxl.load_workbook(BytesIO(download.content));values=list(workbook['Interbank'].values)
    assert len(values)>1 and values[1][19]=='posted' and '100' in values[1][20] and 'Transfer' in values[1][20]
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_receipts)).scalar_one()==1
        assert db.sa.execute(select(func.count()).select_from(posting_attempts)).scalar_one()==1


def test_timeout_after_success_reuses_request_and_does_not_duplicate(execution):
    posting,state,books,writes,_=execution;plan,_=configure(execution);state['lose_response']=True
    result=execute(execution,plan).json();assert result['status']=='uncertain' and len(writes)==1
    assert execute(execution,plan).status_code==409
    result=execute(execution,plan,retry=True).json()
    assert result['status']=='posted' and len(writes)==1
    with posting[0].app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_attempts)).scalar_one()==2


def test_success_response_without_correct_readback_is_not_posted(execution):
    _,state,_,writes,_=execution;plan,_=configure(execution);state['bad_receipt']=True
    result=execute(execution,plan).json();assert result['status']=='uncertain'
    assert not result['operations'][0]['receipt']
    state['bad_receipt']=False
    assert execute(execution,plan,retry=True).json()['status']=='posted' and len(writes)==1


def test_existing_entry_links_without_a_qbo_write(execution):
    posting,_,_,writes,_=execution;posting[2]['Transfer']=[transfer()]
    plan=prepare(posting)
    configured,_=configure(execution,plan,operations=[{'company_id':posting[4]['id'],'mode':'link','entity_type':'Transfer','qbo_id':'7'}])
    result=execute(execution,configured).json()
    assert result['status']=='linked' and not writes
    groups=posting[0].get(f"/api/runs/{posting[1]['run_id']}/transactions").json()['items']
    assert all(not g['source']['postingApproved'] for g in groups)


def test_qbo_pending_match_candidate_blocks_a_new_create(execution):
    posting,_,_,writes,_=execution;client,body,*_=posting
    with client.app.state.storage.connection() as db:
        row=db.sa.execute(select(observations).where(observations.c.run_id==body['run_id'])).mappings().first()
        value=json.loads(row['data'])
        value['pending_observation']={'source_pending_id':'already-matched-row','accept_type':'MATCH'}
        db.sa.execute(observations.update().where(observations.c.id==row['id']).values(data=json.dumps(value)))
    plan=prepare(posting)
    options={'expected_revision':plan['revision'],'operations':[{'company_id':o['company_id'],'mode':'create'} for o in plan['operations']],
             'source_references':{s['source_id']:s.get('bank_reference') or 'BANK-'+s['account'] for s in plan['statement_dates']},
             'reason':'Verified bank references and accounting treatment.','identities_confirmed':True,'absence_confirmed':True}
    response=client.post('/api/qbo/posting-plans/'+plan['id']+'/configure',json=options)
    assert response.status_code==409 and 'possible match' in response.text
    assert not writes


def test_transfer_correction_preserves_unrelated_fields(execution):
    posting,_,books,writes,_=execution
    posting[2]['Transfer']=[transfer(ToAccountRef={'value':'99'},PrivateNote='Incorrect bank',DepartmentRef={'value':'44'})]
    plan=prepare(posting)
    configured,_=configure(execution,plan,operations=[{'company_id':posting[4]['id'],'mode':'correct','entity_type':'Transfer','qbo_id':'7','unreconciled_confirmed':True}])
    assert configured['operations'][0]['changes']['ToAccountRef']['before']=={'value':'99'}
    assert 'baseline' not in configured['operations'][0]
    result=execute(execution,configured).json();assert result['status']=='posted'
    record=books[('123456','Transfer','7')]
    assert record['DepartmentRef']=={'value':'44'} and record['ToAccountRef']=={'value':'32'}
    assert writes[0][3]['SyncToken']=='2'


def test_stale_sync_token_blocks_correction_before_write(execution):
    posting,_,_,writes,_=execution;posting[2]['Transfer']=[transfer(ToAccountRef={'value':'99'})]
    plan,_=configure(execution,operations=[{'company_id':posting[4]['id'],'mode':'correct','entity_type':'Transfer','qbo_id':'7','unreconciled_confirmed':True}])
    posting[2]['Transfer'][0]['SyncToken']='3'
    response=execute(execution,plan)
    assert response.status_code==409 and not writes


@pytest.mark.parametrize('guard',['write','allowance','second_approval','closed','approval'])
def test_execution_rechecks_guardrails(execution,monkeypatch,guard):
    posting,state,_,writes,_=execution;client=posting[0];plan,_=configure(execution)
    if guard=='write':monkeypatch.setenv('QBO_WRITE_ENABLED','false')
    elif guard=='closed':state['closed']='2026-06-30'
    elif guard=='allowance':
        with client.app.state.storage.connection() as db:db.sa.execute(users.update().values(team_details='{}'))
    elif guard=='approval':
        from backend.app.database import reviews
        with client.app.state.storage.connection() as db:db.sa.execute(reviews.update().values(version=2))
    else:
        with client.app.state.storage.connection() as db:db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key=='posting_policy').values(data=json.dumps({'second_approval':True}),version=2))
    response=execute(execution,plan)
    assert response.status_code in (403,409),response.text
    assert not writes


def test_payload_and_confirmation_are_immutable(execution):
    posting,_,_,writes,_=execution;plan,_=configure(execution);client=posting[0]
    assert client.post('/api/qbo/posting-plans/'+plan['id']+'/execute',json={'expected_revision':plan['revision'],'confirmation_hash':'0'*64}).status_code==409
    with client.app.state.storage.connection() as db:
        operation=db.sa.execute(select(posting_operations).where(posting_operations.c.id==plan['operations'][0]['id'])).mappings().one()
        data=json.loads(operation['data']);data['payload']['Amount']='901'
        db.sa.execute(posting_operations.update().where(posting_operations.c.id==operation['id']).values(data=json.dumps(data)))
    assert execute(execution,plan).status_code==409 and not writes


def test_concurrent_submissions_create_only_once(execution):
    posting,state,_,writes,_=execution;plan,_=configure(execution)
    from backend.app.posting_routes import ExecuteRequest
    from backend.app.services.posting_execution import execute as execute_service
    user=posting[0].get('/api/auth/me').json();entered=threading.Event();release=threading.Event()
    def pause():entered.set();assert release.wait(10)
    state['on_post']=pause
    body=ExecuteRequest(expected_revision=plan['revision'],confirmation_hash=plan['confirmation_hash'])
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(execute_service,posting[0].app.state.storage,plan['id'],body,user)
        assert entered.wait(10)
        resolution=posting[0].post('/api/qbo/posting-plans/'+plan['id']+'/resolve-existing',json={'expected_revision':plan['revision'],'confirmation_hash':plan['confirmation_hash'],'operation_id':plan['operations'][0]['id'],'qbo_id':'100','identity_confirmed':True,'reason':'Verify the in-flight QBO record identity.'})
        assert resolution.status_code==409 and 'flight' in resolution.text
        with pytest.raises(api.HTTPException):execute_service(posting[0].app.state.storage,plan['id'],body,user)
        release.set();assert first.result()['status']=='posted'
    assert len(writes)==1


def other_company(execution):
    posting=execution[0];client=posting[0];other=company(client,'OTHER');bank=account(client,other,'0143');storage=client.app.state.storage
    with storage.connection() as db:
        db.sa.execute(accounts.update().where(accounts.c.id==bank['id']).values(currency='USD'))
        token=api.encrypt_tokens({'access_token':'private-access','refresh_token':'private-refresh','_client_id':'test-app'})
        from datetime import datetime,timedelta,timezone
        db.sa.execute(qbo_connections.insert().values(company_id=other['id'],environment='sandbox',realm_id='654321',status='connected',tokens_encrypted=token,
            expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),company_info='{}',created=now(),updated=now()))
        db.sa.execute(qbo_bank_links.insert().values(company_id=other['id'],qbo_account_id='33',bank_account_id=bank['id'],updated=now()))
    posting[2]['Account'] += [{'Id':'33','Active':True,'AccountType':'Bank','CurrencyRef':{'value':'USD'}},
        {'Id':'40','Active':True,'AccountType':'Other Current Asset','CurrencyRef':{'value':'USD'}},
        {'Id':'41','Active':True,'AccountType':'Other Current Liability','CurrencyRef':{'value':'USD'}}]
    return other,bank


def intercompany(execution):
    posting=execution[0];client=posting[0];co=posting[4];out=posting[5];other,bank=other_company(execution)
    manifest={'focus_company':co['code'],'files':[{'company':c['code'],'bank_account_id':b['id']} for c,b in [(co,out),(other,bank)]]}
    imported=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('interco-out.csv','Date,Description,Amount\n2026-06-10,Transfer to OTHER CHECKING xxx0143,-900.00\n')),
        ('files',('interco-in.csv','Date,Description,Amount\n2026-06-10,Transfer from NGASW CHECKING xxx5504,900.00\n'))]).json()
    run=run_sync(client,imported)
    group=next(g for g in client.get(f'/api/runs/{run}/transactions').json()['items'] if g['source'].get('otherCompany')=='OTHER')
    approved=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','expected_version':0})
    assert approved.status_code==200,approved.text
    posting[1].update(run_id=run,transaction_id=group['id'],candidate_id=group['source']['id'])
    choices=[{'company_id':co['id'],'mode':'create','due_account_id':'40'},{'company_id':other['id'],'mode':'create','due_account_id':'41'}]
    return choices,other


def test_direct_intercompany_posts_two_journals_from_saved_mappings(execution):
    posting,_,_,writes,_=execution
    choices,other=intercompany(execution)
    client,body=posting[:2]
    for account in posting[2]['Account']:
        if account['Id'] in ('40','41'):account['Name']='Intercompany '+account['Id']
    pair={'company_a':choices[0]['company_id'],'company_b':choices[1]['company_id'],
          'account_a':'Intercompany 40','account_b':'Intercompany 41'}
    with client.app.state.storage.connection() as db:
        db.sa.execute(workspace_preferences.insert().values(key='intercompany_accounts',data=json.dumps([pair]),version=1,updated=now()))
        rows=list(db.sa.execute(select(observations).where(observations.c.run_id==body['run_id'])).mappings())
        for i,row in enumerate(rows):
            value=json.loads(row['data']);value['pending_observation']={'source_pending_id':f'interco-{i}','accept_type':'ADD'}
            db.sa.execute(observations.update().where(observations.c.id==row['id']).values(data=json.dumps(value)))
    response=client.post('/api/qbo/posting-plans/auto',json=body)
    assert response.status_code==200,response.text
    assert response.json()['status']=='posted' and len(writes)==2
    assert all(o['entity_type']=='JournalEntry' and o['receipt'] for o in response.json()['operations'])
    assert client.post('/api/qbo/posting-plans/auto',json=body).status_code==409
    assert len(writes)==2


def test_intercompany_partial_failure_retries_only_unconfirmed_realm(execution):
    posting,state,_,writes,_=execution;choices,other=intercompany(execution)
    plan,_=configure(execution,operations=choices)
    state['reject_realm']=plan['operations'][1]['realm_id']
    response=execute(execution,plan)
    assert response.status_code==200,response.text
    result=response.json();assert result['status']=='partial' and len(writes)==1
    assert [o['status'] for o in result['operations']]==['confirmed','failed']
    first_id=result['operations'][0]['receipt']['qbo_id'];state['reject_realm']=None
    result=execute(execution,plan,retry=True).json()
    assert result['status']=='posted' and len(writes)==2
    assert result['operations'][0]['receipt']['qbo_id']==first_id
    assert all(o['entity_type']=='JournalEntry' for o in result['operations'])


def test_intercompany_existing_one_side_links_and_creates_only_missing_side(execution):
    posting,_,books,writes,_=execution;choices,other=intercompany(execution)
    books[('123456','JournalEntry','70')]={'Id':'70','SyncToken':'1','TxnDate':'2026-06-10','CurrencyRef':{'value':'USD'},'Line':[
        {'Id':'1','Amount':900,'Description':'Old bank description','DetailType':'JournalEntryLineDetail','JournalEntryLineDetail':{'PostingType':'Credit','AccountRef':{'value':'31'}}},
        {'Id':'2','Amount':900,'Description':'Old ledger description','DetailType':'JournalEntryLineDetail','JournalEntryLineDetail':{'PostingType':'Debit','AccountRef':{'value':'40'}}}]}
    choices[0].update(mode='link',entity_type='JournalEntry',qbo_id='70')
    plan,_=configure(execution,operations=choices)
    result=execute(execution,plan).json()
    assert result['status']=='posted' and len(writes)==1 and writes[0][0]=='654321'
    assert next(o for o in result['operations'] if o['company_id']==posting[4]['id'])['receipt']['kind']=='link'
    groups=posting[0].get(f"/api/runs/{posting[1]['run_id']}/transactions").json()['items']
    linked=next(g['source'] for g in groups if g['source'].get('qboPosting'))
    assert linked['qboPosting']['source_status']=='linked' and not linked['postingApproved']


def test_account_based_purchase_correction_keeps_unrelated_class_fields(execution):
    posting,_,books,writes,_=execution;choices,other=intercompany(execution)
    posting[2]['Purchase']=[{'Id':'71','SyncToken':'3','TxnDate':'2026-06-10','CurrencyRef':{'value':'USD'},'TotalAmt':900,'AccountRef':{'value':'31'},'PrivateNote':'Preserve memo',
        'Line':[{'Id':'4','Amount':900,'Description':'Wrong category','DetailType':'AccountBasedExpenseLineDetail',
                 'AccountBasedExpenseLineDetail':{'AccountRef':{'value':'99'},'ClassRef':{'value':'class-7'}}}]}]
    choices[0].update(mode='correct',entity_type='Purchase',qbo_id='71',unreconciled_confirmed=True,
        line_changes=[{'line_id':'4','account_id':'40','description':'AV_Approved due from OTHER'}])
    plan,_=configure(execution,operations=choices)
    result=execute(execution,plan).json();assert result['status']=='posted'
    record=books[('123456','Purchase','71')]
    assert record['PrivateNote']=='Preserve memo'
    assert record['Line'][0]['AccountBasedExpenseLineDetail']['ClassRef']=={'value':'class-7'}
    assert record['Line'][0]['AccountBasedExpenseLineDetail']['AccountRef']=={'value':'40'}


def revised_import(execution,options,additional=False):
    posting=execution[0];client=posting[0];co=posting[4]
    references={s['account']:options['source_references'][s['source_id']] for s in options['_statements']}
    files=[]
    for bank,description,amount in [(posting[5],'Transfer to CHECKING xxx5354',-900),(posting[6],'Transfer from CHECKING xxx5504',900)]:
        text='Date,Description,Amount,Transaction ID\n'+f"2026-06-10,{description} revised export,{amount},{references[bank['last_four']]}\n"
        if additional:text+=f"2026-06-10,{description} revised export,{amount},{references[bank['last_four']]}-SECOND\n"
        files.append(('files',(bank['last_four']+'-revised.csv',text)))
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':b['id']} for b in posting[5:7]]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=files)
    assert response.status_code==200,response.text
    return run_sync(client,response.json())


def test_revised_exports_carry_receipts_without_a_second_approval_or_post(execution):
    posting,_,_,writes,_=execution;client=posting[0];plan,options=configure(execution);options['_statements']=plan['statement_dates']
    assert execute(execution,plan).json()['status']=='posted'
    run=revised_import(execution,options)
    groups=client.get(f'/api/runs/{run}/transactions').json()['items']
    assert len(groups)==2 and all(g['source']['qboPosting']['status']=='posted' for g in groups)
    current=client.get('/api/qbo/posting-plans',params={'run_id':run,'source_id':groups[0]['source']['sourceId']}).json()['plan']
    assert current['id']==plan['id'] and current['status']=='posted' and len(writes)==1
    assert client.get('/api/transactions',params={'customer_id':posting[4]['customer_id']}).json()['total']==2
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_identities)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(posting_aliases)).scalar_one()==4


def test_legitimate_identical_transactions_are_not_deduplicated_by_amount_date(execution):
    posting,_,_,writes,_=execution;client=posting[0];first,options=configure(execution);options['_statements']=first['statement_dates']
    assert execute(execution,first).json()['status']=='posted'
    run=revised_import(execution,options,additional=True)
    groups=client.get(f'/api/runs/{run}/transactions').json()['items']
    assert sum(bool(g['source'].get('qboPosting')) for g in groups)==2
    group=next(g for g in groups if not g['source'].get('qboPosting') and g['source']['matchStatus']=='matched')
    response=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','expected_version':0})
    assert response.status_code==200,response.text
    posting[1].update(run_id=run,transaction_id=group['id'],candidate_id=group['source']['id'])
    plan,_=configure(execution,distinct_transactions_confirmed=True)
    result=execute(execution,plan).json()
    assert result['status']=='posted' and len(writes)==2 and first['id']!=result['id']


def test_failed_operation_can_be_repreviewed_but_uncertain_operation_cannot(execution):
    posting,state,_,writes,_=execution;plan,options=configure(execution);state['reject_realm']='123456'
    failed=execute(execution,plan).json();assert failed['status']=='failed' and not writes
    state['reject_realm']=None
    repaired,_=configure(execution,failed)
    assert repaired['revision']>plan['revision'] and repaired['confirmation_hash']!=plan['confirmation_hash']
    state['lose_response']=True
    uncertain=execute(execution,repaired).json();assert uncertain['status']=='uncertain'
    options['expected_revision']=uncertain['revision']
    response=posting[0].post('/api/qbo/posting-plans/'+uncertain['id']+'/configure',json=options)
    assert response.status_code==409


def test_partial_repreview_retains_the_confirmed_operation_identity(execution):
    posting,state,_,writes,_=execution;choices,_=intercompany(execution);plan,_=configure(execution,operations=choices)
    state['reject_realm']=plan['operations'][1]['realm_id'];partial=execute(execution,plan).json()
    confirmed=partial['operations'][0]['id'];state['reject_realm']=None
    repaired,_=configure(execution,partial,operations=choices)
    assert repaired['operations'][0]['id']==confirmed
    result=execute(execution,repaired,retry=True).json()
    assert result['status']=='posted' and len(writes)==2


def test_group_journals_preserve_each_actual_bank_member(execution):
    posting=execution[0];client=posting[0];co=posting[4];other,bank=other_company(execution);second=account(client,other,'0218')
    with client.app.state.storage.connection() as db:
        db.sa.execute(accounts.update().where(accounts.c.id==second['id']).values(currency='USD'))
        db.sa.execute(qbo_bank_links.insert().values(company_id=other['id'],qbo_account_id='34',bank_account_id=second['id'],updated=now()))
    posting[2]['Account'].append({'Id':'34','Active':True,'AccountType':'Bank','CurrencyRef':{'value':'USD'}})
    manifest={'focus_company':co['code'],'files':[{'company':c['code'],'bank_account_id':b['id']} for c,b in [(co,posting[6]),(other,bank),(other,second)]]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('group-in.csv','Date,Description,Amount\n2026-05-18,Funds Transfer,200\n2026-05-18,Funds Transfer,200\n')),
        ('files',('group-out1.csv','Date,Description,Amount\n2026-05-18,Transfer to CHECKING xxx5354,-200\n')),
        ('files',('group-out2.csv','Date,Description,Amount\n2026-05-18,Transfer to CHECKING xxx5354,-200\n'))])
    assert response.status_code==200,response.text
    run=run_sync(client,response.json());groups=client.get(f'/api/runs/{run}/transactions').json()['items']
    group=next(g for g in groups if g['source'].get('groupReconciliation'));source=group['source']
    response=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':source['id'],'decision':'Reviewed','expected_version':0,'note':'Approve each actual member as a group.'})
    assert response.status_code==200,response.text
    posting[1].update(run_id=run,transaction_id=group['id'],candidate_id=source['id'])
    choices=[{'company_id':co['id'],'mode':'create','due_account_id':'41'},{'company_id':other['id'],'mode':'create','due_account_id':'40'}]
    plan,_=configure(execution,operations=choices,group_representation_confirmed=True)
    assert len(plan['statement_dates'])==4
    assert all(len(o['payload']['Line'])==4 for o in plan['operations'])
    result=execute(execution,plan).json();assert result['status']=='posted'
    assert len(execution[3])==2


def test_verify_returned_identity_after_writes_have_been_disabled(execution,monkeypatch):
    _,state,_,writes,_=execution;plan,_=configure(execution);state['read_failure']=True
    result=execute(execution,plan).json();assert result['status']=='uncertain' and len(writes)==1
    state['read_failure']=False;monkeypatch.setenv('QBO_WRITE_ENABLED','false')
    result=execute(execution,plan,retry=True).json()
    assert result['status']=='posted' and len(writes)==1


def test_manual_unknown_outcome_resolution_records_an_existing_link_not_a_claimed_create(execution,monkeypatch):
    posting,state,_,writes,_=execution;plan,_=configure(execution);state['lose_response']=True
    result=execute(execution,plan).json();assert result['status']=='uncertain'
    monkeypatch.setenv('QBO_WRITE_ENABLED','false');state['closed']='2026-06-30'
    response=posting[0].post('/api/qbo/posting-plans/'+plan['id']+'/resolve-existing',json={'expected_revision':plan['revision'],'confirmation_hash':plan['confirmation_hash'],
        'operation_id':plan['operations'][0]['id'],'qbo_id':'100','reason':'Verified this exact QBO entry and bank references manually.','identity_confirmed':True})
    assert response.status_code==200,response.text
    result=response.json();assert result['status']=='linked' and len(writes)==1
    assert result['operations'][0]['receipt']['resolution']=='manual_existing_identity'
    assert result['operations'][0]['receipt']['kind']=='link'


def test_link_existing_in_closed_books_without_enabling_writes(execution,monkeypatch):
    posting,state,_,writes,_=execution;posting[2]['Transfer']=[transfer()];state['closed']='2026-06-30';monkeypatch.setenv('QBO_WRITE_ENABLED','false')
    plan,_=configure(execution,operations=[{'company_id':posting[4]['id'],'mode':'link','entity_type':'Transfer','qbo_id':'7'}])
    assert not plan['write_enabled'] and plan['execution_allowed']
    result=execute(execution,plan).json();assert result['status']=='linked' and not writes


def test_independent_manager_approval_and_posting_limit(execution):
    posting=execution[0];client=posting[0]
    with client.app.state.storage.connection() as db:db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key=='posting_policy').values(data=json.dumps({'second_approval':True}),version=2))
    plan,_=configure(execution)
    saved=client.get('/api/qbo/posting-plans/'+plan['id']).json()
    assert saved['status']=='ready' and not saved['execution_allowed']
    assert 'different Manager' in saved['execution_blocker']
    response=execute(execution,plan)
    assert response.status_code==403 and 'different Manager' in response.text
    created=client.post('/api/admin/users',json={'username':'second-manager','display_name':'Second Manager','password':PASSWORD,'role':'manager'})
    assert created.status_code==201,created.text
    with client.app.state.storage.connection() as db:db.sa.execute(users.update().where(users.c.id==created.json()['id']).values(team_details=json.dumps({'posting_mode':'limited','posting_currency':'USD','posting_limit_cents':89999})))
    client.post('/api/auth/logout');client.post('/api/auth/login',json={'username':'second-manager','password':PASSWORD})
    response=execute(execution,plan)
    assert response.status_code==403 and 'allowance' in response.text
    with client.app.state.storage.connection() as db:db.sa.execute(users.update().where(users.c.id==created.json()['id']).values(team_details=json.dumps({'posting_mode':'limited','posting_currency':'USD','posting_limit_cents':90000})))
    result=execute(execution,plan)
    assert result.status_code==200,result.text
    assert result.json()['status']=='posted'


def test_same_company_journal_preference_is_executed(execution):
    client=execution[0][0]
    with client.app.state.storage.connection() as db:db.sa.execute(workspace_preferences.update().where(workspace_preferences.c.key=='posting_policy').values(data=json.dumps({'second_approval':False,'intrabank_method':'journal'}),version=2))
    plan,_=configure(execution)
    assert plan['operations'][0]['entity_type']=='JournalEntry' and len(plan['operations'][0]['payload']['Line'])==2
    result=execute(execution,plan).json();assert result['status']=='posted'


def test_discard_releases_only_unsubmitted_identity_reservations(execution):
    posting,state,_,writes,_=execution;client=posting[0];plan,_=configure(execution)
    response=client.post('/api/qbo/posting-plans/'+plan['id']+'/discard',json={'expected_revision':plan['revision'],'reason':'Correct the bank reference before any submission.'})
    assert response.status_code==200,response.text
    assert response.json()['status']=='discarded' and execute(execution,plan).status_code==409
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(posting_identities)).scalar_one()==0
    plan,_=configure(execution);state['lose_response']=True
    assert execute(execution,plan).json()['status']=='uncertain'
    assert client.post('/api/qbo/posting-plans/'+plan['id']+'/discard',json={'expected_revision':plan['revision'],'reason':'This uncertain operation must not be discarded.'}).status_code==409


def test_reconnect_preserves_pending_bindings_and_rejects_a_different_realm(execution,monkeypatch):
    posting,state,_,writes,_=execution;client=posting[0];plan,_=configure(execution);state['lose_response']=True
    assert execute(execution,plan).json()['status']=='uncertain'
    def oauth(url,data,config=None):
        return {} if url==api.REVOKE_URL else {'access_token':'renewed-access','refresh_token':'renewed-refresh','expires_in':3600}
    monkeypatch.setattr(api,'oauth_request',oauth)
    monkeypatch.setattr(api,'api_get',lambda *args,**kwargs:httpx.Response(200,json={'CompanyInfo':{'Id':'1','CompanyName':'Verified QA company'}}))
    company_id=posting[4]['id'];prefix='/api/qbo/companies/'+company_id
    response=client.post(prefix+'/disconnect',json={});assert response.status_code==200,response.text
    with client.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(qbo_bank_links)).scalar_one()==2
        assert db.sa.execute(select(qbo_connections.c.status)).scalar_one()=='disconnected'
    from urllib.parse import urlparse,parse_qs
    def state_token():
        response=client.post(prefix+'/authorize',json={});assert response.status_code==200,response.text
        return parse_qs(urlparse(response.json()['authorization_url']).query)['state'][0]
    response=client.get('/api/qbo/callback',params={'state':state_token(),'code':'test-code','realmId':'999999'})
    assert response.status_code==200 and 'original QBO' in response.text
    assert 'qbo-authorization-complete' not in response.text
    with client.app.state.storage.connection() as db:
        row=db.sa.execute(select(qbo_connections)).mappings().one()
        assert row['status']=='disconnected' and row['realm_id']=='123456'
    response=client.get('/api/qbo/callback',params={'state':state_token(),'code':'test-code','realmId':'123456'})
    assert response.status_code==200,response.text
    assert client.post(prefix+'/confirm',json={'realm_id':'123456'}).status_code==200
    assert execute(execution,plan,retry=True).json()['status']=='posted' and len(writes)==1


def test_sandbox_receipts_do_not_mark_another_environment_as_posted(execution):
    posting=execution[0];client=posting[0];plan,_=configure(execution)
    assert execute(execution,plan).json()['status']=='posted'
    with client.app.state.storage.connection() as db:db.sa.execute(qbo_connections.update().values(environment='production'))
    groups=client.get(f"/api/runs/{posting[1]['run_id']}/transactions").json()['items']
    assert all(not row['source']['postingApproved'] and not row['source'].get('qboPosting') for row in groups)


def test_dashboard_source_basis_keeps_both_actual_bank_legs(execution):
    posting=execution[0];client=posting[0];co=posting[4]
    pairs=client.get('/api/transfers',params={'customer_id':co['customer_id']}).json()
    sources=client.get('/api/transfers',params={'customer_id':co['customer_id'],'entry_basis':'sources'}).json()
    direct=client.get(f"/api/runs/{posting[1]['run_id']}/transactions").json()
    assert pairs['total']==1 and sources['total']==direct['total']==2


def test_write_transport_refresh_retry_after_and_fixed_request_identity(execution,monkeypatch):
    storage=execution[0][0].app.state.storage;company_id=execution[0][4]['id'];calls=[];tokens=[];delays=[]
    binding={'environment':'sandbox','realm_id':'123456'}
    def access(storage,identifier,force=False,used_token=None):
        tokens.append((force,used_token));return ('refreshed' if force else 'initial'),binding
    responses=[httpx.Response(401),httpx.Response(429,headers={'Retry-After':'0'}),httpx.Response(200,json={'Transfer':{'Id':'1','SyncToken':'0'}})]
    def post(url,**kwargs):calls.append((url,deepcopy(kwargs)));return responses.pop(0)
    monkeypatch.setattr(api,'access_token',access);monkeypatch.setattr('httpx.post',post);monkeypatch.setattr(api.time,'sleep',lambda value:delays.append(value))
    record,_=api.write(storage,company_id,'Transfer',{'Amount':'900'},'a-request-id',binding)
    assert record['Id']=='1' and len(calls)==3 and tokens==[(False,None),(True,'initial')]
    assert all(call[1]['params']['requestid']=='a-request-id' and call[1]['follow_redirects'] is False for call in calls)
    assert delays==[0]
    assert not api.write_enabled('production')


def test_unknown_readback_resolution_rejects_changed_amounts(execution):
    posting,state,books,writes,_=execution;plan,_=configure(execution);state['lose_response']=True
    assert execute(execution,plan).json()['status']=='uncertain'
    books[('123456','Transfer','100')]['Amount']='901'
    response=posting[0].post('/api/qbo/posting-plans/'+plan['id']+'/resolve-existing',json={'expected_revision':plan['revision'],'confirmation_hash':plan['confirmation_hash'],'operation_id':plan['operations'][0]['id'],'qbo_id':'100','identity_confirmed':True,'reason':'This changed amount must not verify the operation.'})
    assert response.status_code==409
    with posting[0].app.state.storage.connection() as db:assert db.sa.execute(select(func.count()).select_from(posting_receipts)).scalar_one()==0


def test_plan_reports_effective_server_write_guards(execution,monkeypatch):
    plan=prepare(execution[0])
    assert plan['write_enabled'] is True and plan['write_guard_problems']==[]
    identifier=plan['id'];client=execution[0][0]
    monkeypatch.setenv('QBO_WRITE_ENABLED','false')
    status=client.get('/api/qbo/posting-plans/'+identifier).json()
    assert status['write_enabled'] is False
    assert any('QBO_WRITE_ENABLED' in problem for problem in status['write_guard_problems'])
    monkeypatch.setenv('QBO_WRITE_ENABLED','true')
    status=client.get('/api/qbo/posting-plans/'+identifier).json()
    assert status['write_enabled'] is True and status['write_guard_problems']==[]


def test_operational_reset_preserves_posting_recovery(execution):
    from backend.reset_test_data import reset
    posting=execution[0];client=posting[0]
    plan,_=configure(execution)
    result=reset(client.app.state.storage,apply=True)
    assert plan['run_id'] in result['preserved_posting_runs']
    saved=client.get('/api/qbo/posting-plans/'+plan['id'])
    assert saved.status_code==200 and saved.json()['execution_allowed']
    response=execute(execution,plan)
    assert response.status_code==200,response.text
    assert response.json()['status']=='posted'


def test_explicit_full_reset_removes_posting_history_and_all_operational_rows(execution):
    from backend.reset_test_data import reset,POSTING_TABLES,TABLES
    from backend.app.database import metadata,companies
    from pathlib import Path
    posting=execution[0];client=posting[0];storage=client.app.state.storage
    plan,_=configure(execution)
    assert execute(execution,plan).json()['status']=='posted'
    preview=reset(storage,include_posting_history=True)
    assert preview['preview']['runs']==1 and preview['preview']['qbo_posting_receipts']==1
    assert 'duplicate-prevention' in preview['warning']
    result=reset(storage,apply=True,include_posting_history=True)
    assert result['preserved_posting_runs']==[]
    assert all(value==0 for value in result['remaining_total'].values())
    backup=json.loads((Path(result['backup'])/'operational-data.json').read_text(encoding='utf-8'))
    assert len(backup['qbo_posting_receipts'])==1
    with storage.connection() as db:
        for table in metadata.sorted_tables:
            if table.name in TABLES|POSTING_TABLES:
                assert db.sa.execute(select(func.count()).select_from(table)).scalar_one()==0,table.name
        assert db.sa.execute(select(func.count()).select_from(companies)).scalar_one()>0
        assert db.sa.execute(select(func.count()).select_from(qbo_connections)).scalar_one()>0
        assert db.sa.execute(select(func.count()).select_from(accounts)).scalar_one()>0
    assert client.get('/api/storage-metrics').json()['transfer_entries']==0
    assert client.get('/api/runs/'+plan['run_id']).status_code==404
    assert client.get('/api/transfers',params={'customer_id':posting[4]['customer_id']}).json()['total']==0


def test_full_reset_refuses_inflight_or_uncertain_posting(execution):
    from backend.reset_test_data import reset
    plan,_=configure(execution);storage=execution[0][0].app.state.storage
    for status in ('executing','uncertain'):
        with storage.connection() as db:
            db.sa.execute(posting_operations.update().where(posting_operations.c.intent_id==plan['id']).values(status=status))
        with pytest.raises(RuntimeError,match='executing or uncertain'):
            reset(storage,apply=True,include_posting_history=True)
        assert storage.get_run(plan['run_id']) is not None


def test_direct_post_resumes_saved_ready_operation(execution):
    posting,_,_,writes,_=execution
    client,body,*_=posting
    plan,_=configure(execution)
    assert plan['status']=='ready'
    response=client.post('/api/qbo/posting-plans/auto',json=body)
    assert response.status_code==200,response.text
    assert response.json()['id']==plan['id']
    assert response.json()['status']=='posted' and len(writes)==1
    assert client.post('/api/qbo/posting-plans/auto',json=body).status_code==409
    assert len(writes)==1


def test_direct_approved_captured_transfer_posts_once(execution):
    posting,_,_,writes,_=execution;client,body,*_=posting
    with client.app.state.storage.connection() as db:
        rows=list(db.sa.execute(select(observations).where(observations.c.run_id==body['run_id'])).mappings())
        assert len(rows)==2
        for index,row in enumerate(rows):
            value=json.loads(row['data'])
            value['pending_observation']={'source_pending_id':f'captured-{index}','accept_type':'ADD'}
            db.sa.execute(observations.update().where(observations.c.id==row['id']).values(data=json.dumps(value)))
    first=client.post('/api/qbo/posting-plans/auto',json=body)
    assert first.status_code==200,first.text
    assert first.json()['status']=='posted' and len(writes)==1
    second=client.post('/api/qbo/posting-plans/auto',json=body)
    assert second.status_code==409 and 'already has a verified QBO entry' in second.text and len(writes)==1


def test_direct_post_blocks_existing_qbo_entry(execution):
    posting,_,_,writes,_=execution;client,body,records,*_=posting
    with client.app.state.storage.connection() as db:
        rows=list(db.sa.execute(select(observations).where(observations.c.run_id==body['run_id'])).mappings())
        for index,row in enumerate(rows):
            value=json.loads(row['data'])
            value['pending_observation']={'source_pending_id':f'captured-{index}','accept_type':'ADD'}
            db.sa.execute(observations.update().where(observations.c.id==row['id']).values(data=json.dumps(value)))
    records['Transfer']=[transfer()]
    response=client.post('/api/qbo/posting-plans/auto',json=body)
    assert response.status_code==409 and not writes


def mark_captured(posting):
    client,body=posting[:2]
    with client.app.state.storage.connection() as db:
        for index,row in enumerate(list(db.sa.execute(select(observations).where(observations.c.run_id==body['run_id'])).mappings())):
            value=json.loads(row['data']);value['pending_observation']={'source_pending_id':f'captured-{index}','accept_type':'ADD'}
            db.sa.execute(observations.update().where(observations.c.id==row['id']).values(data=json.dumps(value)))


def opposing_journal(operation,identifier='70',day='2026-06-10'):
    return {'Id':identifier,'SyncToken':'1','TxnDate':day,'CurrencyRef':{'value':'USD'},'Line':[
        {'Id':str(i),'Amount':abs(amount)/100,'DetailType':'JournalEntryLineDetail','JournalEntryLineDetail':{'PostingType':'Debit' if amount>0 else 'Credit','AccountRef':{'value':key}}}
        for i,(key,amount) in enumerate(operation['expected_effects'].items())]}


def test_similar_transfer_days_away_needs_explicit_confirmation(execution):
    posting,_,_,writes,_=execution;client,body,records,calls,*_=posting;mark_captured(posting)
    records['Transfer']=[transfer(TxnDate='2026-06-07')]
    response=client.post('/api/qbo/posting-plans/auto',json=body)
    assert response.status_code==409 and 'Transfer #7 dated 2026-06-07' in response.text and not writes
    assert any("TxnDate >= '2026-05-31' AND TxnDate <= '2026-06-20'" in where for _,entity,where in calls if entity=='Transfer')
    response=client.post('/api/qbo/posting-plans/auto',json={**body,'distinct_transactions_confirmed':True})
    assert response.status_code==200,response.text
    assert response.json()['status']=='posted' and len(writes)==1


def test_distinct_confirmation_never_overrides_an_entry_in_the_matching_window(execution):
    posting,_,_,writes,_=execution;client,body,records,*_=posting;mark_captured(posting)
    records['Transfer']=[transfer(TxnDate='2026-06-11')]
    response=client.post('/api/qbo/posting-plans/auto',json={**body,'distinct_transactions_confirmed':True})
    assert response.status_code==409 and not writes


def test_ordinary_equal_payment_days_away_does_not_block(execution):
    posting,_,_,writes,_=execution;client,body,records,*_=posting;mark_captured(posting)
    records['Purchase']=[{'Id':'9','SyncToken':'1','TxnDate':'2026-06-05','TotalAmt':900,'AccountRef':{'value':'31'}}]
    response=client.post('/api/qbo/posting-plans/auto',json=body)
    assert response.status_code==200 and response.json()['status']=='posted' and len(writes)==1


def test_reviewed_preview_also_requires_confirmation_of_similar_transfers(execution):
    posting,_,_,writes,_=execution;posting[2]['Transfer']=[transfer(TxnDate='2026-06-05')]
    plan=prepare(posting);assert plan['operations'][0]['evidence']['nearby'][0]['qbo_id']=='7'
    options={'expected_revision':plan['revision'],'operations':[{'company_id':posting[4]['id'],'mode':'create'}],
        'source_references':{s['source_id']:'BANK-'+str(i) for i,s in enumerate(plan['statement_dates'])},
        'reason':'Verified bank references.','identities_confirmed':True,'absence_confirmed':True}
    assert posting[0].post('/api/qbo/posting-plans/'+plan['id']+'/configure',json=options).status_code==409
    saved,_=configure(execution,plan,distinct_transactions_confirmed=True)
    assert execute(execution,saved).json()['status']=='posted' and len(writes)==1


def test_intercompany_similar_settlement_days_away_is_detected(execution):
    posting,_,books,writes,_=execution;choices,_=intercompany(execution)
    plan,_=configure(execution,operations=choices);operation=plan['operations'][0]
    books[(operation['realm_id'],'JournalEntry','70')]=opposing_journal(operation,day='2026-06-04')
    response=execute(execution,plan)
    assert response.status_code==409 and 'ledger changed' in response.text and not writes


@pytest.mark.parametrize('blocked',[0,1])
def test_intercompany_writes_nothing_when_either_company_fails_its_check(execution,blocked):
    posting,_,books,writes,_=execution;choices,_=intercompany(execution)
    plan,_=configure(execution,operations=choices);operation=plan['operations'][blocked]
    books[(operation['realm_id'],'JournalEntry','70')]=opposing_journal(operation)
    response=execute(execution,plan)
    assert response.status_code==409 and not writes
    saved=posting[0].get('/api/qbo/posting-plans/'+plan['id']).json()
    assert saved['status']=='ready' and [o['status'] for o in saved['operations']]==['planned','planned']


def test_unknown_outcome_stays_recoverable_when_a_retry_is_rate_limited(execution,monkeypatch):
    posting,state,books,writes,_=execution;client=posting[0];plan,_=configure(execution);state['lose_response']=True
    assert execute(execution,plan).json()['status']=='uncertain'
    with monkeypatch.context() as limited:
        limited.setattr('httpx.post',lambda *a,**k:httpx.Response(429,headers={'Retry-After':'60'}))
        result=execute(execution,plan,retry=True).json()
    assert result['status']=='uncertain' and 'may already exist' in result['operations'][0]['last_error']
    assert client.post('/api/qbo/posting-plans/'+plan['id']+'/discard',json={'expected_revision':plan['revision'],'reason':'Try to discard this posting.'}).status_code==409
    assert execute(execution,plan,retry=True).json()['status']=='posted' and len(writes)==1


@pytest.mark.parametrize('reached_qbo',[True,False])
def test_rejected_retry_is_failed_only_when_the_earlier_entry_is_absent(execution,monkeypatch,reached_qbo):
    posting,state,books,writes,_=execution;plan,_=configure(execution)
    if reached_qbo:
        state['lose_response']=True;assert execute(execution,plan).json()['status']=='uncertain'
    else:
        def unreachable(*args,**kwargs):raise httpx.ConnectError('No connection')
        with monkeypatch.context() as offline:
            offline.setattr('httpx.post',unreachable)
            assert execute(execution,plan).json()['status']=='uncertain'
    state['reject_realm']='123456'
    result=execute(execution,plan,retry=True).json()
    assert result['status']==('uncertain' if reached_qbo else 'failed') and len(writes)==int(reached_qbo)
