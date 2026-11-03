import json
import subprocess
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from backend.app.database import uploaded_files
from backend.app.upload_security import scan_uploaded_file
from backend.tests.test_api import client

@pytest.mark.parametrize('code',[2,1,-1])
def test_scanner_blocks_non_clean_results(tmp_path,monkeypatch,code):
    path=tmp_path/'sample.csv';path.write_text('Date,Amount\n2026-06-10,100\n')
    monkeypatch.setattr('backend.app.upload_security.defender_command',lambda:tmp_path/'scanner.exe')
    monkeypatch.setattr('backend.app.upload_security.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=code))
    with pytest.raises(HTTPException):scan_uploaded_file(path)

def test_scanner_requires_completion_and_preserves_file(tmp_path,monkeypatch):
    path=tmp_path/'sample.csv';path.write_text('sample')
    monkeypatch.setattr('backend.app.upload_security.defender_command',lambda:tmp_path/'scanner.exe')
    def timeout(*a,**k):raise subprocess.TimeoutExpired('scanner',120)
    monkeypatch.setattr('backend.app.upload_security.subprocess.run',timeout)
    with pytest.raises(HTTPException) as exc:scan_uploaded_file(path)
    assert exc.value.status_code==503
    monkeypatch.setattr('backend.app.upload_security.subprocess.run',lambda *a,**k:SimpleNamespace(returncode=0))
    assert scan_uploaded_file(path)['status']=='clean'
    def modified(*a,**k):path.write_text('changed');return SimpleNamespace(returncode=0)
    monkeypatch.setattr('backend.app.upload_security.subprocess.run',modified)
    with pytest.raises(HTTPException):scan_uploaded_file(path)

def test_rejected_upload_is_not_parsed_or_saved_and_temp_files_are_removed(client,monkeypatch):
    def blocked(path):raise HTTPException(422,'Security scan blocked this file')
    monkeypatch.setattr('backend.app.main.scan_uploaded_file',blocked)
    def parser(*a,**k):pytest.fail('Blocked file must not reach the parser')
    monkeypatch.setattr('backend.app.main.validate_batch',parser)
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','account':'5354'}]}
    response=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv','Date,Amount\n2026-06-10,100\n'))])
    assert response.status_code==422
    with client.app.state.storage.connection() as db:assert not db.sa.execute(select(uploaded_files)).first()
    assert not list((client.app.state.storage.root/'imports').glob('*'))

def test_missing_scanner_blocks_upload(tmp_path,monkeypatch):
    monkeypatch.setattr('backend.app.upload_security.defender_command',lambda:None)
    with pytest.raises(HTTPException) as exc:scan_uploaded_file(tmp_path/'file.csv')
    assert exc.value.status_code==503

def test_server_enforces_file_and_batch_size_before_scanning(client,monkeypatch):
    def scanner(path):pytest.fail('Oversized files must not reach the scanner')
    monkeypatch.setattr('backend.app.main.scan_uploaded_file',scanner)
    manifest={'focus_company':'NGASW','files':[{'company':'NGASW','role':'raw','account':'5354'}]}
    monkeypatch.setattr('backend.app.main.MAX_FILE_BYTES',10)
    result=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv',b'x'*11))])
    assert result.status_code==413
    monkeypatch.setattr('backend.app.main.MAX_BATCH_BYTES',10)
    result=client.post('/api/imports',data={'manifest':json.dumps(manifest)},files=[('files',('source.csv',b'x'*11))])
    assert result.status_code==413


def test_oversized_http_body_is_rejected_before_multipart_parsing(client,monkeypatch):
    monkeypatch.setattr('backend.app.upload_security.MAX_REQUEST_BYTES',32)
    response=client.post('/api/imports',content=b'x'*33,headers={'Content-Type':'multipart/form-data; boundary=example'})
    assert response.status_code==413
    response=client.post('/api/imports',content=iter([b'--example\r\n',b'x'*33]),headers={'Content-Type':'multipart/form-data; boundary=example'})
    assert response.status_code==413
