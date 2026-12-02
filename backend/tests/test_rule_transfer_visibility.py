from backend.tests.test_admin import admin
from backend.tests.test_pending_sync import setup,payload,ingest
from backend.tests.test_pending_retention import process,capture_again


def test_rule_rows_never_enter_transfers_and_changed_capture_hides_stale_results(admin):
    a,_,_,_=setup(admin)
    body=payload(a)
    def capture(total,ruled):
        body['rows']=[{**body['rows'][0],'source_pending_id':'row-'+str(i),'amount':str(i+1),
            'orig_description':'Bank movement','rule_id':'qbo-rule' if i<ruled else ''} for i in range(total)]
        body.update(observed_item_count=total,declared_total=total)
        response=ingest(admin,capture_again(body));assert response.status_code==200,response.text
    capture(464,153)
    first=process(admin,a)
    params={'customer_id':a['customer_id'],'company':a['code']}
    initial=admin.get('/api/transfers',params=params).json()
    assert initial['total']==311 and initial['count_breakdown']['checked']==311
    capture(534,350)
    # Current source total is 184 without rules; the old 311 must not appear as
    # the current processing result while a new run has not yet been completed.
    waiting=admin.get('/api/transfers',params=params).json()
    assert waiting['total']==0 and waiting['count_breakdown']['checked']==0
    assert waiting['count_breakdown']['awaiting_processing']==184
    second=process(admin,a)
    assert second!=first
    current=admin.get('/api/transfers',params=params).json()
    assert current['total']==184 and current['count_breakdown']['checked']==184
    assert current['count_breakdown']['awaiting_processing']==0
    assert not any(g['source'].get('rulesApplied') for g in current['items'])
    assert admin.get('/api/transfers',params={**params,'entry_basis':'sources','include_rules':'true'}).json()['total']==534
    assert admin.get('/api/runs/'+second+'/transactions').json()['total']==184
    # Dashboard/audit snapshots explicitly retain all received source entries.
    assert admin.get('/api/runs/'+second+'/transactions?include_rules=true').json()['total']==534
    from io import BytesIO
    import openpyxl
    response=admin.get('/api/transfers/export.xlsx',params=params)
    assert response.status_code==200
    workbook=openpyxl.load_workbook(BytesIO(response.content))
    assert all('Rules applied' not in str(cell.value) for sheet in workbook for row in sheet for cell in row)
