"""Screens must stay fast, complete and available while several tabs are open."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from sqlalchemy import event as sa_event
from sqlalchemy.exc import ProgrammingError
from backend.app import pending_sync
from backend.app.pending_sync import PREFIX
from backend.app.services.results import matches_account,search_text
from backend.tests.test_admin import admin,company,account
from backend.tests.test_pending_sync import setup,payload,ingest,extension_origin


def processed(admin):
    a,b,_,_=setup(admin)
    for co,realm,amount,suffix in [(a,'realm-a','-15000.00','0143'),(b,'realm-b','15000.00','5354')]:
        assert ingest(admin,payload(co,realm,amount=amount,suffix=suffix)).status_code==200
    run_id=admin.post(PREFIX+'/match',json={'company_id':a['id']}).json()['run_id']
    from backend.app.services.jobs import claim
    from backend.app.services.reconciliation import process_run
    storage=admin.app.state.storage;process_run(storage,claim(storage))
    return a,b,run_id


def test_status_holds_one_connection_at_a_time(admin):
    """Nested connections deadlock the pool as soon as enough tabs poll together."""
    a,_,_=processed(admin);engine=admin.app.state.storage.engine;held=[0,0]
    def out(*_):held[0]+=1;held[1]=max(held)
    def back(*_):held[0]-=1
    sa_event.listen(engine,'checkout',out);sa_event.listen(engine,'checkin',back)
    try:
        for path in (PREFIX+'/status','/api/transfers?customer_id='+a['customer_id'],'/api/transactions?customer_id='+a['customer_id'],'/api/runs'):
            held[:]=[0,0];assert admin.get(path).status_code==200;assert held[1]==1,path
    finally:sa_event.remove(engine,'checkout',out);sa_event.remove(engine,'checkin',back)
    with ThreadPoolExecutor(30) as pool:assert set(pool.map(lambda _:admin.get(PREFIX+'/status').status_code,range(60)))=={200}


def test_processed_results_stay_visible_after_24_hours(admin,monkeypatch):
    a,_,run_id=processed(admin);real=pending_sync.utc
    monkeypatch.setattr(pending_sync,'utc',lambda:real()+timedelta(days=3))
    status=admin.get(PREFIX+'/status').json()
    assert all(i['stale'] for i in status['items'])
    assert status['processing_states'][a['id']]=={'status':'completed','run_id':run_id}
    assert admin.get('/api/transfers',params={'customer_id':a['customer_id'],'company':a['code']}).json()['total']==1


def test_status_filters_keep_the_customer_wide_matching_state(admin):
    a,b,run_id=processed(admin)
    one=admin.get(PREFIX+'/status',params={'company_id':a['id'],'include_rows':False}).json()
    assert [i['company_id'] for i in one['items']]==[a['id']] and one['items'][0]['rows']==[]
    assert one['processing_states']=={a['id']:{'status':'completed','run_id':run_id}}
    assert len(admin.get(PREFIX+'/status',params={'customer_id':a['customer_id']}).json()['items'])==2
    assert admin.get(PREFIX+'/status',params={'customer_id':'f'*32}).json()['items']==[]


def test_saved_run_payloads_are_read_only_once(admin):
    processed(admin);storage=admin.app.state.storage;admin.get(PREFIX+'/status');admin.get('/api/runs');seen=[]
    def record(conn,cursor,statement,*_):seen.append(statement)
    sa_event.listen(storage.engine,'before_cursor_execute',record)
    try:assert admin.get(PREFIX+'/status?include_rows=false').status_code==200;assert admin.get('/api/runs').status_code==200
    finally:sa_event.remove(storage.engine,'before_cursor_execute',record)
    assert not [s for s in seen if 'runs.config' in s or 'SELECT pending_observation_batches.data' in s]


def test_outdated_schema_explains_the_fix_instead_of_a_bare_500(admin,monkeypatch):
    def broken(*_,**__):raise ProgrammingError('SELECT',{},Exception(1054,"Unknown column 'captured_at'"))
    monkeypatch.setattr(pending_sync,'capture_status',broken)
    response=admin.get(PREFIX+'/status')
    assert response.status_code==503 and 'manage migrate' in response.json()['detail'] and 'captured_at' not in response.text


def test_filters_match_displayed_values_and_separate_shared_suffixes(admin):
    row={'company':'A','account':'1001','amount':-1500.5,'description':'Wire'}
    assert matches_account(row,'1001') and matches_account(row,'A|1001') and not matches_account(row,'B|1001')
    assert all(q in search_text(row) for q in ('-1500.5','-1,500.50','wire','1001'))
    a,_,_=processed(admin)
    for query in ('15000','15,000.00','06/10/2026','2026-06-10'):
        assert admin.get('/api/transactions',params={'customer_id':a['customer_id'],'query':query}).json()['total']>=1,query
    assert admin.get('/api/transactions',params={'customer_id':a['customer_id'],'column':'amount','value':'15,000'}).json()['total']>=1
