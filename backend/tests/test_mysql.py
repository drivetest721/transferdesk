"""Opt-in integration test against a dedicated MySQL database ending in _test."""
import os
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from sqlalchemy import create_engine,select,func,text
from sqlalchemy.engine import make_url
from alembic.config import Config
from alembic import command
from fastapi.testclient import TestClient
from backend.app.database import metadata,uploaded_files,observations,candidates,audit_events,request_logs
from backend.app.main import create_app


@pytest.mark.skipif(not os.environ.get('QBO_TEST_DATABASE_URL'),reason='Set a dedicated QBO_TEST_DATABASE_URL to run real MySQL integration')
def test_real_mysql_admin_worker_persistence_locks_and_logging(tmp_path):
    url=os.environ['QBO_TEST_DATABASE_URL'];parsed=make_url(url)
    assert parsed.drivername=='mysql+pymysql' and parsed.database.endswith('_test'),'Never run against the application database'
    engine=create_engine(url)
    # This fixture owns only the explicitly configured disposable test schema.
    metadata.drop_all(engine)
    with engine.begin() as db:db.execute(text('DROP TABLE IF EXISTS alembic_version'))
    config=Config(str(Path(__file__).resolve().parents[1]/'alembic.ini'));config.attributes['database_url']=url
    command.upgrade(config,'head')
    password='MySQL-only-integration-pass-123'
    with TestClient(create_app(tmp_path,database_url=url,start_worker=True)) as client:
        assert client.get('/api/health').json()['database']=='mysql'
        assert client.post('/api/auth/bootstrap',json={'username':'mysql-admin','display_name':'MySQL Test','password':password}).status_code==201
        assert client.post('/api/auth/login',json={'username':'mysql-admin','password':password}).status_code==200
        registered=[]
        for code,suffix in [('ALPHA','1001'),('BETA','0143')]:
            co=client.post('/api/admin/companies',json={'code':code,'name':code+' Company','aliases':[]}).json()
            response=client.post(f'/api/admin/companies/{co["id"]}/accounts',json={'name':'Checking '+suffix,'bank_name':'Test bank','last_four':suffix,'ownership_verified':True})
            assert response.status_code==201,response.text
            registered.append((co,response.json()))
        manifest={'focus_company':'ALPHA','files':[{'company':co['code'],'role':'raw','bank_account_id':bank['id']} for co,bank in registered]}
        response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('alpha.csv','Date,Description,Amount\n2026-06-10,Transfer to CHECKING xxx0143,-200.00\n')),('files',('beta.csv','Date,Description,Amount\n2026-06-10,Transfer from CHECKING xxx1001,200.00\n'))])
        assert response.status_code==200 and response.json()['status']=='validated',response.text
        imported=response.json();run=client.post('/api/runs',json={'import_id':imported['id']}).json()
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            state=client.get('/api/runs/'+run['id']).json()
            if state['status'] in ('completed','failed'):break
            time.sleep(.15)
        assert state['status']=='completed',state
        group=client.get('/api/runs/'+run['id']+'/transactions').json()['items'][0]
        assert group['source']['otherAccount']=='0143'
        review={'transaction_id':group['id'],'candidate_id':group['source']['id'],'decision':'Reviewed','note':'MySQL persistence test','expected_version':0}
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:client.post('/api/runs/'+run['id']+'/reviews',json=review).status_code,range(2)))
        assert sorted(outcomes)==[200,409],outcomes
        storage=client.app.state.storage
        with storage.connection() as db:
            assert db.sa.execute(select(func.count()).select_from(uploaded_files)).scalar_one()==2
            assert db.sa.execute(select(func.count()).select_from(observations)).scalar_one()==2
            assert db.sa.execute(select(func.count()).select_from(candidates)).scalar_one()==1
            assert db.sa.execute(select(func.count()).select_from(audit_events)).scalar_one()>5
            assert db.sa.execute(select(func.count()).select_from(request_logs)).scalar_one()>5
        bank=registered[0][1]
        assert client.post(f'/api/admin/accounts/{bank["id"]}/status',json={'status':'paused','reason':'Pause test','expected_version':1}).status_code==200
        assert client.post('/api/runs',json={'import_id':imported['id']}).status_code==409
        stored=storage.get_run(run['id'])
        Path(stored['result_path']).unlink()
        export=client.get('/api/runs/'+run['id']+'/export.xlsx')
        assert export.status_code==200
        import openpyxl
        from io import BytesIO
        book=openpyxl.load_workbook(BytesIO(export.content))
        assert book['Intercompany'].cell(2,8).value=='0143'
    # New API instance, same MySQL database: users, results and history survive.
    with TestClient(create_app(tmp_path,database_url=url,start_worker=False)) as client:
        client.post('/api/auth/login',json={'username':'mysql-admin','password':password})
        assert client.get('/api/runs/'+run['id']+'/reviews').json()['items'][group['id']]['version']==1
        from backend.reset_test_data import reset
        result=reset(client.app.state.storage,apply=True,fresh_start=True)
        assert result['backup'] is None and result['preserved_posting_runs']==[]
        assert all(count==0 for count in result['remaining_total'].values())
        assert len(client.get('/api/registry').json()['companies'])==2
        assert len(client.get('/api/registry').json()['accounts'])==2
        assert client.get('/api/storage-metrics').json()['transfer_entries']==0
        assert client.get('/api/runs/'+run['id']).status_code==404
