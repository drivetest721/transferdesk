import json
from pathlib import Path
from backend.tests.test_admin import admin, company, account
from backend.tests.test_api import run_sync
from backend.app.services.statement_sources import freeze_sources


def upload(client, co, bank, amount, other):
    desc = ('to' if amount < 0 else 'from')
    response = client.post('/api/imports', data={'manifest': json.dumps({'focus_company': co['code'], 'files': [{'company': co['code'], 'bank_account_id': bank['id']}]})}, files=[('files', ('bank.csv', f'Date,Description,Amount\n2026-06-10,Transfer {desc} CHECKING xxx{other},{amount}\n'))])
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'validated'
    return response.json()


def test_saved_other_company_bank_reused_frozen_and_restored_from_database(admin):
    a, b = company(admin, 'NGASW'), company(admin, 'JSB')
    ba, bb = account(admin, a, '5354'), account(admin, b, '0143')
    old = upload(admin, b, bb, 200, '5354')
    current = upload(admin, a, ba, -200, '0143')
    queued = admin.post('/api/runs', json={'import_id': current['id']}).json()
    # Uploading a replacement after queuing must not change this run's sources.
    upload(admin, b, bb, 300, '5354')
    storage = admin.app.state.storage
    batch = storage.get_import(old['id'])
    for item in batch['files']:
        Path(item['path']).unlink()  # Worker must reconstruct the original bytes.
    from backend.app.services.reconciliation import process_run
    process_run(storage, storage.get_run(queued['id']))
    groups = admin.get(f"/api/runs/{queued['id']}/transactions").json()['items']
    assert len(groups) == 1
    assert groups[0]['source']['otherAmount'] == 200
    assert groups[0]['source']['matchStatus'] == 'matched'
    result = storage.result(storage.get_run(queued['id']))
    assert {f['source_import_id'] for f in result['statement_sources']} == {old['id'], current['id']}
    replacement = run_sync(admin, current)
    assert admin.get(f'/api/runs/{replacement}/transactions').json()['items'][0]['source']['otherAmount'] is None


def test_paused_bank_or_different_customer_never_reused(admin):
    a, b = company(admin, 'NGASW'), company(admin, 'JSB')
    ba, bb = account(admin, a, '5354'), account(admin, b, '0143')
    upload(admin, b, bb, 200, '5354')
    current = upload(admin, a, ba, -200, '0143')
    assert admin.post(f"/api/admin/accounts/{bb['id']}/status", json={'status': 'paused', 'reason': 'Bank paused for verification.', 'expected_version': bb['version']}).status_code == 200
    snapshot = freeze_sources(admin.app.state.storage, admin.app.state.storage.get_import(current['id']))
    assert len(snapshot['files']) == 1


def test_customer_scope_and_saved_statement_inventory(admin):
    a = company(admin, 'NGASW')
    ba = account(admin, a, '5354')
    client = admin.post('/api/admin/customers', json={'name': 'Separate customer'}).json()
    response = admin.post('/api/admin/companies', json={'code': 'OtherCustomer', 'name': 'Separate company', 'customer_id': client['id']})
    assert response.status_code == 201, response.text
    b = response.json()
    bb = account(admin, b, '0143')
    upload(admin, b, bb, 200, '5354')
    upload(admin, a, ba, -200, '0143')
    result = admin.get('/api/registry/statements', params={'company': 'NGASW'})
    assert result.status_code == 200
    assert len(result.json()['items']) == 1
    assert result.json()['items'][0]['company'] == 'NGASW'
    assert 'path' not in result.json()['items'][0]


def test_time_benchmarks_persist_in_profile_with_version_conflict(admin):
    prefs = admin.get('/api/preferences').json()
    body = {'manualSeconds': 120, 'reviewSeconds': 20, 'expected_version': prefs['version']}
    saved = admin.post('/api/preferences/dashboard-benchmarks', json=body)
    assert saved.status_code == 200, saved.text
    assert admin.get('/api/preferences').json()['dashboard_benchmarks'] == {'manualSeconds': 120, 'reviewSeconds': 20}
    assert admin.post('/api/preferences/dashboard-benchmarks', json=body).status_code == 409
    body.update(manualSeconds=-1, expected_version=saved.json()['version'])
    assert admin.post('/api/preferences/dashboard-benchmarks', json=body).status_code == 422


def test_earlier_months_survive_new_statement_and_overlaps_are_replaced(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    ba,bb=account(admin,a,'5354'),account(admin,b,'0143')
    old=upload(admin,b,bb,200,'5354')
    manifest={'focus_company':'JSB','files':[{'company':'JSB','bank_account_id':bb['id']}]}
    august=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('august.csv','Date,Description,Amount\n2026-08-10,Transfer from CHECKING xxx5354,300\n'))]).json()
    assert august['status']=='validated'
    current=upload(admin,a,ba,-200,'0143')
    run=run_sync(admin,current)
    groups=admin.get(f'/api/runs/{run}/transactions').json()['items']
    assert groups[0]['source']['otherAmount']==200
    result=admin.app.state.storage.result(admin.app.state.storage.get_run(run))
    assert len(result['statement_sources'])==3
    # A replacement for June supersedes June, while preserving August.
    upload(admin,b,bb,250,'5354')
    run=run_sync(admin,current)
    groups=admin.get(f'/api/runs/{run}/transactions').json()['items']
    assert groups[0]['source']['otherAmount'] is None


def test_harmless_bank_name_edit_does_not_drop_saved_counterpart(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    ba,bb=account(admin,a,'5354'),account(admin,b,'0143')
    upload(admin,b,bb,200,'5354')
    from sqlalchemy import update
    from backend.app.database import accounts
    with admin.app.state.storage.connection(immediate=True) as db:
        db.sa.execute(update(accounts).where(accounts.c.id==bb['id']).values(name='Renamed bank',version=bb['version']+1))
    current=upload(admin,a,ba,-200,'0143')
    run=run_sync(admin,current)
    assert admin.get(f'/api/runs/{run}/transactions').json()['items'][0]['source']['otherAmount']==200
