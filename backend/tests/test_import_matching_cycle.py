"""Selected-bank upload through the actual worker service, results, review and Excel."""
import json
from io import BytesIO
import openpyxl
from backend.tests.test_admin import admin,company,account
from backend.tests.test_api import run_sync


def prepare(client):
    companies={code:company(client,code) for code in ('NGASW','JSB','Augusta','Anderson')}
    banks={}
    for code,suffixes in {'NGASW':['5354','5504','5471','5528'],'JSB':['0143'],'Augusta':['2400'],'Anderson':['4411']}.items():
        for suffix in suffixes:banks[code,suffix]=account(client,companies[code],suffix)
    data={
        ('NGASW','5354'):[
            ('2026-06-10','Transfer to CHECKING xxx5504',-900),
            ('2026-06-10','Transfer from CHECKING xxx5471',950),
            ('2026-06-12','Transfer to CHECKING xxx0143',-200),
            ('2026-06-15','Transfer from CHECKING xxx2400',300),
            ('2026-06-20','Transfer to CHECKING xxx4411',-400),
            ('2026-06-22','Transfer to CHECKING xxx0143',-500),
            ('2026-06-25','Transfer to CHECKING xxx5528',-600),
            ('2026-06-25','Transfer to CHECKING xxx0143',-700),
            ('2026-06-26','Coffee purchase',-50)],
        ('NGASW','5504'):[('2026-06-10','Transfer from CHECKING xxx5354',900)],
        ('NGASW','5471'):[('2026-06-10','Transfer to CHECKING xxx5354',-950)],
        ('JSB','0143'):[('2026-06-14','Transfer from CHECKING xxx5354',200),('2026-06-22','Transfer from CHECKING xxx5354',500),('2026-06-22','Funds Transfer from CHECKING xxx5354',500),('2026-06-28','Transfer from CHECKING xxx5354',700)],
        ('Augusta','2400'):[('2026-06-13','Transfer to CHECKING xxx5354',-300)],
        ('Anderson','4411'):[('2026-06-21','Deposit',400)]}
    manifest={'focus_company':'NGASW','files':[{'company':code,'bank_account_id':banks[code,suffix]['id']} for code,suffix in data]}
    # Account-free and misleading filenames prove the registered selection is used.
    files=[('files',('unrelated_bank_9999_'+str(index)+'.csv','Date,Description,Amount\n'+''.join(f'{date},{description},{amount}\n' for date,description,amount in rows))) for index,rows in enumerate(data.values())]
    return companies,banks,manifest,files


def test_four_company_selected_bank_to_transfers_review_and_excel(admin):
    companies,banks,manifest,files=prepare(admin)
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=files)
    assert response.status_code==200,response.text
    batch=response.json();assert batch['status']=='validated',batch
    assert batch['summary']['imported_rows']==17
    assert sum(item['row_count'] for item in batch['files'])==17
    run=run_sync(admin,batch)
    response=admin.get(f'/api/runs/{run}/transactions',params={'page_size':250})
    assert response.status_code==200,response.text
    groups=response.json()['items']
    def group(amount,account='5354'):return next(g for g in groups if g['source']['amount']==amount and g['source']['account']==account)
    assert group(-900)['source']['kind']=='Interbank' and group(-900)['source']['matchStatus']=='matched'
    assert group(950)['source']['otherAccount']=='5471' and group(950)['source']['matchStatus']=='matched'
    assert group(-200)['source']['otherCompany']=='JSB' and group(-200)['source']['matchStatus']=='matched'
    assert group(300)['source']['otherCompany']=='Augusta' and group(300)['source']['matchStatus']=='matched'
    plain=group(-400)
    assert plain['source']['otherCompany']=='Anderson' and plain['source']['otherAmount']==400 and plain['source']['matchStatus']=='matched'
    ambiguous=group(-500);assert len(ambiguous['options'])==2 and all(r['matchStatus']=='suggested' for r in ambiguous['options'])
    assert group(-600)['source']['otherAccount']=='5528' and group(-600)['source']['otherAmount'] is None
    assert group(-700)['source']['otherAmount'] is None
    assert group(-50)['source']['matchStatus']=='unresolved'
    assert group(-50)['source']['counterpartId'] is None
    assert all(not option['postingApproved'] for g in groups for option in g['options'])
    assert all(g['source']['account']!='9999' for g in groups)
    assert admin.get(f'/api/runs/{run}/transactions',params={'kind':'Intercompany','account':'5354'}).json()['total']==5
    approved=group(-200)
    response=admin.post(f'/api/runs/{run}/reviews',json={'transaction_id':approved['id'],'candidate_id':approved['source']['id'],'decision':'Reviewed','note':'Verified both selected-bank exports.','expected_version':0})
    assert response.status_code==200,response.text
    assert admin.get(f'/api/runs/{run}/reviews').json()['items'][approved['id']]['decision']=='Reviewed'
    excel=admin.get(f'/api/runs/{run}/export.xlsx');assert excel.status_code==200
    workbook=openpyxl.load_workbook(BytesIO(excel.content))
    assert workbook.sheetnames==['Interbank','Intercompany','Unclassified']
    assert any(row[3]=='5354' and row[6]=='JSB' and row[7]=='0143' for row in list(workbook['Intercompany'].values)[1:])


def test_wrong_selected_bank_is_rejected_before_matching(admin):
    companies,banks,manifest,files=prepare(admin)
    manifest['files']=[manifest['files'][0]]
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('wrong.csv','Date,Account,Description,Amount\n2026-06-10,5504,Transfer,-900\n'))])
    batch=response.json();assert batch['status']=='invalid'
    assert any('selected registered bank account' in error['error'] for error in batch['errors'])
    assert admin.post('/api/runs',json={'import_id':batch['id']}).status_code==409
