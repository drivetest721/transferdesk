from io import BytesIO
from pathlib import Path
import json
import time
import openpyxl
import pytest
from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.app.services.jobs import recover,claim
from backend.app.services.reconciliation import process_run
from backend.app.storage import now,Storage


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path,start_worker=False,auth_required=False,enforce_registry=False)) as api:yield api


def upload(client,invalid=False,conflicting=False):
    # Two source withdrawals genuinely compete for one related-company deposit.
    source='Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx0143,-200.00\n'
    if conflicting:source+='2026-06-10,Transfer to CHECKING xxx0143,-200.00\n'
    if invalid:source+='BAD-DATE,Transfer,-20.00\n'
    other='Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx5354,200.00\n'
    manifest={'focus_company':'NGASW','files':[
        {'company':'NGASW','role':'raw','account':'5354','ownership_verified':True},
        {'company':'JSB','role':'raw','account':'0143','ownership_verified':True}]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv',source)),('files',('other.csv',other))])
    assert response.status_code==200,response.text
    return response.json()


def run_sync(client,batch):
    response=client.post('/api/runs',json={'import_id':batch['id']});assert response.status_code==202,response.text
    run=response.json();storage=client.app.state.storage;claimed=claim(storage)
    assert claimed['id']==run['id']
    target=process_run(storage,claimed)
    with storage.connection() as db:db.execute("UPDATE runs SET status='completed',result_path=?,updated=? WHERE id=?",(str(target),now(),run['id']))
    return run['id']


def test_larger_result_pages_preserve_every_source_entry(client):
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','account':'5354','ownership_verified':True}]}
    source='Date,Description,Amount\n'+''.join(f'2026-06-10,Office purchase {i},-{i+1}.00\n' for i in range(501))
    imported=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv',source))])
    assert imported.status_code==200 and imported.json()['status']=='validated',imported.text
    run=run_sync(client,imported.json())
    path=f'/api/runs/{run}/transactions'
    first=client.get(path,params={'page_size':500}).json()
    second=client.get(path,params={'page_size':500,'page':2}).json()
    assert first['total']==second['total']==501
    assert len(first['items'])==500 and len(second['items'])==1
    assert len({g['id'] for g in first['items']+second['items']})==501
    assert client.get(path,params={'page_size':5001}).status_code==422


def test_upload_run_detail_excel_review_persists_and_versions(client):
    batch=upload(client);assert batch['status']=='validated'
    assert batch['summary']['imported_rows']==2
    assert 'path' not in batch['files'][0]
    run=run_sync(client,batch)
    groups=client.get(f'/api/runs/{run}/transactions',params={'kind':'Intercompany','account':'5354'}).json()
    assert groups['total']==1
    group=groups['items'][0];r=group['source'];assert r['otherAccount']=='0143'
    assert r['matchStatus']=='matched' and not r['postingApproved']
    assert isinstance(r['existingMapped'],bool)
    assert client.get(f'/api/runs/{run}').json()['summary']['timing']['processing_seconds']>=0
    assert client.get(f'/api/runs/{run}/transactions/{group["id"]}').status_code==200
    review={'transaction_id':group['id'],'candidate_id':r['id'],'decision':'Reviewed','note':'Checked against both bank exports','expected_version':0}
    response=client.post(f'/api/runs/{run}/reviews',json=review);assert response.status_code==200,response.text
    assert response.json()['version']==1
    assert client.post(f'/api/runs/{run}/reviews',json=review).status_code==409
    export=client.get(f'/api/runs/{run}/export.xlsx',params={'decisions_only':True})
    assert export.status_code==200 and 'spreadsheetml' in export.headers['content-type']
    book=openpyxl.load_workbook(BytesIO(export.content));assert book.sheetnames==['Interbank','Intercompany']
    row=list(book['Intercompany'].values)[1];assert row[7]=='0143';assert row[15]=='Reviewed';assert row[16]==review['note'];assert row[17]=='Yes'
    reopened=Storage(client.app.state.storage.root)
    assert reopened.reviews(run)[group['id']]['note']==review['note']
    assert client.get(f'/api/runs/{run}/reviews').json()['history'][0]['version']==1


def test_invalid_rows_report_file_and_row_and_cannot_run(client):
    batch=upload(client,invalid=True)
    assert batch['status']=='invalid';assert batch['errors'][0]['filename']=='source.csv';assert batch['errors'][0]['row']==3
    assert client.post('/api/runs',json={'import_id':batch['id']}).status_code==409


def test_candidate_conflict_and_wrong_candidate_rejected(client):
    run=run_sync(client,upload(client,conflicting=True))
    groups=client.get(f'/api/runs/{run}/transactions').json()['items'];assert len(groups)==2
    assert all(g['source']['matchStatus']=='suggested' for g in groups)
    for i,g in enumerate(groups):
        response=client.post(f'/api/runs/{run}/reviews',json={'transaction_id':g['id'],'candidate_id':g['source']['id'],'decision':'Reviewed'})
        assert response.status_code==(200 if i==0 else 409),response.text
    assert client.post(f'/api/runs/{run}/reviews',json={'transaction_id':groups[0]['id'],'candidate_id':groups[1]['source']['id'],'decision':'Reviewed','expected_version':1}).status_code==422


def test_restart_requeues_interrupted_job_and_isolates_batches(client):
    a=upload(client);b=upload(client)
    assert a['files'][0]['sha256']==b['files'][0]['sha256']
    storage=client.app.state.storage
    assert storage.get_import(a['id'])['files'][0]['path']!=storage.get_import(b['id'])['files'][0]['path']
    run=client.post('/api/runs',json={'import_id':a['id']}).json()
    assert claim(storage)['id']==run['id'];recover(storage)
    assert storage.get_run(run['id'])['status']=='queued'


def test_persistent_worker_completes_upload_run(tmp_path):
    with TestClient(create_app(tmp_path,start_worker=True,auth_required=False,enforce_registry=False)) as client:
        batch=upload(client);run=client.post('/api/runs',json={'import_id':batch['id']}).json()
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            state=client.get('/api/runs/'+run['id']).json()
            if state['status'] in ('failed','completed'):break
            time.sleep(.1)
        assert state['status']=='completed',state


def test_unsupported_files_missing_metadata_and_not_ready_errors(client):
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','account':'5354'}]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('bad.pdf',b'bad'))])
    assert response.status_code==415
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('../bad.csv',b'bad'))])
    assert response.status_code==422
    assert client.get('/api/runs/missing').status_code==404
    batch=upload(client);run=client.post('/api/runs',json={'import_id':batch['id']}).json()
    assert client.get('/api/runs/'+run['id']+'/transactions').status_code==409


def test_explicit_reference_ownership_optional_and_hash_tampering(client):
    batch=upload(client);storage=client.app.state.storage
    run=client.post('/api/runs',json={'import_id':batch['id']}).json();claimed=claim(storage)
    source=Path(storage.get_import(batch['id'])['files'][0]['path']);source.write_text('changed')
    with pytest.raises(ValueError,match='Input changed'):process_run(storage,claimed)


def test_ownership_requires_explicit_account_and_missing_metadata_stays_unverified(client):
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','ownership_verified':True}]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('Bank_5354.csv','Date,Description,Amount\n2026-06-10,Transfer,-100\n'))])
    assert response.status_code==422
    manifest['files'][0]={'company':'NGASW','role':'raw','account':'5354'}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('arbitrary.csv','Date,Description,Amount,Currency\n2026-06-10,Transfer to CHECKING xxx5504,-100,USD\n'))])
    assert response.json()['summary']['ownership_unverified_rows']==1
    storage=client.app.state.storage
    from backend.app.engine.runner import ReconciliationEngine
    from backend.app.engine.models import EngineConfig
    from backend.app.services.imports import engine_inputs
    engine=ReconciliationEngine(EngineConfig('NGASW',storage.root/'currency-test'),engine_inputs(storage.get_import(response.json()['id']))).load()
    assert engine.transactions[0]['currency']=='USD'


def test_xlsx_spent_received_and_literal_formula_export(client):
    book=openpyxl.Workbook();sheet=book.active
    sheet.append(['Date','Description','Spent','Received']);sheet.append(['2026-06-10','Transfer from CHECKING xxx5354',None,200])
    buffer=BytesIO();book.save(buffer)
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','account':'5354','ownership_verified':True},{'company':'JSB','role':'raw','account':'0143','ownership_verified':True}]}
    source='Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx0143,-200\n'
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv',source)),('files',('counterpart.xlsx',buffer.getvalue()))])
    assert response.json()['status']=='validated',response.text
    run=run_sync(client,response.json());group=client.get(f'/api/runs/{run}/transactions').json()['items'][0]
    row=group['source'];client.post(f'/api/runs/{run}/reviews',json={'transaction_id':group['id'],'candidate_id':row['id'],'decision':'Held for review','note':'=HYPERLINK("bad")'})
    output=openpyxl.load_workbook(BytesIO(client.get(f'/api/runs/{run}/export.xlsx').content))
    assert output['Intercompany'].cell(2,17).data_type=='s'
    filtered=openpyxl.load_workbook(BytesIO(client.get(f'/api/runs/{run}/export.xlsx',params={'account':'9999'}).content))
    assert all(s.max_row==1 for s in filtered)


def test_worker_restart_recovers_actual_interrupted_job(tmp_path):
    with TestClient(create_app(tmp_path,start_worker=False,auth_required=False,enforce_registry=False)) as api:
        batch=upload(api);run=api.post('/api/runs',json={'import_id':batch['id']}).json();claim(api.app.state.storage)
    with TestClient(create_app(tmp_path,start_worker=True,auth_required=False,enforce_registry=False)) as api:
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            state=api.get('/api/runs/'+run['id']).json()
            if state['status'] in ('failed','completed'):break
            time.sleep(.1)
        assert state['status']=='completed' and state['attempts']==2,state


def test_completed_run_lookup_filters_before_dashboard_selection(client):
    identifier=run_sync(client,upload(client))
    completed=client.get('/api/runs?company=NGASW&status=completed').json()['items']
    assert completed[0]['id']==identifier
    assert completed[0]['file_count']==2
    assert client.get('/api/runs?company=NGASW&status=failed').json()['items']==[]
