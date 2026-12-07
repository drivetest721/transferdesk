from backend.tests.test_admin import admin,company,account,batch,PASSWORD
from backend.tests.test_api import run_sync
import json
from sqlalchemy import delete
from backend.app.database import statement_transactions


def test_register_uses_current_bank_coverage_instead_of_summing_reexports(admin):
    co=company(admin);bank=account(admin,co)
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id']}]}
    def upload(csv):
        response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('entries.csv',csv))])
        assert response.status_code==200 and response.json()['status']=='validated',response.text
        return response.json()
    old=upload('Date,Description,Amount\n2026-06-10,Office entry,-10.00\n2026-06-11,Office entry,-20.00\n')
    run_sync(admin,old)
    upload('Date,Description,Amount\n2026-06-10,Office entry corrected,-10.00\n2026-06-11,Office entry,-20.00\n2026-06-12,Office entry,-30.00\n')
    result=admin.get('/api/transactions',params={'customer_id':co['customer_id']}).json()
    assert result['total']==3
    assert {r['description'] for r in result['items']}=={'Office entry corrected','Office entry'}


def test_register_pages_searches_and_sorts_across_all_rows(admin):
    co=company(admin);bank=account(admin,co)
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id']}]}
    csv='Date,Description,Amount\n'+''.join(f'2026-06-10,Office entry {i},-{i+1}.00\n' for i in range(60))
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('entries.csv',csv))])
    assert response.json()['status']=='validated',response.text
    params={'customer_id':co['customer_id'],'page_size':25,'sort':'amount','descending':False}
    first=admin.get('/api/transactions',params=params).json()
    second=admin.get('/api/transactions',params={**params,'page':2}).json()
    assert first['total']==second['total']==60
    assert len(first['items'])==len(second['items'])==25
    assert first['items'][0]['amount']==-60
    assert not {r['id'] for r in first['items']}&{r['id'] for r in second['items']}
    found=admin.get('/api/transactions',params={**params,'query':'entry 59'}).json()
    assert found['total']==1 and found['items'][0]['amount']==-60 and found['unfiltered_total']==60
    filtered=admin.get('/api/transactions',params={**params,'column':'direction','value':'Money out'}).json()
    assert filtered['total']==60
    assert admin.get('/api/transactions',params={**params,'sort':'not-a-column'}).status_code==422


def test_raw_register_new_tags_approval_flags_and_distinct_timelines(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    imported=batch(admin,a,account(admin,a,'5354'),b,account(admin,b,'0143')).json()
    params={'customer_id':a['customer_id']}
    initial=admin.get('/api/transactions',params=params).json()
    assert initial['total']==2  # visible before running matching
    assert all(r['isNew'] and not r['flag'] for r in initial['items'])
    source=next(r for r in initial['items'] if r['company']=='NGASW')
    assert admin.post('/api/transactions/'+source['id']+'/opened',json={}).status_code==200
    assert not next(r for r in admin.get('/api/transactions',params=params).json()['items'] if r['id']==source['id'])['isNew']
    run=run_sync(admin,imported)
    group=admin.get('/api/transfers',params={**params,'company':'NGASW'}).json()['items'][0]
    assert group['source']['isNew'] is False
    opening=admin.post('/api/transactions/opened',json={'run_id':run,'candidate_id':group['source']['id']})
    assert opening.status_code==200,opening.text
    assert len(opening.json()['opened_ids'])==2
    approval=admin.post('/api/runs/'+run+'/reviews',json={'transaction_id':group['transaction_id'],'candidate_id':group['source']['id'],'decision':'Reviewed'})
    assert approval.status_code==200,approval.text
    items=admin.get('/api/transactions',params=params).json()['items']
    assert all(not r['isNew'] and r['flag']=='AV_ done transfer' for r in items)
    history=admin.get('/api/activity/transactions/'+run+'/'+source['id']).json()
    assert {'Transaction uploaded','Transaction opened','Reviewed'}<={e['action'] for e in history['items']}
    assert all(e['transaction_id']==source['id'] for e in history['items'])
    assert all(e['transaction_id']!=source['id'] for e in history['counterpart_items'])
    assert any(e['action']=='Reviewed' for e in history['counterpart_items'])
    assert admin.get('/api/storage-metrics').json()['database_bytes']>0


def test_viewer_can_read_and_open_but_cannot_edit_raw_register(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    batch(admin,a,account(admin,a,'5354'),b,account(admin,b,'0143'))
    admin.post('/api/admin/users',json={'username':'viewer-register','display_name':'Read Only','password':PASSWORD,'role':'viewer','team':{'customer_ids':[a['customer_id']]}})
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'viewer-register','password':PASSWORD})
    rows=admin.get('/api/transactions',params={'customer_id':a['customer_id']}).json()['items']
    assert len(rows)==2
    assert admin.post('/api/transactions/'+rows[0]['id']+'/opened',json={}).status_code==200
    assert admin.post('/api/transactions',json={}).status_code==403


def test_ordinary_bank_entries_are_included_before_matching_and_can_be_backfilled(admin):
    co=company(admin);bank=account(admin,co)
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'role':'raw','bank_account_id':bank['id']}]}
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('ordinary.csv','Date,Description,Amount\n2026-06-10,Office rent,-1250.00\n2026-06-11,Customer receipt,2000.00\n'))])
    assert response.status_code==200,response.text
    params={'customer_id':co['customer_id']}
    assert admin.get('/api/transactions',params=params).json()['total']==2
    with admin.app.state.storage.connection() as db:db.sa.execute(delete(statement_transactions))
    from backend.app.services.backfill_transactions import backfill
    assert backfill(admin.app.state.storage)['populated']==2
    assert backfill(admin.app.state.storage)['populated']==0
    assert admin.get('/api/transactions',params=params).json()['total']==2
