import json
import pytest
from backend.tests.test_api import client,upload,run_sync


def pair(client):
    run=run_sync(client,upload(client))
    row=client.get(f'/api/runs/{run}/transactions').json()['items'][0]['source']
    body={'transaction_id':row['sourceId'],'candidate_id':row['id'],'decision':'Reviewed','expected_version':0}
    return run,row,body


def test_descriptions_persist_with_av_prefix_without_changing_bank_rows(client):
    run,row,body=pair(client)
    edits={'0':'AV_New clearing memo','1':'New outgoing memo','2':'AV_AV_New receipt memo','3':'New receiving clearing memo'}
    response=client.post(f'/api/runs/{run}/reviews',json={**body,'entry_descriptions':edits})
    assert response.status_code==200,response.text
    saved=response.json()['entry_descriptions']
    assert saved=={'0':'AV_New clearing memo','1':'AV_New outgoing memo','2':'AV_New receipt memo','3':'AV_New receiving clearing memo'}
    reloaded=client.get(f'/api/runs/{run}/reviews').json()['items'][row['sourceId']]
    assert reloaded['entry_descriptions']==saved and reloaded['entry_descriptions_edited']
    current=client.get(f'/api/runs/{run}/transactions').json()['items'][0]['source']
    for field in ('amount','account','description','otherDescription','otherAmount','otherAccount'):
        assert current[field]==row[field]
    # Another review without the optional field preserves saved descriptions.
    response=client.post(f'/api/runs/{run}/reviews',json={**body,'decision':'Held for review','expected_version':1})
    assert response.status_code==200,response.text
    assert response.json()['entry_descriptions']==saved
    with client.app.state.storage.connection() as db:
        history=[json.loads(r['data']) for r in db.execute('SELECT data FROM review_history WHERE run_id=?',(run,))]
    assert all(item['entry_descriptions']==saved for item in history)


@pytest.mark.parametrize('edits',[{'4':'AV_Wrong index'},{'0':'AV_'},{'0':'x'*1001}])
def test_invalid_description_edits_do_not_save_a_partial_review(client,edits):
    run,row,body=pair(client)
    response=client.post(f'/api/runs/{run}/reviews',json={**body,'entry_descriptions':edits})
    assert response.status_code==422,response.text
    assert not client.get(f'/api/runs/{run}/reviews').json()['items']


def test_other_accounting_fields_cannot_be_edited_and_defaults_are_prefixed(client):
    run,row,body=pair(client)
    assert client.post(f'/api/runs/{run}/reviews',json={**body,'amount':1}).status_code==422
    response=client.post(f'/api/runs/{run}/reviews',json=body)
    assert response.status_code==200,response.text
    assert all(text.startswith('AV_') for text in response.json()['entry_descriptions'].values())
    assert response.json()['entry_descriptions_edited'] is False
