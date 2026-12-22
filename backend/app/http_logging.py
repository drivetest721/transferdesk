import time
import uuid
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from .audit import context,event
from .auth import current_user
from .database import request_logs
from .storage import now
from .permissions import permitted
from fastapi import HTTPException
from sqlalchemy.exc import DBAPIError,TimeoutError as PoolTimeout


def outdated_schema(error):
    # MySQL 1054 unknown column, 1146 missing table: code deployed before migration.
    return isinstance(error,DBAPIError) and bool(getattr(error.orig,'args',None)) and error.orig.args[0] in (1054,1146)


def install_http_logging(app,storage,auth_required,allowed_origins,logger):
    public={'/api/health','/api/auth/setup-status','/api/auth/bootstrap','/api/auth/login','/openapi.json','/docs','/docs/oauth2-redirect','/redoc'}
    public.add('/api/qbo/pending-observations/exchange')
    public.add('/api/auth/session')

    @app.middleware('http')
    async def requests(request,call_next):
        if not request.url.path.startswith('/api/'):
            return await call_next(request)
        # The OAuth authorization code must not reach Uvicorn's URL access log.
        if request.url.path=='/api/qbo/callback':
            request.state.qbo_callback_params=dict(request.query_params)
            request.scope['query_string']=b''
        identifier=uuid.uuid4().hex;started=time.monotonic();user=None
        token=context.set({'request_id':identifier,'ip':request.client.host if request.client else None})
        try:
            origin=request.headers.get('origin')
            from .pending_sync import PREFIX,origins,bridge_user
            bridge_origin=request.url.path.startswith(PREFIX) and origin in origins()
            # The built UI served by this backend on a LAN IP is same-origin: a
            # cross-site page cannot forge the Origin header to equal our host.
            same_origin=origin==str(request.base_url).rstrip('/')
            if request.method not in ('GET','HEAD','OPTIONS') and origin and origin not in allowed_origins and not bridge_origin and not same_origin:
                response=JSONResponse({'detail':'Request origin is not allowed'},status_code=403)
            elif auth_required and request.method!='OPTIONS' and request.url.path not in public:
                user=await run_in_threadpool(bridge_user if request.headers.get('authorization','').startswith('Bearer ') and request.url.path.startswith(PREFIX) else current_user,storage,request)
                request.state.user=user
                if not user:
                    if request.url.path=='/api/qbo/callback':
                        from .qbo_routes import callback_page
                        response=callback_page('Your application session is missing or expired on this callback hostname. Open the application, sign in again, and start Connect QuickBooks there. Do not open the callback URL directly. Use the same hostname for the API and callback (localhost and 127.0.0.1 have separate cookies).',status_code=401)
                    else:response=JSONResponse({'detail':'Please sign in'},status_code=401)
                else:
                    context.set({**context.get(),'user_id':user['id'],'username':user['username'],'role':user['role']})
                    from .access import build
                    context.set({**context.get(),'customer_scope':await run_in_threadpool(build,storage,user)})
                    from .pending_sync import authorized_ids
                    context.set({**context.get(),'pending_company_scope':authorized_ids(user)})
                    if user.get('must_change_password') and request.url.path not in ('/api/auth/me','/api/auth/logout','/api/auth/password'):
                        response=JSONResponse({'detail':'Change your temporary password before continuing.','code':'password_change_required'},status_code=403)
                    elif not permitted(user['role'],request.method,request.url.path):
                        response=JSONResponse({'detail':'Your role does not allow this action'},status_code=403)
                    else:response=await call_next(request)
            else:
                request.state.user=None
                response=await call_next(request)
        except HTTPException as exc:
            response=JSONResponse({'detail':exc.detail},status_code=exc.status_code)
        except Exception as error:
            import traceback
            from pathlib import Path
            logger.error('request.failed',extra={'request_id':identifier,'error_type':type(error).__name__,
                         'error_frames':[{'file':Path(frame.filename).name,'function':frame.name,'line':frame.lineno} for frame in traceback.extract_tb(error.__traceback__)]})
            if isinstance(error,PoolTimeout):response=JSONResponse({'detail':'The server is busy. Please try again in a moment.','request_id':identifier},status_code=503,headers={'Retry-After':'2'})
            elif outdated_schema(error):response=JSONResponse({'detail':'The database needs an update. Ask the administrator to run: python -m backend.manage migrate','request_id':identifier},status_code=503)
            else:response=JSONResponse({'detail':'The request could not be completed. Give the administrator the request reference.','request_id':identifier},status_code=500)
        def record():
            with storage.connection() as db:
                route=getattr(request.scope.get('route'),'path',request.url.path)[:200]
                db.sa.execute(request_logs.insert().values(id=identifier,time=now(),method=request.method,route=route,
                    status=response.status_code,duration_ms=round((time.monotonic()-started)*1000),
                    actor_id=user['id'] if user else getattr(request.state,'authenticated_user_id',None),ip_address=request.client.host if request.client else None))
                if response.status_code>=400:
                    event(db,'request.failed' if response.status_code>=500 else 'request.denied','request',identifier,
                          outcome='failure',details={'route':route,'status':response.status_code,'resource':request.path_params})
        # Never wait for a database connection on the event loop: that would
        # freeze every other request, including the ones holding connections.
        try:await run_in_threadpool(record)
        except Exception:logger.error('request_log.unavailable',extra={'request_id':identifier})
        response.headers['X-Request-ID']=identifier
        # Routes may opt into private caching (help videos); everything else is no-store.
        response.headers.setdefault('Cache-Control','no-store')
        response.headers['X-Content-Type-Options']='nosniff'
        context.reset(token)
        return response
