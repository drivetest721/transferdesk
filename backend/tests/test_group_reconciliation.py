import json
from io import BytesIO
import openpyxl
import pytest
from backend.tests.test_admin import admin, company, account
from backend.tests.test_api import run_sync


def upload_group(client, incoming_count=2, ordinary=False):
    source = company(client, 'NGASW')
    target = company(client, 'JSB')
    banks = [account(client, source, '5354'), account(client, target, '0143'), account(client, target, '0218')]
    receipt = 'Sales deposit' if ordinary else 'Funds Transfer'
    withdrawal = 'Payment' if ordinary else 'Transfer to CHECKING ****5354'
    data = ['Date,Description,Amount\n' + f'2026-05-18,{receipt},200\n' * incoming_count,
            f'Date,Description,Amount\n2026-05-18,{withdrawal},-200\n',
            f'Date,Description,Amount\n2026-05-18,{withdrawal},-200\n']
    manifest = {'focus_company': 'NGASW', 'files': [
        {'company': co, 'bank_account_id': bank['id']} for co, bank in zip(['NGASW', 'JSB', 'JSB'], banks)]}
    response = client.post('/api/imports', data={'manifest': json.dumps(manifest)},
                           files=[('files', (f'bank-{i}.csv', value)) for i, value in enumerate(data)])
    assert response.status_code == 200, response.text
    batch = response.json()
    assert batch['status'] == 'validated', batch
    run = run_sync(client, batch)
    response = client.get(f'/api/runs/{run}/transactions')
    assert response.status_code == 200, response.text
    return run, response.json()['items']


def test_repeated_receipts_form_honest_group_and_approve_atomically(admin):
    run, rows = upload_group(admin)
    assert len(rows) == 2
    assert all(r['source']['matchStatus'] == 'group_matched' for r in rows)
    assert all(r['source']['score'] == .99 for r in rows)
    group = rows[0]['source']['groupReconciliation']
    assert group['countPerSide'] == 2 and group['total'] == 400
    assert len(set(group['memberIds'])) == 4
    assert all(r['source']['counterpartId'] is None and r['source']['otherAmount'] is None for r in rows)
    row = rows[0]['source']
    payload = {'transaction_id': row['sourceId'], 'candidate_id': row['id'], 'decision': 'Reviewed', 'note': 'Verified the whole group.', 'expected_version': 0}
    response = admin.post(f'/api/runs/{run}/reviews', json=payload)
    assert response.status_code == 200, response.text
    assert len(response.json()['group_records']) == 2
    saved = admin.get(f'/api/runs/{run}/reviews').json()['items']
    assert all(saved[r['source']['sourceId']]['decision'] == 'Reviewed' for r in rows)
    from backend.app.transactions import flags
    assert all(flags(admin.app.state.storage)[1][key] for key in group['memberIds'])
    # Replaying an old version cannot partially change a group.
    assert admin.post(f'/api/runs/{run}/reviews', json=payload).status_code == 409
    response = admin.post(f'/api/runs/{run}/reviews', json={**payload, 'decision': 'Held for review', 'expected_version': 1})
    assert response.status_code == 200, response.text
    saved = admin.get(f'/api/runs/{run}/reviews').json()['items']
    assert all(saved[r['source']['sourceId']]['decision'] == 'Held for review' for r in rows)
    assert not any(flags(admin.app.state.storage)[1][key] for key in group['memberIds'])
    assert admin.get(f'/api/runs/{run}/transactions',params={'status':'held'}).json()['total']==2
    assert admin.get(f'/api/runs/{run}/transactions',params={'status':'manual'}).json()['total']==2
    history=admin.get(f'/api/activity/transactions/{run}/{row["sourceId"]}').json()
    assert any(item['action']=='Reviewed' for item in history['counterpart_items'])
    assert any(item['action']=='Matched' and item['transaction']['company']=='JSB' for item in history['counterpart_items'])
    opened=admin.post('/api/transactions/opened',json={'run_id':run,'candidate_id':row['id']})
    assert opened.status_code==200,opened.text
    assert set(opened.json()['opened_ids'])==set(group['memberIds'])
    workbook=admin.get(f'/api/runs/{run}/export.xlsx')
    assert workbook.status_code==200,workbook.text
    book=openpyxl.load_workbook(BytesIO(workbook.content))
    assert len(list(book['Group members'].values))==5


@pytest.mark.parametrize('count,ordinary', [(1, False), (3, False), (2, True)])
def test_unbalanced_or_ordinary_entries_never_become_ready_groups(admin, count, ordinary):
    _, rows = upload_group(admin, count, ordinary)
    assert not any(r['source'].get('groupReconciliation') for r in rows)


def test_bank_reference_parser_supports_masks_but_not_arbitrary_numbers():
    from backend.tests.helpers import tx, synthetic
    engine = synthetic([tx('a', '5354', -20000, 'Transfer to CHECKING xxx5504'), tx('b', '5504', 20000, 'Deposit')])
    for text in ['Transfer to CHECKING ****5504', 'Transfer to CHECKING xxxx5504', 'Account ending in 5504', 'Account #5504']:
        assert engine.bank_transfer_references(text, -20000)[0] == {'5504'}
    assert not engine.bank_transfer_references('Invoice 5504 dated 2026', -20000)[0]
    assert engine.bank_transfer_references('Transfer from CHECKING ****5504', -20000)[1]


def test_equal_suffixes_in_different_companies_do_not_hide_unique_bank_identity():
    from backend.tests.helpers import tx, synthetic
    engine = synthetic([tx('a', '5354', -20000, 'Transfer to CHECKING xxx5504'),
                        tx('b', '5504', 20000, 'Deposit', company='JSB'),
                        tx('c', '5504', 30000, 'Deposit', company='NGASW')])
    row = next(r for frame in engine.tables.values() for r in frame.to_dict('records') if r['Source Account'] == '5354')
    assert row['Counterpart Company'] == 'JSB'
    assert row['Evidence Score'] == .99


def test_group_approval_checks_every_bank_pair_exception(admin):
    run,rows=upload_group(admin)
    registry=admin.get('/api/registry').json()
    banks={(a['company_code'],a['last_four']):a for a in registry['accounts']}
    rule={'name':'Do not approve this bank pair','source_account_id':banks['JSB','0143']['id'],
          'target_account_id':banks['NGASW','5354']['id'],'action':'block','expected_version':0}
    response=admin.post('/api/settings/bank-exceptions',json=rule)
    assert response.status_code==201,response.text
    row=admin.get(f'/api/runs/{run}/transactions').json()['items'][0]['source']
    assert row['approvalBlocked']
    response=admin.post(f'/api/runs/{run}/reviews',json={'transaction_id':row['sourceId'],'candidate_id':row['id'],
                       'decision':'Reviewed','note':'Checked','expected_version':0})
    assert response.status_code==422,response.text
    assert not admin.get(f'/api/runs/{run}/reviews').json()['items']


def test_overlapping_exports_are_not_treated_as_independent_identical_receipts(tmp_path):
    from backend.app.engine.models import EngineConfig,InputFile
    from backend.app.engine.runner import ReconciliationEngine
    first=tmp_path/'first.csv';second=tmp_path/'second.csv'
    first.write_text('Date,Description,Amount\n2026-05-18,Funds Transfer,200\n')
    second.write_text('Date,Description,Amount\n2026-05-18,Funds Transfer,200\n2026-05-19,Other receipt,1\n')
    inputs=[InputFile('NGASW','raw',p,p.name,account='5354',ownership_verified=True) for p in (first,second)]
    engine=ReconciliationEngine(EngineConfig('NGASW',tmp_path/'out'),inputs).load()
    repeated=[t for t in engine.transactions if t['cents']==20000]
    assert len(repeated)==2
    assert all(t['duplicate_count']==2 for t in repeated)


def test_notebook_engine_export_keeps_group_members_without_fake_pair_rows(tmp_path):
    from backend.app.engine.models import EngineConfig,InputFile
    from backend.app.engine.runner import ReconciliationEngine
    inputs=[]
    for company,bank,description,amount,count in [('NGASW','5354','Funds Transfer',200,2),
                                                ('JSB','0143','Transfer to CHECKING xxx5354',-200,1),
                                                ('JSB','0218','Transfer to CHECKING xxx5354',-200,1)]:
        path=tmp_path/(bank+'.csv')
        path.write_text('Date,Description,Amount\n'+f'2026-05-18,{description},{amount}\n'*count)
        inputs.append(InputFile(company,'raw',path,path.name,account=bank,ownership_verified=True))
    engine=ReconciliationEngine(EngineConfig('NGASW',tmp_path/'output'),inputs).load().match()
    target=tmp_path/'review.xlsx'
    engine.export_workbook(target,engine.tables)
    book=openpyxl.load_workbook(target)
    assert len(list(book['Group members'].values))==5
    rows=list(book['Intercompany'].values)[1:]
    assert len(rows)==2
    assert all(row[7] is None and row[10] is None and row[11]==.99 for row in rows)
