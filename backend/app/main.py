from .transactions import router as transaction_router,decorate_groups
from .notes import router as notes_router
from .import_templates import router as import_template_router
from .qbo_routes import router as qbo_router
from .posting_routes import router as posting_router
from .version import APP_VERSION
from .transfer_desk import router as transfer_desk_router
from .pending_sync import router as pending_router,PendingBoundaryMiddleware
from .company_periods import router as company_period_router
from .bank_activity import router as bank_activity_router
from .bank_exceptions import router as exception_router,flagged_result
from .upload_security import scan_uploaded_file,UploadBodyLimitMiddleware
from .inbox import router as inbox_router
from .help_videos import router as help_video_router
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import date as calendar_date
from typing import Annotated, Literal
import hashlib
import json
import os
import subprocess
import sys
import uuid
import zipfile
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from .storage import Storage, now
from .settings import database_url as configured_database_url
from .logging_config import configure_logging
from .registry import prepare_manifest,validate_batch_active,validate_loaded_accounts
from .admin_routes import router as admin_router
from .auth_routes import router as auth_router
from .preferences import router as preferences_router
from .activity import router as activity_router
from .notification_routes import router as notification_router
from .http_logging import install_http_logging
from .schemas import ImportManifest, RunRequest, ReviewRequest
from .engine.models import InputValidationError
from .engine.downloads import result_workbook
from .services.imports import MAX_FILE_BYTES, MAX_BATCH_BYTES, validate_batch, public_batch, readable_errors
from .services.jobs import enqueue, public_run
from .services.reviews import save_review, ReviewConflict
from .services.results import transaction_groups,count_breakdown,matches_companies,shown_row

PROJECT_ROOT=Path(__file__).resolve().parents[2]


def create_app(data_dir=None,start_worker=True,database_url=None,auth_required=True,enforce_registry=True):
    production=data_dir is None
    selected_url=database_url or (configured_database_url() if production else None)
    storage=Storage(data_dir or os.environ.get('QBO_DATA_DIR',PROJECT_ROOT/'backend/data/service'),selected_url)
    storage.registry_required=enforce_registry

    @asynccontextmanager
    async def lifespan(app):
        if production and not selected_url:
            raise RuntimeError('Configure QBO_DATABASE_URL in backend/.env, then run python -m backend.manage migrate')
        storage.initialize()
        logger=configure_logging(storage.root)
        pending=storage.pending_migration()
        if pending:
            logger.error('database_migration_required '+pending)
            print('WARNING: '+pending,file=sys.stderr)
        worker=None;log=None
        if start_worker:
            log=(storage.root/'worker.log').open('ab')
            flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
            worker=subprocess.Popen([sys.executable,'-m','backend.app.worker',str(storage.root),'--parent-pipe'],cwd=PROJECT_ROOT,
                                    stdin=subprocess.PIPE,stdout=log,stderr=log,creationflags=flags,env={**os.environ,'QBO_WORKER_DATABASE_URL':storage.database_url})
        app.state.storage=storage
        from . import customer_config
        customer_config.STORAGE=storage
        if customer_config.config_path() is not None:
            # Editing the private customer file and restarting applies it.
            # Problems are logged; they never prevent the application starting.
            report=customer_config.sync(storage,actor='startup')
            logger.info('customer_config_sync applied=%s unchanged=%s issues=%s',len(report['applied']),len(report['unchanged']),report['errors'])
        try:yield
        finally:
            if worker and worker.poll() is None:
                worker.terminate()
                try:worker.wait(timeout=10)
                except subprocess.TimeoutExpired:worker.kill();worker.wait()
            if worker and worker.stdin:worker.stdin.close()
            if log:log.close()

    app=FastAPI(title='Transfer Desk',version=APP_VERSION,lifespan=lifespan)
    app.include_router(notes_router)
    app.include_router(transaction_router)
    app.add_middleware(UploadBodyLimitMiddleware)
    app.add_middleware(CORSMiddleware,allow_origins=os.environ.get('QBO_FRONTEND_ORIGINS','http://127.0.0.1:5185,http://localhost:5185').split(','),
                       allow_methods=['GET','POST'],allow_headers=['Content-Type'],allow_credentials=True,expose_headers=['Content-Disposition','X-Request-ID','Retry-After'])
    app.add_middleware(PendingBoundaryMiddleware)
    # Result lists are large, repetitive JSON; compression cuts them about 10x.
    app.add_middleware(GZipMiddleware,minimum_size=2048,compresslevel=5)
    app.include_router(admin_router)
    app.include_router(auth_router)
    app.include_router(preferences_router)
    app.include_router(exception_router)
    app.include_router(company_period_router)
    app.include_router(bank_activity_router)
    app.include_router(import_template_router)
    app.include_router(activity_router)
    app.include_router(transfer_desk_router)
    app.include_router(notification_router)
    app.include_router(inbox_router)
    app.include_router(help_video_router)
    app.include_router(qbo_router)
    app.include_router(posting_router)
    app.include_router(pending_router)
    from fastapi.exceptions import RequestValidationError
    from fastapi.exception_handlers import request_validation_exception_handler
    from fastapi.responses import JSONResponse
    @app.exception_handler(RequestValidationError)
    async def safe_pending_validation(request,exc):
        if request.url.path.startswith(('/api/qbo/pending-observations','/api/auth/','/api/admin/users')):
            return JSONResponse({'detail':[{'loc':list(e['loc']),'msg':e['msg'],'type':e['type']} for e in exc.errors()]},422)
        return await request_validation_exception_handler(request,exc)
    storage.root.mkdir(parents=True,exist_ok=True)
    install_http_logging(app,storage,auth_required,os.environ.get('QBO_FRONTEND_ORIGINS','http://127.0.0.1:5185,http://localhost:5185').split(','),configure_logging(storage.root))

    def batch_or_404(identifier):
        batch=storage.get_import(identifier)
        if not batch:raise HTTPException(404,'Import not found')
        from .pending_sync import enforce_pending_scope
        enforce_pending_scope(batch)
        return batch

    def run_or_404(identifier,completed=False):
        run=storage.get_run(identifier)
        if not run:raise HTTPException(404,'Run not found. It may have been cleared by a test reset. Refresh Transfers before continuing.')
        from .pending_sync import enforce_pending_scope
        enforce_pending_scope(json.loads(run['config']).get('_source_snapshot',{}))
        if completed and run['status']!='completed':raise HTTPException(409,'Matching has not completed')
        return run

    @app.get('/api/health')
    def health(request:Request):
        with storage.connection() as db:db.execute('SELECT 1')
        origin=str(request.base_url).rstrip('/')
        return {'status':'ok','application':'transfer_desk','version':APP_VERSION,'features':['user_lifecycle_v1','bundled_frontend'],
                # Same-origin UI requests are always accepted (see http_logging).
                'frontend_origin_ready':origin in os.environ.get('QBO_FRONTEND_ORIGINS','http://127.0.0.1:5185,http://localhost:5185').split(',') or (PROJECT_ROOT/'frontend/dist/index.html').is_file(),
                'qbo_connected':False,'database':'mysql' if storage.mysql else 'sqlite-test'}

    @app.post('/api/imports')
    async def upload(manifest:Annotated[str,Form()],files:Annotated[list[UploadFile],File()]):
        try:metadata=ImportManifest.model_validate_json(manifest)
        except ValidationError as exc:raise HTTPException(422,{'message':'Check file/company metadata','errors':json.loads(exc.json())})
        registry=prepare_manifest(storage,metadata) if enforce_registry else None
        if len(files)!=len(metadata.files):raise HTTPException(422,'Each file must have one metadata entry, in the same order')
        if sum(file.size or 0 for file in files)>MAX_BATCH_BYTES:raise HTTPException(413,'Maximum 150 MB per batch. Remove some files and try again.')
        identifier=uuid.uuid4().hex;folder=storage.root/'imports'/identifier;folder.mkdir(parents=True)
        batch={'id':identifier,'created':now(),'focus_company':metadata.focus_company,'status':'validating','files':[],'errors':[],'registry_enforced':enforce_registry}
        if registry:batch['registry_snapshot']=registry
        total=0;persisted=False
        try:
            for uploaded,meta in zip(files,metadata.files):
                filename=uploaded.filename or ''
                if not filename or len(filename)>255 or '/' in filename or '\\' in filename or filename.startswith('.'):
                    raise HTTPException(422,'Use ordinary filenames without directory paths')
                suffix=Path(filename).suffix.lower()
                if suffix not in ('.csv','.xlsx','.xls'):raise HTTPException(415,f'Unsupported file type: {filename}; use CSV, XLSX or XLS')
                target=folder/(uuid.uuid4().hex+suffix);size=0;digest=hashlib.sha256()
                with target.open('wb') as handle:
                    while chunk:=await uploaded.read(1024*1024):
                        size+=len(chunk);total+=len(chunk)
                        if size>MAX_FILE_BYTES or total>MAX_BATCH_BYTES:raise HTTPException(413,'Maximum 30 MB per file and 150 MB per batch')
                        handle.write(chunk);digest.update(chunk)
                if not size:raise HTTPException(422,f'{filename} is empty')
                if suffix=='.xlsx':
                    try:
                        with zipfile.ZipFile(target) as archive:
                            if sum(z.file_size for z in archive.infolist())>200*1024*1024:raise HTTPException(413,'Expanded workbook is too large')
                    except zipfile.BadZipFile:raise HTTPException(422,f'{filename} is not a valid XLSX workbook')
                try:security_scan=await run_in_threadpool(scan_uploaded_file,target)
                except HTTPException as exc:raise HTTPException(exc.status_code,f'{filename}: {exc.detail}')
                item={**meta.model_dump(),'security_scan':security_scan,'filename':filename,'path':str(target),'sha256':digest.hexdigest(),'bytes':size}
                if registry:
                    company=next(c for c in registry['companies'] if c['code']==meta.company)
                    item['company_id']=company['id']
                    item['company_version']=company['version']
                    if meta.bank_account_id:
                        account=next(a for a in registry['accounts'] if a['id']==meta.bank_account_id)
                        item['account_version']=account['version']
                if any(f['company']==item['company'] and f['role']==item['role'] and f['account']==item['account'] and f['sha256']==item['sha256'] for f in batch['files']):
                    raise HTTPException(422,f'{filename}: this exact file is already included for this account/company')
                batch['files'].append(item)
            try:
                batch['summary']=await run_in_threadpool(validate_batch,batch,folder/'validation',storage if enforce_registry else None)
                batch['status']='validated'
            except InputValidationError as exc:
                batch['status']='invalid';batch['errors']=readable_errors(exc.errors,batch)
            except Exception as exc:
                batch['status']='invalid';batch['errors']=[{'filename':'','row':0,'field':'file','error':str(exc)}]
            await run_in_threadpool(storage.save_import,batch)
            persisted=True
            return public_batch(batch)
        except HTTPException as exc:
            from .audit import event
            with storage.connection() as db:event(db,'upload.rejected','import',identifier,details={'reason':exc.detail,'status':exc.status_code},outcome='failure')
            raise
        finally:
            for uploaded in files:await uploaded.close()
            if not persisted:
                import shutil
                # Only remove this generated upload directory, within the import root.
                import_root=(storage.root/'imports').resolve();resolved=folder.resolve()
                if resolved.is_relative_to(import_root) and resolved.name==identifier:shutil.rmtree(resolved,ignore_errors=True)

    @app.get('/api/imports/{identifier}')
    def get_import(identifier:str):return public_batch(batch_or_404(identifier))

    @app.post('/api/runs',status_code=202)
    def create_run(request:RunRequest):
        batch=batch_or_404(request.import_id)
        if batch['status']!='validated':raise HTTPException(409,'Correct the import errors before matching')
        try:return public_run(storage,enqueue(storage,request))
        except ValueError as exc:raise HTTPException(409,str(exc))

    @app.get('/api/runs/{identifier}')
    def get_run(identifier:str):return public_run(storage,run_or_404(identifier))

    @app.get('/api/data-state')
    def data_state():
        from .current_data import reset_cutoff
        return {'reset_at':reset_cutoff(storage)}

    @app.get('/api/runs')
    def list_runs(company:str='',customer_id:str='',status:Literal['queued','running','completed','failed']|None=None):
        from sqlalchemy import select
        from .database import runs as run_table
        from .registry import list_registry
        from .current_data import reset_cutoff
        cutoff=reset_cutoff(storage)
        company_lookup={c['code']:c for c in list_registry(storage)['companies']}
        with storage.connection() as db:
            query=select(run_table.c.id,run_table.c.status,run_table.c.created).where(run_table.c.created>=cutoff)
            if status:query=query.where(run_table.c.status==status)
            records=list(db.sa.execute(query.order_by(run_table.c.created.desc())).mappings())
            from .run_facts import run_facts
            items=[]
            for r in records:
                facts=run_facts(storage,db,[r['id']]).get(r['id'])
                if not facts:continue
                focus=facts['focus_company'];co=company_lookup.get(focus,{})
                from .access import current
                if not co and current() is not None:continue
                if company and focus!=company:continue
                if customer_id and co.get('customer_id')!=customer_id:continue
                sources=facts['sources']
                from .pending_sync import enforce_pending_scope
                from .access import batch as require_batch
                try:require_batch(sources);enforce_pending_scope(sources)
                except HTTPException:continue
                items.append({'id':r['id'],'status':r['status'],'created':r['created'],'company':focus,'customer_id':co.get('customer_id'),'file_count':len(sources.get('files',[]))})
                if len(items)>=50:break
        return {'items':items}

    @app.get('/api/runs/{identifier}/transactions')
    def transactions(identifier:str,kind:Literal['Interbank','Intercompany','Unclassified']|None=None,status:Literal['all','matched','suggested','low_review','held','missing','manual']|None=None,
                     query:str='',account:str|None=None,month:str|None=None,page:int=Query(1,ge=1),page_size:int=Query(100,ge=1,le=5000),
                     review_status:Literal['all','ready','approved','posted','existing','partial','held','excluded','missing','suggested','low_review']|None=None,include_rules:bool=False):
        result=flagged_result(storage,storage.result(run_or_404(identifier,True)))
        groups=decorate_groups(storage,transaction_groups(result,kind,None if status in ('held','manual') else status,query,account,month,include_rules=include_rules))
        if status in ('held','manual'):
            from .transfer_desk import view_state
            decisions=storage.reviews(identifier)
            groups=[g for g in groups if view_state({**g,'run_id':identifier},decisions)=='held']
        if review_status:
            from .transfer_desk import view_state
            decisions=storage.reviews(identifier);wanted='matched' if review_status=='ready' else review_status
            def visible(group):
                state=view_state({**group,'run_id':identifier},decisions)
                return state!='excluded' if wanted=='all' else state in ('missing','low_review') if wanted=='low_review' else state==wanted
            groups=[g for g in groups if visible(g)]
        from .registry import list_registry
        co=next((c for c in list_registry(storage)['companies'] if c['code']==result['focus_company']),{})
        return {'items':groups[(page-1)*page_size:page*page_size],'total':len(groups),'page':page,'page_size':page_size,'count_breakdown':count_breakdown(result),
                'focus_company':result['focus_company'],'companies':result['companies'],'source':result['source'],'customer_id':co.get('customer_id')}

    @app.get('/api/runs/{identifier}/transactions/{transaction_id}')
    def transaction(identifier:str,transaction_id:str):
        result=flagged_result(storage,storage.result(run_or_404(identifier,True)))
        match=next((g for g in transaction_groups(result) if g['id']==transaction_id),None)
        if not match:raise HTTPException(404,'Transaction not found')
        
        return match

    @app.get('/api/runs/{identifier}/unclassified')
    def unclassified(identifier:str):
        result=storage.result(run_or_404(identifier,True))
        return {'items':[{**r,'company':result['focus_company']} for r in result['unclassified']]}

    @app.get('/api/runs/{identifier}/reviews')
    def reviews(identifier:str):
        run_or_404(identifier,True)
        with storage.connection() as db:
            history=[json.loads(r['data']) for r in db.execute('SELECT data FROM review_history WHERE run_id=? ORDER BY id',(identifier,))]
        return {'items':storage.reviews(identifier),'history':history}

    @app.post('/api/runs/{identifier}/reviews')
    def review(identifier:str,request:ReviewRequest):
        try:
            return save_review(storage,run_or_404(identifier,True),request)
        except ReviewConflict as exc:raise HTTPException(409,str(exc))
        except ValueError as exc:raise HTTPException(422,str(exc))

    @app.get('/api/runs/{identifier}/export.xlsx')
    def export(identifier:str,kind:Literal['Interbank','Intercompany','Unclassified']|None=None,status:Literal['all','matched','suggested','low_review','held','missing','manual']|None=None,
               query:str='',account:str|None=None,month:str|None=None,decisions_only:bool=False,
               review_status:Literal['all','ready','matched','suggested','low_review','held','missing','manual','approved','posted','existing','partial','excluded']|None=None,
               from_company:str='',to_company:str='',date_from:calendar_date|None=None,date_to:calendar_date|None=None):
        result=flagged_result(storage,storage.result(run_or_404(identifier,True)))
        if date_from and date_to and date_from>date_to:raise HTTPException(422,'Start date must be before end date')
        decisions=storage.reviews(identifier)
        groups=decorate_groups(storage,transaction_groups(result,kind,None if status in ('held','manual') else status,query,account,month))
        if status in ('held','manual'):
            from .transfer_desk import view_state
            groups=[g for g in groups if view_state({**g,'run_id':identifier},decisions)=='held']
        if review_status:
            from .transfer_desk import view_state,review_for_group
            def included(group):
                scoped={**group,'run_id':identifier}
                state=view_state(scoped,decisions)
                if review_status=='approved':return state=='approved'
                if review_status=='manual':return state=='held'
                if review_status=='low_review':return state in ('low_review','missing')
                return state!='excluded' if review_status=='all' else state=='matched' if review_status=='ready' else state==review_status
            groups=[g for g in groups if included(g)]
        rows=[r for g in groups if matches_companies(shown_row(g,decisions),from_company,to_company) and (not date_from or g['source']['date']>=date_from.isoformat()) and (not date_to or g['source']['date']<=date_to.isoformat()) for r in g['options']]
        body=result_workbook(rows,decisions,decisions_only)
        from .audit import event
        with storage.connection() as db:event(db,'excel.exported','run',identifier,details={'rows':len(rows),'decisions_only':decisions_only})
        name='Transfer_Review_Decisions.xlsx' if decisions_only else 'Transfer_Review.xlsx'
        return Response(body,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="{name}"'})

    @app.get('/__qbo_mock__/{asset:path}',include_in_schema=False)
    def mock_banking(asset:str,request:Request):
        if os.environ.get('QBO_PENDING_MOCK_ENABLED','').lower()!='true' or request.client.host not in ('127.0.0.1','::1','testclient'):
            raise HTTPException(404,'Mock Banking page is disabled')
        if asset not in ('','index.html','mock.js','mock.css'):raise HTTPException(404,'Mock asset not found')
        from fastapi.responses import FileResponse
        return FileResponse(PROJECT_ROOT/'extensions/qbo-pending-sync/mock-banking'/(asset or 'index.html'),headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'none'; frame-ancestors 'none'"})

    # The setup launcher builds React first, then serves it from this same origin.
    # Hash-based frontend routes need no API fallback or second Node service.
    frontend_dist=PROJECT_ROOT/'frontend/dist'
    if (frontend_dist/'index.html').is_file():
        from fastapi.staticfiles import StaticFiles
        app.mount('/',StaticFiles(directory=frontend_dist,html=True),name='frontend')
    return app


app=create_app()


# backend app - uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8012
# cd frontend app - npm run dev -- --port 5185 --strictPort
