import json
import pytest
from fastapi import HTTPException
from backend.tests.test_api import client,run_sync


def upload_history(client,day,company='NGASW',amount=-200):
    manifest={'focus_company':company,'files':[
        {'company':company,'role':'raw','account':'5354','ownership_verified':True},
        {'company':'JSB','role':'raw','account':'0143','ownership_verified':True}]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('source.csv',f'Date,Description,Amount\n{day},Transfer to CHECKING xxx0143,{amount}\n')),
        ('files',('other.csv',f'Date,Description,Amount\n{day},Transfer from CHECKING xxx5354,{-amount}\n'))])
    assert response.status_code==200,response.text
    run=run_sync(client,response.json())
    row=client.get(f'/api/runs/{run}/transactions').json()['items'][0]['source']
    return run,row


def test_similar_history_is_earlier_same_bank_and_retains_saved_review(client):
    prior,old=upload_history(client,'2026-05-10')
    reviewed=client.post(f'/api/runs/{prior}/reviews',json={'transaction_id':old['sourceId'],
        'candidate_id':old['id'],'decision':'Reviewed','note':'Checked the earlier bank statements.'})
    assert reviewed.status_code==200,reviewed.text
    upload_history(client,'2026-05-09',company='Unrelated')
    current,row=upload_history(client,'2026-06-10')
    response=client.get(f'/api/runs/{current}/transactions/{row["sourceId"]}/similar-history',params={'candidate_id':row['id']})
    assert response.status_code==200,response.text
    items=response.json()['items']
    assert len(items)==1
    assert items[0]['date']=='2026-05-10' and items[0]['company']=='NGASW'
    assert items[0]['status']=='Reviewed' and items[0]['note']=='Checked the earlier bank statements.'
    assert 'Same signed amount' in items[0]['reasons']
    assert not client.get(f'/api/runs/{current}/reviews').json()['items']


def test_history_empty_and_invalid_transaction_are_clear(client):
    run,row=upload_history(client,'2026-06-10')
    path=f'/api/runs/{run}/transactions/{row["sourceId"]}/similar-history'
    assert client.get(path).json()['items']==[]
    assert client.get(path,params={'candidate_id':'wrong'}).status_code==404


def test_history_requires_access_to_the_selected_run(client):
    run,row=upload_history(client,'2026-06-10')
    from backend.app.audit import context
    from backend.app.services.similar_history import similar_history
    token=context.set({'customer_scope':{'companies':set(),'codes':set()}})
    try:
        with pytest.raises(HTTPException) as error:
            similar_history(client.app.state.storage,run,row['sourceId'])
        assert error.value.status_code==403
    finally:
        context.reset(token)


def test_manual_processing_works_for_missing_counterpart_and_stays_in_human_queue(client):
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','account':'5354','ownership_verified':True}]}
    imported=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[
        ('files',('missing.csv','Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx0143,-250\n'))])
    assert imported.status_code==200,imported.text
    run=run_sync(client,imported.json())
    target=client.get(f'/api/runs/{run}/transactions').json()['items'][0]['source']
    assert target['counterpartId'] is None
    response=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':target['sourceId'],'candidate_id':target['id'],
                         'decision':'Manual Processing','note':'Accountant will process this entry.'})
    assert response.status_code==200,response.text
    assert client.get(f'/api/runs/{run}/transactions',params={'status':'held'}).json()['total']==1
