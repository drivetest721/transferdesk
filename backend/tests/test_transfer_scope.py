import json
from io import BytesIO
import openpyxl
from backend.tests.test_admin import admin,company,account
from backend.tests.test_api import run_sync


def test_classification_needed_is_visible_and_counts_reconcile_to_raw_entries(admin):
    co=company(admin);bank=account(admin,co)
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id']}]}
    imported=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('unknown.csv',
        'Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx9999,-200.00\n2026-06-10,Office rent,-500.00\n'))]).json()
    run=run_sync(admin,imported)
    expected={'checked':2,'transfer_entries':0,'classification_needed':1,'not_selected':1}
    scope=admin.get('/api/transfers',params={'customer_id':co['customer_id'],'company':co['code']}).json()
    assert scope['count_breakdown']==expected and scope['total']==2
    assert all(r['source']['matchStatus']=='unresolved' for r in scope['items'])
    assert scope['unclassified'][0]['company']==co['code']
    assert '9999' in scope['unclassified'][0]['description']
    result=admin.get(f'/api/runs/{run}/transactions').json()
    assert result['count_breakdown']==expected
    unresolved=admin.get(f'/api/runs/{run}/unclassified').json()['items']
    assert len(unresolved)==1 and unresolved[0]['company']==co['code']
    assert admin.get('/api/transactions',params={'customer_id':co['customer_id']}).json()['total']==2


def test_visible_no_match_becomes_matched_after_counterpart_upload(admin):
    co=company(admin);receiving=account(admin,co,'5354');sending=account(admin,co,'5504')
    def upload(bank,csv):
        manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id']}]}
        return admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',(bank['last_four']+'.csv',csv))]).json()
    initial=run_sync(admin,upload(receiving,'Date,Description,Amount\n2026-06-10,Deposit,900.00\n'))
    first=admin.get(f'/api/runs/{initial}/transactions').json()['items'][0]['source']
    assert first['matchStatus']=='unresolved' and first['otherAmount'] is None
    assert first['visibilityOnly'] and not first['postingApproved']
    later=run_sync(admin,upload(sending,'Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx5354,-900.00\n'))
    groups=admin.get(f'/api/runs/{later}/transactions').json()['items']
    found=next(g['source'] for g in groups if g['source']['sourceId']==first['sourceId'])
    assert found['matchStatus']=='matched' and found['otherAccount']=='5504'
    assert not found['postingApproved']
    # Earlier run remains an honest snapshot, not silently rewritten.
    assert admin.get(f'/api/runs/{initial}/transactions').json()['items'][0]['source']['matchStatus']=='unresolved'


def test_older_saved_results_gain_visibility_without_rewriting_the_snapshot(admin):
    from sqlalchemy import select
    from backend.app.database import runs
    co=company(admin);bank=account(admin,co)
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id']}]}
    imported=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('ordinary.csv',
        'Date,Description,Amount\n2026-06-10,Office rent,-500.00\n'))]).json()
    run=run_sync(admin,imported);storage=admin.app.state.storage
    with storage.connection(immediate=True) as db:
        payload=json.loads(db.sa.execute(select(runs.c.result_data).where(runs.c.id==run)).scalar_one())
        payload['rows']=[];payload['summary'].pop('includes_all_bank_entries',None)
        db.sa.execute(runs.update().where(runs.c.id==run).values(result_data=json.dumps(payload)))
    result=admin.get(f'/api/runs/{run}/transactions').json()
    assert result['total']==1 and result['items'][0]['source']['matchStatus']=='unresolved'
    with storage.connection() as db:
        saved=json.loads(db.sa.execute(select(runs.c.result_data).where(runs.c.id==run)).scalar_one())
    assert saved['rows']==[] and 'includes_all_bank_entries' not in saved['summary']


def matching_run(client,focus,companies,banks,count=1,transfer=True):
    manifest={'focus_company':focus,'files':[{'company':co['code'],'role':'raw','bank_account_id':bank['id']} for co,bank in zip(companies,banks)]}
    left='Date,Description,Amount\n'+''.join(f"2026-06-10,{'Transfer to CHECKING xxx0143' if transfer else 'Purchase'},-{200+i}.00\n" for i in range(count))
    right='Date,Description,Amount\n'+''.join(f'2026-06-10,Transfer from CHECKING xxx5354,{200+i}.00\n' for i in range(count))
    batch=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv',left)),('files',('other.csv',right))])
    assert batch.status_code==200,batch.text
    return run_sync(client,batch.json())


def test_all_companies_latest_runs_and_review_identity(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB');banks=[account(admin,a,'5354'),account(admin,b,'0143')]
    first=matching_run(admin,'NGASW',[a,b],banks,3)
    second=matching_run(admin,'JSB',[a,b],banks,3)
    params={'customer_id':a['customer_id']}
    data=admin.get('/api/transfers',params=params).json()
    assert data['total']==3 # reciprocal pairs from both companies are shown once
    assert set(data['run_ids'])=={first,second}
    group=data['items'][0]
    assert group['transaction_id']==group['source']['sourceId']
    assert group['id']==group['run_id']+':'+group['transaction_id']
    review=admin.post(f'/api/runs/{group["run_id"]}/reviews',json={'transaction_id':group['transaction_id'],'candidate_id':group['source']['id'],'decision':'Reviewed'})
    assert review.status_code==200,review.text
    refreshed=admin.get('/api/transfers',params=params).json()
    assert refreshed['reviews'][group['id']]['decision']=='Reviewed'
    assert refreshed['total']==data['total']
    assert any(h['source_id']==group['id'] for h in refreshed['history'])
    approved=admin.get('/api/transfers/export.xlsx',params={**params,'review_status':'approved'})
    assert approved.status_code==200,approved.text
    assert len(list(openpyxl.load_workbook(BytesIO(approved.content))['Intercompany'].values))==2
    workbook=admin.get('/api/transfers/export.xlsx',params={**params,'review_status':'ready'})
    assert workbook.status_code==200,workbook.text
    assert len(list(openpyxl.load_workbook(BytesIO(workbook.content))['Intercompany'].values))==4
    latest=matching_run(admin,'NGASW',[a,b],banks,transfer=False)
    single=admin.get('/api/transfers',params={**params,'company':'NGASW'}).json()
    assert single['run_ids']==[latest] # never silently resurrect an older matching run
    assert all(g['run_id']==latest for g in single['items'])
    assert admin.get('/api/transfers',params={**params,'company':'Unrelated'}).status_code==404
    assert admin.get('/api/transfers',params={'customer_id':'another-customer'}).json()['total']==0


def test_scope_pagination_has_stable_total_and_no_overlapping_rows(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB');banks=[account(admin,a,'5354'),account(admin,b,'0143')]
    matching_run(admin,'NGASW',[a,b],banks,53)
    params={'customer_id':a['customer_id'],'company':'NGASW','page_size':25}
    pages=[admin.get('/api/transfers',params={**params,'page':page}).json() for page in (1,2,3)]
    assert [len(p['items']) for p in pages]==[25,25,3]
    assert all(p['total']==53 for p in pages)
    assert len({g['id'] for p in pages for g in p['items']})==53
    assert all(p['snapshot_before'] for p in pages)
    # A browser uses the server's first-page cutoff instead of its own clock.
    first=admin.get('/api/transfers',params=params).json()
    later=admin.get('/api/transfers',params={**params,'page':2,'before':first['snapshot_before']}).json()
    assert later['total']==first['total']==53
    assert not {g['id'] for g in first['items']}&{g['id'] for g in later['items']}
