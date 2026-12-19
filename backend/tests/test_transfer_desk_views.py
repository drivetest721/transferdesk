from io import BytesIO
import openpyxl
from backend.tests.test_api import client,upload,run_sync
from backend.app.audit import event


def test_review_actions_persist_and_log_pair_history_without_posting(client):
    run=run_sync(client,upload(client))
    group=client.get(f'/api/runs/{run}/transactions').json()['items'][0]
    with client.app.state.storage.connection() as db:event(db,'run.completed','run',run)
    events=client.get('/api/activity').json()['items']
    matched=next(item for item in events if item['action']=='Matched')
    assert matched['transaction_id']==group['id']
    assert matched['transaction']['otherCompany']=='JSB'
    assert matched['from_status']=='New'
    for version,decision in enumerate(['Not a transfer','Check again later','Reviewed','Candidate rejected'],1):
        response=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],
            'decision':decision,'note':'Verified both source statements','expected_version':version-1})
        assert response.status_code==200,response.text
        assert response.json()['version']==version
    history=client.get(f'/api/activity/transactions/{run}/{group["id"]}').json()['items']
    assert {item['action'] for item in history}=={'Transaction uploaded','Matched','Not a transfer','Check again later','Reviewed','Candidate rejected'}
    assert all(item['transaction']['otherAccount']=='0143' for item in history if item['action']!='Transaction uploaded')
    assert next(item for item in history if item['action']=='Transaction uploaded')['transaction'].get('otherAccount') is None
    assert not any('Posted' in item['action'] for item in history)


def test_excel_tracks_review_state_and_date_filters(client):
    run=run_sync(client,upload(client));group=client.get(f'/api/runs/{run}/transactions').json()['items'][0]
    client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed'})
    def rows(**filters):
        response=client.get(f'/api/runs/{run}/export.xlsx',params=filters)
        assert response.status_code==200,response.text
        return list(openpyxl.load_workbook(BytesIO(response.content))['Intercompany'].values)
    assert len(rows(review_status='approved'))==2
    assert len(rows(review_status='ready'))==1  # Approved is a separate queue.
    row=group['source'];out,into=(row['company'],row['otherCompany']) if row['amount']<0 else (row['otherCompany'],row['company'])
    assert len(rows(from_company=out,to_company=into))==2
    assert len(rows(from_company=into))==1  # Direction matters, not just membership.
    assert len(rows(to_company=out))==1
    assert len(rows(review_status='posted'))==1
    assert len(rows(review_status='missing'))==1
    assert len(rows(review_status='approved',date_from='2026-06-11'))==1
    assert client.get(f'/api/runs/{run}/export.xlsx',params={'date_from':'2026-06-12','date_to':'2026-06-10'}).status_code==422
