import json
import uuid
from datetime import datetime,timezone
from sqlalchemy import select,func
from backend.tests.test_admin import admin
from backend.tests.test_pending_sync import setup,payload,ingest
from backend.app.pending_sync import PREFIX
from backend.app.database import pending_observations,reviews,runs
from backend.app.services.jobs import claim
from backend.app.services.reconciliation import process_run


def capture_again(body):
    body.update(batch_id=uuid.uuid4().hex,captured_at=datetime.now(timezone.utc).isoformat())
    return body


def process(client,co):
    response=client.post(PREFIX+'/match',json={'company_id':co['id']})
    assert response.status_code==200,response.text
    if not response.json()['reused']:process_run(client.app.state.storage,claim(client.app.state.storage))
    return response.json()['run_id']


def approved_pair(client):
    a,b,_,_=setup(client)
    left=payload(a);right=payload(b,'realm-b',amount='15000.00',suffix='5354')
    ingest(client,left);ingest(client,right)
    run_id=process(client,a)
    source=client.get('/api/runs/'+run_id+'/transactions').json()['items'][0]['source']
    body={'transaction_id':source['sourceId'],'candidate_id':source['id'],'decision':'Reviewed','note':'Keep the verified mapping',
          'expected_version':0,'entry_descriptions':{'0':'AV_Accountant approved transfer'}}
    response=client.post('/api/runs/'+run_id+'/reviews',json=body)
    assert response.status_code==200,response.text
    return a,b,left,right,run_id,source


def test_identical_recapture_preserves_original_observation_run_and_review(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    storage=admin.app.state.storage
    with storage.connection() as db:
        before={r['id']:r['data'] for r in db.sa.execute(select(pending_observations)).mappings()}
    response=ingest(admin,capture_again(left))
    assert response.json()['no_new_transactions'] and response.json()['unchanged']==1
    assert response.json()['match_run_id']==run_id
    assert process(admin,a)==run_id
    with storage.connection() as db:
        assert before=={r['id']:r['data'] for r in db.sa.execute(select(pending_observations)).mappings()}
        assert db.sa.execute(select(func.count()).select_from(runs)).scalar_one()==1
    assert storage.reviews(run_id)[source['sourceId']]['decision']=='Reviewed'


def test_page_reads_and_unchanged_recaptures_do_not_enqueue_matching(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    for _ in range(3):
        result=ingest(admin,capture_again(left)).json()
        assert result['no_new_transactions']
        status=admin.get(PREFIX+'/status').json()
        assert status['processing_states'][a['id']]=={'status':'completed','run_id':run_id}
        assert admin.get('/api/runs',params={'company':a['code']}).status_code==200
        assert admin.get('/api/transfers',params={'customer_id':a['customer_id'],'company':a['code']}).status_code==200
    with admin.app.state.storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(runs)).scalar_one()==1
    assert admin.app.state.storage.reviews(run_id)[source['sourceId']]['decision']=='Reviewed'


def test_new_rows_preserve_ids_and_unchanged_approved_mapping(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    left['rows'].append({**left['rows'][0],'source_pending_id':'aaa-new-row','amount':'-23.00','orig_description':'Ordinary bank payment'})
    left.update(observed_item_count=2,declared_total=2)
    assert ingest(admin,capture_again(left)).json()['inserted']==1
    new_run=process(admin,a)
    assert new_run!=run_id
    rows=admin.get('/api/runs/'+new_run+'/transactions').json()['items']
    retained=next(g['source'] for g in rows if g['source']['pendingObservation']['source_pending_id']=='9448:ofx')
    assert retained['sourceId']==source['sourceId']
    assert retained['counterpartId']==source['counterpartId']
    record=admin.app.state.storage.reviews(new_run)[source['sourceId']]
    assert record['decision']=='Reviewed' and record['note']=='Keep the verified mapping'
    assert record['entry_descriptions']['0']=='AV_Accountant approved transfer'
    assert admin.app.state.storage.reviews(run_id)[source['sourceId']]['decision']=='Reviewed'


def test_changed_source_keeps_historical_approval_but_requires_new_review(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    left['rows'][0]['orig_description']='Updated Transfer to CHECKING xxx0143'
    assert ingest(admin,capture_again(left)).json()['updated']==1
    new_run=process(admin,a)
    assert new_run!=run_id
    assert not admin.app.state.storage.reviews(new_run)
    assert admin.app.state.storage.reviews(run_id)[source['sourceId']]['decision']=='Reviewed'


def test_new_equal_amount_rows_cannot_replace_an_approved_pair(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    for body,identifier in ((left,'new-out'),(right,'new-in')):
        body['rows'].append({**body['rows'][0],'source_pending_id':identifier})
        body.update(observed_item_count=2,declared_total=2)
        assert ingest(admin,capture_again(body)).json()['inserted']==1
    new_run=process(admin,a)
    retained=admin.app.state.storage.reviews(new_run)[source['sourceId']]
    assert retained['decision']=='Reviewed' and retained['counterpart_id']==source['counterpartId']
    row=next(g['source'] for g in admin.get('/api/runs/'+new_run+'/transactions').json()['items'] if g['id']==source['sourceId'])
    assert row['counterpartId']==source['counterpartId'] and not row.get('groupReconciliation')


def test_unchanged_partial_sweep_does_not_replace_previous_complete_run(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    # A partial recapture of previously received rows cannot replace the complete
    # result. Declared total alone is not evidence of a newly received movement.
    left['declared_total']=2
    response=ingest(admin,capture_again(left))
    assert not response.json()['complete'] and response.json()['no_new_transactions']
    assert process(admin,a)==run_id
    assert admin.app.state.storage.reviews(run_id)[source['sourceId']]['decision']=='Reviewed'


def test_register_does_not_resurrect_entries_removed_from_complete_capture(admin):
    a,b,left,right,run_id,source=approved_pair(admin)
    left['rows'].append({**left['rows'][0],'source_pending_id':'later-removed','amount':'-23.00','orig_description':'Office expense'})
    left.update(observed_item_count=2,declared_total=2)
    ingest(admin,capture_again(left));process(admin,a)
    left['rows'].pop();left.update(observed_item_count=1,declared_total=1)
    ingest(admin,capture_again(left));process(admin,a)
    result=admin.get('/api/transactions',params={'customer_id':a['customer_id']}).json()
    assert result['total']==2
