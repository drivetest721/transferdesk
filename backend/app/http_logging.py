import time
import uuid
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from .audit import context,event
from .auth import current_user
from .database import request_logs
from .storage import now
from .permissions import permitted


def install_http_logging(app,storage,auth_required,allowed_origins,logger):
    public={'/api/health','/api/auth/setup-status','/api/auth/bootstrap','/api/auth/login','/openapi.json','/docs','/docs/oauth2-redirect','/redoc'}

    @app.middleware('http')
    async def requests(request,call_next):
        identifier=uuid.uuid4().hex;started=time.monotonic();user=None
        token=context.set({'request_id':identifier,'ip':request.client.host if request.client else None})
        try:
            origin=request.headers.get('origin')
            if request.method not in ('GET','HEAD','OPTIONS') and origin and origin not in allowed_origins:
                response=JSONResponse({'detail':'Request origin is not allowed'},status_code=403)
            elif auth_required and request.method!='OPTIONS' and request.url.path not in public:
                user=await run_in_threadpool(current_user,storage,request)
                request.state.user=user
                if not user:response=JSONResponse({'detail':'Please sign in'},status_code=401)
                else:
                    context.set({**context.get(),'user_id':user['id'],'username':user['username'],'role':user['role']})
                    if not permitted(user['role'],request.method,request.url.path):
                        response=JSONResponse({'detail':'Your role does not allow this action'},status_code=403)
                    else:response=await call_next(request)
            else:
                request.state.user=None
                response=await call_next(request)
        except Exception:
            logger.error('request.failed',extra={'request_id':identifier})
            response=JSONResponse({'detail':'The request could not be completed. Give the administrator the request reference.','request_id':identifier},status_code=500)
        try:
            with storage.connection() as db:
                route=getattr(request.scope.get('route'),'path',request.url.path)[:200]
                db.sa.execute(request_logs.insert().values(id=identifier,time=now(),method=request.method,route=route,
                    status=response.status_code,duration_ms=round((time.monotonic()-started)*1000),
                    actor_id=user['id'] if user else None,ip_address=request.client.host if request.client else None))
                if response.status_code>=400:
                    event(db,'request.failed' if response.status_code>=500 else 'request.denied','request',identifier,
                          outcome='failure',details={'route':route,'status':response.status_code,'resource':request.path_params})
        except Exception:logger.error('request_log.unavailable',extra={'request_id':identifier})
        response.headers['X-Request-ID']=identifier
        context.reset(token)
        return response
