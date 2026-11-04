from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter,Request,HTTPException
from sqlalchemy import select,func
from .database import notification_outbox as notices,notification_reads as reads
from .auth import public_user
from .audit import event
from .storage import now

router=APIRouter(prefix='/api/notifications')
def recipient(request):return public_user(request.state.user)['email'].lower()

def visible_window(at=None):
    local=(at or datetime.now(timezone.utc)).astimezone(ZoneInfo('Asia/Kolkata'))
    first=local.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    previous=(first-timedelta(days=1)).replace(day=1)
    following=(first+timedelta(days=32)).replace(day=1)
    return previous.astimezone(timezone.utc).isoformat(),following.astimezone(timezone.utc).isoformat()

def visible_conditions(request,identifier=None):
    start,end=visible_window()
    return [func.lower(notices.c.recipient_key)==recipient(request),notices.c.created>=start,notices.c.created<end,*([notices.c.id==identifier] if identifier else [])]

def join_state(request):return (reads.c.notification_id==notices.c.id)&(reads.c.user_id==request.state.user['id'])

@router.get('')
def inbox(request:Request,archived:bool=False):
    with request.app.state.storage.connection() as db:
        rows=db.sa.execute(select(notices.c.id,notices.c.subject,notices.c.text_body,notices.c.created,reads.c.read_at,reads.c.archived_at).outerjoin(reads,join_state(request)).where(
            *visible_conditions(request),reads.c.archived_at.is_not(None) if archived else reads.c.archived_at.is_(None)).order_by(notices.c.created.desc(),notices.c.id.desc())).mappings().all() if recipient(request) else []
    return {'items':[dict(row) for row in rows],'unread':sum(not row['read_at'] for row in rows),'archived':archived,'retention':'Current and previous calendar month (Asia/Kolkata)'}

@router.get('/{identifier}')
def notification_detail(identifier:str,request:Request):
    with request.app.state.storage.connection() as db:
        row=db.sa.execute(select(notices.c.id,notices.c.subject,notices.c.html_body,notices.c.text_body,notices.c.created,reads.c.read_at,reads.c.archived_at).outerjoin(reads,join_state(request)).where(*visible_conditions(request,identifier))).mappings().first()
    if not row:raise HTTPException(404,'Notification not found in the current or previous month')
    return dict(row)

def set_state(identifier,request,action):
    storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        if not db.sa.execute(select(notices.c.id).where(*visible_conditions(request,identifier))).first():raise HTTPException(404,'Notification not found in the current or previous month')
        condition=(reads.c.user_id==request.state.user['id'])&(reads.c.notification_id==identifier)
        existing=db.sa.execute(select(reads).where(condition)).mappings().first()
        changes={'read_at':now() if action=='read' else ''} if action in ('read','unread') else {'archived_at':now() if action=='archive' else None}
        if existing:db.sa.execute(reads.update().where(condition).values(**changes))
        else:db.sa.execute(reads.insert().values(user_id=request.state.user['id'],notification_id=identifier,**{'read_at':'',**changes}))
        changed=not existing or (bool(existing['read_at'])!=(action=='read') if action in ('read','unread') else bool(existing['archived_at'])!=(action=='archive'))
        if changed:event(db,'notification.'+action,'notification',identifier)
    return {'read':action=='read' if action in ('read','unread') else bool(existing and existing['read_at']),'archived':action=='archive' if action in ('archive','unarchive') else bool(existing and existing['archived_at'])}

@router.post('/{identifier}/read')
def mark_read(identifier:str,request:Request):return set_state(identifier,request,'read')
@router.post('/{identifier}/unread')
def mark_unread(identifier:str,request:Request):return set_state(identifier,request,'unread')
@router.post('/{identifier}/archive')
def archive(identifier:str,request:Request):return set_state(identifier,request,'archive')
@router.post('/{identifier}/unarchive')
def unarchive(identifier:str,request:Request):return set_state(identifier,request,'unarchive')
