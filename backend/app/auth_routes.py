from fastapi import APIRouter,Request,Response,HTTPException
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select,func
import hashlib
import uuid
from .auth import sign_in,COOKIE,public_user,hash_password,verify_password,current_user
from .database import users,sessions
from .storage import now
from .audit import event

router=APIRouter(prefix='/api/auth')


class Login(BaseModel):
    model_config=ConfigDict(extra='forbid')
    username:str=Field(min_length=1,max_length=80)
    password:str=Field(min_length=1,max_length=200)


class Bootstrap(Login):
    username:str=Field(min_length=3,max_length=80,pattern=r'^[a-zA-Z0-9_.@-]+$')
    display_name:str=Field(min_length=1,max_length=160)
    password:str=Field(min_length=12,max_length=200)


@router.get('/setup-status')
def setup_status(request:Request):
    with request.app.state.storage.connection() as db:
        return {'needs_setup':db.sa.execute(select(func.count()).select_from(users)).scalar_one()==0}


@router.post('/bootstrap',status_code=201)
def bootstrap(request:Request,body:Bootstrap):
    storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        if db.sa.execute(select(func.count()).select_from(users)).scalar_one():raise HTTPException(409,'Initial administrator setup is already complete')
        values={'id':uuid.uuid4().hex,'username':body.username.strip().casefold(),'display_name':body.display_name.strip(),
                'password_hash':hash_password(body.password),'role':'manager','status':'active','version':1,'created':now(),'updated':now()}
        import re
        values['email']=body.username.strip() if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',body.username.strip()) else ''
        db.sa.execute(users.insert().values(**values));event(db,'user.bootstrap','user',values['id'],after=public_user(values))
    return {'message':'Administrator created. Sign in to continue.'}


@router.post('/login')
def login(request:Request,response:Response,body:Login):
    token,user=sign_in(request.app.state.storage,body.username.strip(),body.password)
    request.state.authenticated_user_id=user['id']
    # Intuit returns via a top-level GET. OAuth state is bound to this session.
    response.set_cookie(COOKIE,token,httponly=True,secure=request.url.scheme=='https',samesite='lax',max_age=12*60*60)
    return user


@router.get('/me')
def me(request:Request):return public_user(request.state.user)


@router.get('/session')
def session(request:Request,response:Response):
    response.headers['Cache-Control']='no-store'
    user=current_user(request.app.state.storage,request)
    return {'authenticated':bool(user),'user':public_user(user) if user else None}


class PasswordChange(BaseModel):
    model_config=ConfigDict(extra='forbid')
    current_password:str=Field(min_length=1,max_length=200)
    new_password:str=Field(min_length=12,max_length=200)
    confirm_password:str=Field(min_length=12,max_length=200)


@router.post('/password')
def change_password(request:Request,response:Response,body:PasswordChange):
    if body.new_password!=body.confirm_password:raise HTTPException(422,'New password and confirmation do not match')
    storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        row=db.sa.execute(select(users).where(users.c.id==request.state.user['id']).with_for_update()).mappings().one()
        if not verify_password(body.current_password,row['password_hash']):raise HTTPException(422,'Current password is incorrect')
        if verify_password(body.new_password,row['password_hash']):raise HTTPException(422,'Choose a different password')
        db.sa.execute(users.update().where(users.c.id==row['id']).values(password_hash=hash_password(body.new_password),must_change_password=False,version=row['version']+1,updated=now()))
        db.sa.execute(sessions.update().where(sessions.c.user_id==row['id']).values(revoked=True))
        event(db,'auth.password_changed','user',row['id'],details={'all_sessions_revoked':True})
    response.delete_cookie(COOKIE)
    return {'message':'Password changed. Sign in again with your new password.'}


@router.post('/logout')
def logout(request:Request,response:Response):
    token=request.cookies.get(COOKIE,'')
    with request.app.state.storage.connection() as db:
        db.sa.execute(sessions.update().where(sessions.c.token_hash==hashlib.sha256(token.encode()).hexdigest()).values(revoked=True))
        event(db,'auth.logout','user',request.state.user['id'])
    response.delete_cookie(COOKIE);return {'message':'Signed out'}
