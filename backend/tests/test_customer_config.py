import json
from sqlalchemy import select
from backend.tests.test_admin import admin,company,account,PASSWORD
from backend.tests.test_pending_sync import payload,ingest
from backend.app.pending_sync import PREFIX
from backend.app.database import pending_mappings,qbo_bank_links
from backend.app.customer_config import sync
from backend.app.qbo_client import configuration


def write_config(monkeypatch,tmp_path,customers):
    path=tmp_path/'customers.json';path.write_text(json.dumps({'customers':customers}),encoding='utf-8')
    monkeypatch.setenv('QBO_CUSTOMER_CONFIG_FILE',str(path))
    return path


def two_companies(admin):
    a,b=company(admin,'NGASW'),company(admin,'JSB')
    banks={'a1':account(admin,a,'5354'),'a2':account(admin,a,'5384'),'b1':account(admin,b,'0143')}
    return a,b,banks


def config_for(a,b,capture=True):
    return {a['customer_id']:{'pending_capture':capture,'companies':{
        'NGASW':{'realm_id':'111111','banks':[{'last_four':'5354','qbo_account_id':'35'},{'last_four':'5384','qbo_account_id':'36'}]},
        'JSB':{'realm_id':'222222','banks':[{'last_four':'0143','qbo_account_id':'35'}]}}}}


def test_sync_writes_both_mapping_tables_idempotently_and_reports_problems(admin,monkeypatch,tmp_path):
    a,b,banks=two_companies(admin);storage=admin.app.state.storage
    write_config(monkeypatch,tmp_path,config_for(a,b))
    dry=sync(storage,dry_run=True)
    assert len(dry['applied'])==3 and not dry['errors']
    with storage.connection() as db:assert not db.sa.execute(select(pending_mappings)).first()  # Dry run wrote nothing.
    report=sync(storage)
    assert len(report['applied'])==3 and not report['errors'],report
    with storage.connection() as db:
        pending={(r['realm_id'],r['qbo_bank_account_id'],r['bank_account_id']) for r in db.sa.execute(select(pending_mappings)).mappings()}
        links={(r['company_id'],r['qbo_account_id'],r['bank_account_id']) for r in db.sa.execute(select(qbo_bank_links)).mappings()}
    # The same QBO account ID (35) in two different realms stays separate.
    assert pending=={('111111','35',banks['a1']['id']),('111111','36',banks['a2']['id']),('222222','35',banks['b1']['id'])}
    assert links=={(a['id'],'35',banks['a1']['id']),(a['id'],'36',banks['a2']['id']),(b['id'],'35',banks['b1']['id'])}
    again=sync(storage);assert not again['applied'] and len(again['unchanged'])==3
    # A changed file never silently reassigns existing provenance.
    changed=config_for(a,b);changed[a['customer_id']]['companies']['NGASW']['banks'][0]['qbo_account_id']='99'
    changed[a['customer_id']]['companies']['MISSING']={'realm_id':'333','banks':[]}
    write_config(monkeypatch,tmp_path,changed)
    problems=' '.join(sync(storage)['errors'])
    assert 'conflicts with an existing pending mapping' in problems and 'MISSING: company code not found' in problems


def test_sync_does_not_create_pending_mapping_when_qbo_link_conflicts(admin,monkeypatch,tmp_path):
    a,_,banks=two_companies(admin);storage=admin.app.state.storage
    with storage.connection() as db:
        db.sa.execute(qbo_bank_links.insert().values(company_id=a['id'],qbo_account_id='99',bank_account_id=banks['a1']['id'],updated='2026-01-01T00:00:00+00:00'))
    config={a['customer_id']:{'pending_capture':True,'companies':{'NGASW':{'realm_id':'111111','banks':[{'last_four':'5354','qbo_account_id':'35'}]}}}}
    write_config(monkeypatch,tmp_path,config)
    report=sync(storage)
    assert any('conflicts with an existing QBO bank link' in error for error in report['errors'])
    with storage.connection() as db:
        assert db.sa.execute(select(pending_mappings).where(pending_mappings.c.bank_account_id==banks['a1']['id'])).first() is None


def test_browser_pending_mapping_updates_customer_file(admin,monkeypatch,tmp_path):
    a,_,banks=two_companies(admin)
    path=write_config(monkeypatch,tmp_path,{a['customer_id']:{'pending_capture':True,'companies':{'NGASW':{'realm_id':'111111','banks':[]}}}})
    body={'company_id':a['id'],'bank_account_id':banks['a1']['id'],'realm_id':'111111','qbo_bank_account_id':'35','ownership_confirmed':True}
    response=admin.post(PREFIX+'/mapping',json=body)
    assert response.status_code==200,response.text
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['customers'][a['customer_id']]['companies']['NGASW']['banks']==[{'last_four':'5354','qbo_account_id':'35'}]


def test_invalid_files_are_rejected_with_a_readable_reason(admin,monkeypatch,tmp_path):
    a,b,_=two_companies(admin)
    bad=config_for(a,b);bad[a['customer_id']]['companies']['NGASW']['realm_id']='not-a-realm'
    write_config(monkeypatch,tmp_path,bad)
    assert any('numeric QBO realm_id' in e for e in sync(admin.app.state.storage)['errors'])
    assert 'numeric QBO realm_id' in admin.get(PREFIX+'/status').json()['passive_capture']['reason']
    write_config(monkeypatch,tmp_path,{'Nobody':{'companies':{}}})
    assert any('was not found' in e for e in sync(admin.app.state.storage)['errors'])


def test_passive_scope_covers_every_configured_company_and_bank(admin,monkeypatch,tmp_path):
    a,b,_=two_companies(admin);storage=admin.app.state.storage
    write_config(monkeypatch,tmp_path,config_for(a,b,capture=False));sync(storage)
    assert not admin.get(PREFIX+'/status').json()['passive_capture']['ready']
    write_config(monkeypatch,tmp_path,config_for(a,b,capture=True))
    policy=admin.get(PREFIX+'/status').json()['passive_capture']
    assert policy['ready']
    context=admin.get(PREFIX+'/capture-context').json()
    assert len(context['items'])==3 and all('rows' not in item for item in context['items'])
    assert context['passive_capture']['ready']
    assert {s['realm_id']:sorted(x['qbo_bank_account_id'] for x in s['banks']) for s in policy['scopes']}=={'111111':['35','36'],'222222':['35']}
    for co,realm,bank,suffix,amount in ((a,'111111','36','0143','-500.00'),(b,'222222','35','5384','500.00')):
        body=payload(co,realm,bank,amount=amount,suffix=suffix,identifier='id-'+realm)
        body.update(capture_method='PASSIVE_QBO_BROWSER',pending_view_confirmed=True)
        response=ingest(admin,body);assert response.status_code==200,response.text
    # A bank not in the configuration is refused even inside a configured realm.
    body=payload(a,'111111','99');body.update(capture_method='PASSIVE_QBO_BROWSER',pending_view_confirmed=True)
    assert ingest(admin,body).status_code in (403,)
    matched=admin.post(PREFIX+'/match',json={'company_id':a['id'],'capture_method':'PASSIVE_QBO_BROWSER','automatic':True})
    assert matched.status_code==200,matched.text


def test_actual_qbo_for_review_row_shape_is_accepted(admin,monkeypatch,tmp_path):
    a,b,_=two_companies(admin)
    write_config(monkeypatch,tmp_path,config_for(a,b));sync(admin.app.state.storage)
    body=payload(a,'111111','35')
    body['rows'][0].update(olb_txn_date='2026-06-10T17:00:00-07:00',rule_id='28',rule_name='American Express OUT',category_source='Rule',
        assessment_status=[{'key':'completeness_confidence','status':'pass','value':'Category prediction is confident'},{'key':'sufficient_history','status':'fail','value':'Need 2 similar past transactions'}],
        enrichment_status={'matching':'COMPLETE','payee':'COMPLETE','categorization':'COMPLETE'})
    response=ingest(admin,body);assert response.status_code==200,response.text
    rows=admin.get(PREFIX+'/status',params={'company_id':a['id']}).json()['items'][0]['rows']
    assert rows[0]['rule_id']=='28' and rows[0]['assessment_status'][1]['status']=='fail'


def test_customer_without_intuit_block_uses_workspace_app(admin,monkeypatch,tmp_path):
    a,b,_=two_companies(admin)
    write_config(monkeypatch,tmp_path,config_for(a,b))
    monkeypatch.setenv('QBO_CLIENT_ID','workspace-app')
    assert configuration(a['customer_id'])['client_id']=='workspace-app'
    assert configuration('unlisted-customer')['client_id']==''  # Unlisted customers still fail closed.


def test_lan_same_origin_requests_are_accepted_and_foreign_origins_refused(admin):
    host='http://192.168.1.50:8012'
    admin.post('/api/auth/logout')
    ok=admin.post('/api/auth/login',json={'username':'admin','password':PASSWORD},headers={'Origin':host,'Host':'192.168.1.50:8012'})
    assert ok.status_code!=403,ok.text
    forged=admin.post('/api/auth/login',json={'username':'admin','password':PASSWORD},headers={'Origin':'http://192.168.1.99:8012','Host':'192.168.1.50:8012'})
    assert forged.status_code==403


def test_customer_specific_intuit_app_comes_from_the_customer_file(admin,monkeypatch,tmp_path):
    a,b,_=two_companies(admin)
    own=config_for(a,b);own[a['customer_id']]['intuit']={'client_id':'own-app','client_secret':'own-secret','environment':'sandbox'}
    write_config(monkeypatch,tmp_path,own)
    monkeypatch.setenv('QBO_CLIENT_ID','workspace-app');monkeypatch.setenv('QBO_CLIENT_SECRET','workspace-secret')
    config=configuration(a['customer_id'])
    assert (config['client_id'],config['client_secret'],config['environment'])==('own-app','own-secret','sandbox')
