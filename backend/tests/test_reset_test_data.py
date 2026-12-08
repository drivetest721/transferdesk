from sqlalchemy import select, func
from backend.tests.test_admin import admin, company, account
from backend.tests.test_transfer_scope import matching_run
from backend.app.database import runs, companies, users, audit_events, uploaded_files
from backend.reset_test_data import reset
import json


def test_reset_previews_backs_up_and_preserves_workspace(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    matching_run(admin,'NGASW',[a,b],[account(admin,a,'5354'),account(admin,b,'0143')])
    storage=admin.app.state.storage
    group=admin.get('/api/transfers',params={'customer_id':a['customer_id'],'company':'NGASW'}).json()['items'][0]
    assert admin.post('/api/transactions/opened',json={'run_id':group['run_id'],'candidate_id':group['source']['id']}).status_code==200
    assert admin.post('/api/runs/'+group['run_id']+'/reviews',json={'transaction_id':group['transaction_id'],'candidate_id':group['source']['id'],'decision':'Reviewed'}).status_code==200
    user=admin.get('/api/auth/me').json()
    assert admin.post('/api/notes',json={'entity_type':'transfer','entity_id':group['id'],'body':'@Workspace Admin verify this transfer.','mention_ids':[user['id']]}).status_code==200
    assert reset(storage)['preview']['runs']==1
    result=reset(storage,apply=True)
    assert all(count==0 for count in result['verified_empty'].values())
    assert {'audit_events','request_logs','review_history','collaboration_notes','mention_notifications','notification_outbox'}<=result['verified_empty'].keys()
    assert result['cleared']['review_history']==1
    assert result['cleared']['mention_notifications']==1
    assert result['cleared']['audit_events']>0
    assert result['cleared']['request_logs']>0
    from pathlib import Path
    backup=json.loads((Path(result['backup'])/'operational-data.json').read_text(encoding='utf-8'))
    assert len(backup['runs'])==1
    assert backup['uploaded_files'][0]['content']['base64']
    with storage.connection() as db:
        for table in (runs,audit_events,uploaded_files):
            assert db.sa.execute(select(func.count()).select_from(table)).scalar_one()==0
        assert db.sa.execute(select(func.count()).select_from(companies)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(users)).scalar_one()==1
    assert admin.get('/api/transfers',params={'customer_id':a['customer_id']}).json()['total']==0
    # A tab left open across reset must not recreate or approve deleted results.
    stale=admin.post('/api/runs/'+backup['runs'][0]['id']+'/reviews',json={'transaction_id':'old-source','candidate_id':'old-candidate','decision':'Reviewed'})
    assert stale.status_code==404
    assert 'reset' in stale.json()['detail']


def test_reset_refuses_active_matching(admin):
    import pytest
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    run=matching_run(admin,'NGASW',[a,b],[account(admin,a,'5354'),account(admin,b,'0143')])
    storage=admin.app.state.storage
    with storage.connection() as db:
        db.sa.execute(runs.update().where(runs.c.id==run).values(status='running'))
    with pytest.raises(RuntimeError,match='queued or running'):
        reset(storage,apply=True)
    with storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(runs)).scalar_one()==1



def test_reset_clears_extension_captures_but_never_settings(admin,monkeypatch):
    from backend.tests.test_pending_sync import mapping,payload,ingest,ORIGIN
    from backend.app.pending_sync import PREFIX
    from backend.app.database import pending_mappings,pending_observations,pending_batches,accounts,metadata
    from backend.reset_test_data import TABLES
    monkeypatch.setenv('QBO_PENDING_EXTENSION_ORIGINS',ORIGIN)
    co=company(admin,'PASSIVE');bank=account(admin,co)
    mapping(admin,co,bank,'123456789','567')
    assert admin.get(PREFIX+'/status').json()['items'][0]['source']=='Not captured yet'
    assert ingest(admin,payload(co,'123456789')).status_code==200
    storage=admin.app.state.storage
    result=reset(storage,apply=True)
    assert result['cleared']['pending_observations']==1 and result['cleared']['pending_observation_batches']==1
    with storage.connection() as db:
        for table in (pending_observations,pending_batches):
            assert db.sa.execute(select(func.count()).select_from(table)).scalar_one()==0
        assert db.sa.execute(select(func.count()).select_from(pending_mappings)).scalar_one()==1
        assert db.sa.execute(select(func.count()).select_from(accounts)).scalar_one()==1
    item=admin.get(PREFIX+'/status').json()['items'][0]
    assert (item['realm_id'],item['qbo_bank_account_id'],item['source'])==('123456789','567','Not captured yet')
    settings={'customers','companies','bank_accounts','users','sessions','user_preferences','workspace_preferences','application_state',
              'notification_rules','pending_bank_mappings','qbo_bank_links','qbo_connections','qbo_oauth_states','pending_bridge_tokens'}
    assert not TABLES&settings
    assert not {t for t in TABLES if t.startswith('qbo_posting')}
    assert TABLES<={t.name for t in metadata.sorted_tables}


def test_fresh_start_removes_files_backups_and_history_but_keeps_configuration(admin):
    from pathlib import Path
    from backend.app.database import workspace_preferences,accounts
    from backend.app.storage import now
    a,b=company(admin,'FRESH_A'),company(admin,'FRESH_B')
    matching_run(admin,a['code'],[a,b],[account(admin,a,'5354'),account(admin,b,'0143')])
    storage=admin.app.state.storage;root=storage.root
    (root/'reset-backups'/'old').mkdir(parents=True)
    (root/'reset-backups'/'old'/'operational-data.json').write_text('old transaction backup')
    (root/'worker.log').write_text('old transaction log')
    (root/'company-config.json').write_text('keep company configuration')
    key='pending_processing_'+a['id']
    with storage.connection() as db:
        db.sa.execute(workspace_preferences.insert().values(key=key,data=json.dumps({'automatic':False}),version=1,updated=now()))
    preview=reset(storage,fresh_start=True)
    assert preview['fresh_start'] and preview['preview']['runs']==1
    assert (root/'imports').exists() and (root/'reset-backups').exists()
    result=reset(storage,apply=True,fresh_start=True)
    assert result['backup'] is None and result['preserved_posting_runs']==[]
    assert all(value==0 for value in result['remaining_total'].values())
    for name in ('imports','runs','reset-backups'):assert not (root/name).exists()
    assert (root/'worker.log').read_text()==''
    assert (root/'company-config.json').read_text()=='keep company configuration'
    with storage.connection() as db:
        assert db.sa.execute(select(func.count()).select_from(companies)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(accounts)).scalar_one()==2
        assert db.sa.execute(select(func.count()).select_from(users)).scalar_one()==1
        saved=db.sa.execute(select(workspace_preferences).where(workspace_preferences.c.key==key)).mappings().one()
        assert json.loads(saved['data'])=={'automatic':True} and saved['version']==2


def test_fresh_start_refuses_a_transaction_directory_resolving_outside_service_root(admin,monkeypatch,tmp_path):
    import pytest
    from pathlib import Path
    from backend.reset_test_data import transaction_files
    storage=admin.app.state.storage
    target=storage.root/'imports';target.mkdir(exist_ok=True)
    original=Path.resolve
    def resolved(path,*args,**kwargs):
        if path==target:return storage.root.parent/'outside-service-data'
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'resolve',resolved)
    with pytest.raises(RuntimeError,match='outside the service data directory'):transaction_files(storage)
