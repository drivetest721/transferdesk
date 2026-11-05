import csv
import json
from io import BytesIO,StringIO
import pytest
import openpyxl
from backend.tests.test_admin import admin,company,account

@pytest.mark.parametrize('extension',['csv','xlsx'])
def test_raw_templates_round_trip_with_leading_zero_account_and_file_details(admin,extension):
    co=company(admin);bank=account(admin,co,'0143')
    template=admin.get('/api/import-template.'+extension,params={'bank_account_id':bank['id']})
    assert template.status_code==200 and 'attachment' in template.headers['content-disposition']
    if extension=='csv':
        rows=list(csv.reader(StringIO(template.content.decode('utf-8-sig'))))
        assert rows[0]==['Date','Account','Description','Amount','Currency']
        assert rows[1][1]=='0143'
    else:
        book=openpyxl.load_workbook(BytesIO(template.content))
        assert book.sheetnames==['Raw transactions']
        assert book.active['B2'].value=='0143' and book.active['B2'].number_format=='@'
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id'],'role':'raw'}]}
    uploaded=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('raw.'+extension,template.content))])
    assert uploaded.status_code==200,uploaded.text
    data=uploaded.json();assert data['status']=='validated',data
    details=data['files'][0]
    assert details['row_count']==2 and details['extension']=='.'+extension
    assert details['bytes']==len(template.content)
    assert details['first_date']=='2026-06-10' and details['last_date']=='2026-06-11'
    assert details['security_scan']['status']=='clean'
    assert 'path' not in details

def test_duplicate_bank_files_and_reference_uploads_rejected_before_scanning(admin,monkeypatch):
    co=company(admin);bank=account(admin,co)
    def scan(_):pytest.fail('Invalid upload metadata must be rejected before scanning')
    monkeypatch.setattr('backend.app.main.scan_uploaded_file',scan)
    item={'company':co['code'],'bank_account_id':bank['id'],'role':'raw'}
    data='Date,Description,Amount\n2026-06-10,Transfer,100\n'
    manifest={'focus_company':co['code'],'files':[item,item]}
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('one.csv',data)),('files',('two.csv',data))])
    assert response.status_code==422 and 'one file per bank' in response.text
    for role in ('categorized','coa'):
        response=admin.post('/api/imports',data={'manifest':json.dumps({'focus_company':co['code'],'files':[{**item,'role':role}]})},files=[('files',('reference.csv',data))])
        assert response.status_code==422

def test_selected_bank_must_agree_with_source_account_column(admin):
    co=company(admin);bank=account(admin,co,'0143')
    manifest={'focus_company':co['code'],'files':[{'company':co['code'],'bank_account_id':bank['id'],'role':'raw'}]}
    response=admin.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('wrong-bank.csv','Date,Account,Description,Amount\n2026-06-10,5354,Transfer to xxx0143,-100\n'))])
    assert response.status_code==200,response.text
    data=response.json();assert data['status']=='invalid'
    assert any(error['field']=='account' and 'selected registered bank' in error['error'] for error in data['errors'])
