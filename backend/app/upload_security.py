"""Local malware scanning. Uploads are blocked when a scan cannot complete."""
import hashlib
import os
from pathlib import Path
import subprocess
from fastapi import HTTPException
from .storage import now
from starlette.responses import JSONResponse

# Allow multipart headers and the manifest in addition to 150 MiB of file content.
MAX_REQUEST_BYTES=152*1024*1024

class UploadBodyLimitMiddleware:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or scope['method']!='POST' or scope['path']!='/api/imports':
            return await self.app(scope,receive,send)
        headers=dict(scope.get('headers',[]))
        try:declared=int(headers.get(b'content-length',b'0'))
        except ValueError:declared=0
        message='Upload is too large. Maximum 30 MB per file and 150 MB total.'
        if declared>MAX_REQUEST_BYTES:
            return await JSONResponse({'detail':message},status_code=413)(scope,receive,send)
        received=0
        async def limited_receive():
            nonlocal received
            event=await receive()
            if event['type']=='http.request':
                received+=len(event.get('body',b''))
                if received>MAX_REQUEST_BYTES:raise HTTPException(413,message)
            return event
        return await self.app(scope,limited_receive,send)

def defender_command():
    platform=Path(os.environ.get('ProgramData',r'C:\ProgramData'))/'Microsoft/Windows Defender/Platform'
    candidates=[platform/'CurrentVersion/MpCmdRun.exe']
    if platform.exists():candidates+=sorted(platform.glob('*/MpCmdRun.exe'),reverse=True)
    candidates.append(Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Windows Defender/MpCmdRun.exe')
    return next((path for path in candidates if path.is_file()),None)

def scan_uploaded_file(path):
    path=Path(path).resolve();command=defender_command()
    if not command:raise HTTPException(503,'Virus checking is unavailable. No files were accepted. Ask your administrator to restore the scanner and try again.')
    try:before=hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:raise HTTPException(422,'This file is no longer available for its security check. It may have been blocked by antivirus. No files were accepted.')
    try:
        result=subprocess.run([str(command),'-Scan','-ScanType','3','-File',str(path),'-DisableRemediation'],
            capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except (OSError,subprocess.TimeoutExpired):
        raise HTTPException(503,'The virus check could not finish. No files were accepted. Please try again or contact your administrator.')
    if result.returncode!=0:
        raise HTTPException(422,'The security scanner did not clear this file. No files were accepted. Check the file with your administrator before trying again.')
    try:unchanged=path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==before
    except OSError:unchanged=False
    if not unchanged:
        raise HTTPException(422,'The file changed during its virus check. No files were accepted. Choose the original file and try again.')
    return {'status':'clean','scanner':'Microsoft Defender','scanned_at':now(),'sha256':before}
