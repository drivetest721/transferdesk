import re
from datetime import datetime,timedelta,timezone
import hashlib
import hmac
import secrets
import uuid
import json
from fastapi import HTTPException,Request
from sqlalchemy import select
from .database import users,sessions
from .storage import now
from .audit import event,context

COOKIE='qbo_session'


def hash_password(password):
    salt=secrets.token_bytes(16)
    derived=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000)
    return f'pbkdf2_sha256$600000${salt.hex()}${derived.hex()}'


def verify_password(password,stored):
    try:
        algorithm,iterations,salt,digest=stored.split('$')
        actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),int(iterations)).hex()
        return algorithm=='pbkdf2_sha256' and hmac.compare_digest(actual,digest)
    except (ValueError,TypeError):return False


def public_user(user):
    from .team import DEFAULT_TEAM
    return {**{k:user[k] for k in ('id','username','display_name','role','status','version')},
            'email':user.get('email') or (user['username'] if re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',user['username']) else ''),'team':{**DEFAULT_TEAM,**json.loads(user.get('team_details') or '{}')},
            'created':user.get('created'),'updated':user.get('updated'),'must_change_password':bool(user.get('must_change_password',False))}


def current_user(storage,request):
    token=request.cookies.get(COOKIE)
    if not token:return None
    token_hash=hashlib.sha256(token.encode()).hexdigest()
    with storage.connection() as db:
        record=db.sa.execute(select(users).join(sessions,users.c.id==sessions.c.user_id).where(
            sessions.c.token_hash==token_hash,sessions.c.revoked==False,sessions.c.expires>now(),users.c.status=='active')).mappings().first()
    return dict(record) if record else None


def sign_in(storage,username,password):
    with storage.connection(immediate=True) as db:
        # Persistent rate limit: five failures per username within 15 minutes.
        from .database import audit_events
        from sqlalchemy import func
        cutoff=(datetime.now(timezone.utc)-timedelta(minutes=15)).isoformat()
        count=db.sa.execute(select(func.count()).select_from(audit_events).where(audit_events.c.action=='auth.login_failed',
            audit_events.c.entity_id==username.casefold(),audit_events.c.time>=cutoff)).scalar_one()
        if count>=5:raise HTTPException(429,'Too many sign-in attempts. Try again in 15 minutes.')
        row=db.sa.execute(select(users).where(users.c.username==username.casefold())).mappings().first()
        valid=verify_password(password,row['password_hash']) if row else verify_password(password,hash_password('not-a-user'))
        if not row or not valid or row['status']!='active':
            event(db,'auth.login_failed','user',username.casefold(),outcome='failure')
            failure=True
        else:
            failure=False;token=secrets.token_urlsafe(40)
            db.sa.execute(sessions.insert().values(token_hash=hashlib.sha256(token.encode()).hexdigest(),user_id=row['id'],
                created=now(),expires=(datetime.now(timezone.utc)+timedelta(hours=12)).isoformat(),revoked=False))
            actor=context.get();context.set({**actor,'user_id':row['id'],'username':row['username']})
            event(db,'auth.login','user',row['id'])
    if failure:raise HTTPException(401,'Username or password is incorrect')
    return token,public_user(row)


def create_user(storage,username,display_name,password,role='manager',actor='setup',email='',team=None,must_change_password=False):
    if len(password)<12:raise ValueError('Use a password of at least 12 characters')
    if not email and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',username.strip()):email=username.strip()
    values={'id':uuid.uuid4().hex,'username':username.casefold().strip(),'display_name':display_name.strip(),
            'password_hash':hash_password(password),'email':email,'role':role,'status':'active','must_change_password':must_change_password,'version':1,'created':now(),'updated':now()}
    with storage.connection(immediate=True) as db:
        from .team import validate_team,DEFAULT_TEAM
        values['team_details']=validate_team(db,team or DEFAULT_TEAM,role)
        db.sa.execute(users.insert().values(**values))
        event(db,'user.created','user',values['id'],after=public_user(values),details={'created_by':actor})
    return public_user(values)
