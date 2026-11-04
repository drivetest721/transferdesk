from copy import deepcopy
from sqlalchemy import select
from backend.tests.test_admin import admin,company,account,batch,PASSWORD
from backend.tests.test_api import run_sync
from backend.app.auth import create_user
from backend.app.bank_exceptions import flagged_result
from backend.app.database import audit_events

def setup_banks(admin):
    first=company(admin);second=company(admin,'JSB')
    return first,account(admin,first),second,account(admin,second,'0143')

def test_relationships_grow_automatically_and_keep_saved_labels(admin):
    a,_,b,_=setup_banks(admin)
    result=admin.get('/api/settings/intercompany-accounts').json()
    assert len(result['value'])==1
    pair=result['value'][0];pair.update(account_a='Due from A',account_b='Due to B')
    assert admin.post('/api/settings/intercompany-accounts',json={'pairs':[pair],'expected_version':0}).status_code==200
    company(admin,'Third')
    result=admin.get('/api/settings/intercompany-accounts').json()
    assert len(result['value'])==3
    assert any(p['account_a']=='Due from A' for p in result['value'])
    another=admin.post('/api/admin/customers',json={'name':'Other customer'}).json()
    admin.post('/api/admin/companies',json={'code':'OUTSIDE','name':'Outside','customer_id':another['id']})
    assert len(admin.get('/api/settings/intercompany-accounts').json()['value'])==3

def test_company_responsibility_hierarchy_round_trips(admin):
    response=admin.post('/api/admin/companies',json={'code':'HIERARCHY','name':'Hierarchy','details':{'inhouse_manager':'Internal person','outhouse_manager':'External person','customer_handler':'Customer contact'}})
    assert response.status_code==201,response.text
    details=response.json()['details']
    assert details['customer_handler']=='Customer contact'
    assert details['inhouse_manager']=='Internal person'
    assert details['outhouse_manager']=='External person'

def test_directional_exception_flags_both_legs_and_requires_approval_note(admin):
    co,a,other,b=setup_banks(admin)
    run=run_sync(admin,batch(admin,co,a,other,b).json())
    path=f'/api/runs/{run}/transactions'
    original=admin.get(path).json()['items'][0]['source']
    body={'name':'No outgoing transfers to this bank','source_account_id':a['id'],'target_account_id':b['id'],'active':True,'notes':'Restriction agreed with customer','expected_version':0}
    created=admin.post('/api/settings/bank-exceptions',json=body)
    assert created.status_code==201,created.text
    code=created.json()['item']['code'];assert code.startswith('EXC-')
    group=admin.get(path).json()['items'][0];row=group['source']
    assert row['exceptionCodes']==[code] and row['matchStatus']=='suggested'
    assert original['matchStatus']=='matched'
    review={'transaction_id':group['id'],'candidate_id':row['id'],'decision':'Reviewed','note':'','expected_version':0}
    assert admin.post(f'/api/runs/{run}/reviews',json=review).status_code==422
    review['note']='Verified this one-off exception with the customer.'
    assert admin.post(f'/api/runs/{run}/reviews',json=review).status_code==200
    reverse=deepcopy(original)
    reverse.update(company=original['otherCompany'],account=original['otherAccount'],otherCompany=original['company'],otherAccount=original['account'],amount=-original['amount'])
    assert flagged_result(admin.app.state.storage,{'rows':[reverse]})['rows'][0]['exceptionCodes']==[code]
    reverse['amount']=-reverse['amount']
    assert not flagged_result(admin.app.state.storage,{'rows':[reverse]})['rows'][0].get('exceptionCodes')
    duplicate=admin.post('/api/settings/bank-exceptions',json={**body,'expected_version':1})
    assert duplicate.status_code==409
    assert admin.post('/api/settings/bank-exceptions/'+code,json={**body,'active':False,'expected_version':1}).status_code==200
    assert not admin.get(path).json()['items'][0]['source'].get('exceptionCodes')
    with admin.app.state.storage.connection() as db:
        assert db.sa.execute(select(audit_events.c.id).where(audit_events.c.entity_id==code)).first()

def test_bank_average_uses_latest_raw_snapshot_not_sum_of_reruns(admin):
    co,a,other,b=setup_banks(admin)
    data=batch(admin,co,a,other,b).json()
    run_sync(admin,data);run_sync(admin,data)
    result=admin.get('/api/registry/bank-activity').json()['items']
    assert result[a['id']]['transactions']==1
    assert result[a['id']]['average']==1
    assert result[a['id']]['months']==1
    assert result[b['id']]['transactions']==1
    empty=account(admin,co,'9999')
    assert admin.get('/api/registry/bank-activity').json()['items'][empty['id']] is None

def test_bank_average_counts_empty_calendar_months_between_entries(admin):
    import json
    co=company(admin);a=account(admin,co)
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'role':'raw','bank_account_id':a['id']}]}
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('activity.csv','Date,Description,Amount\n2026-05-31,Payment,20\n2026-08-01,Payment,30\n'))])
    assert response.status_code==200,response.text
    run_sync(admin,response.json())
    activity=admin.get('/api/registry/bank-activity').json()['items'][a['id']]
    assert activity['transactions']==2 and activity['months']==4
    assert activity['average']==0.5

def test_viewer_can_read_settings_but_cannot_write_any_settings(admin):
    create_user(admin.app.state.storage,'readonly','Read only',PASSWORD,role='viewer')
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'readonly','password':PASSWORD})
    for path in ['/api/preferences','/api/settings/policy','/api/settings/intercompany-accounts','/api/settings/bank-exceptions','/api/registry/bank-activity','/api/admin/users','/api/admin/audit','/api/admin/notifications','/api/admin/notifications/deliveries']:
        assert admin.get(path).status_code==200,path
    for path in ['/api/preferences/profile','/api/preferences/alerts','/api/settings/policy','/api/settings/intercompany-accounts','/api/settings/bank-exceptions','/api/admin/companies','/api/admin/users','/api/admin/notifications']:
        assert admin.post(path,json={}).status_code==403,path
    assert admin.get('/api/admin/request-logs').status_code==403
