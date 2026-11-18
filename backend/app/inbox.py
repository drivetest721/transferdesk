from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter,Request,HTTPException
from sqlalchemy import select,func
from .database import notification_outbox as notices,notification_reads as reads
from .auth import public_user
from .audit import event
from .storage import now
from .database import mention_notifications as mentions,collaboration_notes as notes,users
from html import escape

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

def mention_items(request,identifier=None,archived=None):
    start,end=visible_window()
    conditions=[mentions.c.user_id==request.state.user['id'],mentions.c.created>=start,mentions.c.created<end]
    if identifier:conditions.append(mentions.c.id==identifier.removeprefix('mention-'))
    if archived is not None:conditions.append(mentions.c.archived_at.is_not(None) if archived else mentions.c.archived_at.is_(None))
    with request.app.state.storage.connection() as db:
        rows=db.sa.execute(select(mentions,notes.c.body,notes.c.entity_type,notes.c.entity_id,users.c.display_name).join(notes,notes.c.id==mentions.c.note_id).join(users,users.c.id==notes.c.author_id).where(*conditions)).mappings().all()
    from .access import entity,current
    allowed=[]
    for row in rows:
        try:
            entity(request.app.state.storage,row['entity_type'],row['entity_id'])
            allowed.append(row)
        except HTTPException:continue
    rows=allowed
    return [{'id':'mention-'+r['id'],'subject':r['display_name']+' mentioned you in a note','text_body':r['body']+'\n\n'+r['entity_type']+': '+r['entity_id'],
             'html_body':'<div style="padding:24px;font-family:Arial;line-height:1.6"><h2>'+escape(r['display_name'])+' mentioned you</h2><p style="white-space:pre-wrap">'+escape(r['body'])+'</p><p>'+escape(r['entity_type']+': '+r['entity_id'])+'</p></div>',
             'created':r['created'],'read_at':r['read_at'],'archived_at':r['archived_at'],'context':{'type':r['entity_type'],'id':r['entity_id']}} for r in rows]

@router.get('')
def inbox(request:Request,archived:bool=False):
    with request.app.state.storage.connection() as db:
        rows=db.sa.execute(select(notices.c.id,notices.c.subject,notices.c.text_body,notices.c.created,reads.c.read_at,reads.c.archived_at).outerjoin(reads,join_state(request)).where(
            *visible_conditions(request),reads.c.archived_at.is_not(None) if archived else reads.c.archived_at.is_(None)).order_by(notices.c.created.desc(),notices.c.id.desc())).mappings().all() if recipient(request) else []
    from .access import notification_allowed
    items=sorted([*[dict(row) for row in rows if notification_allowed(request.app.state.storage,row['id'])],*mention_items(request,archived=archived)],key=lambda r:(r['created'],r['id']),reverse=True)
    return {'items':items,'unread':sum(not row['read_at'] for row in items),'archived':archived,'retention':'Current and previous calendar month (Asia/Kolkata)'}

@router.get('/{identifier}')
def notification_detail(identifier:str,request:Request):
    if identifier.startswith('mention-'):
        items=mention_items(request,identifier)
        if not items:raise HTTPException(404,'Notification not found')
        return items[0]
    from .access import notification_allowed
    if not notification_allowed(request.app.state.storage,identifier):raise HTTPException(404,'Notification not found')
    with request.app.state.storage.connection() as db:
        row=db.sa.execute(select(notices.c.id,notices.c.subject,notices.c.html_body,notices.c.text_body,notices.c.created,reads.c.read_at,reads.c.archived_at).outerjoin(reads,join_state(request)).where(*visible_conditions(request,identifier))).mappings().first()
    if not row:raise HTTPException(404,'Notification not found in the current or previous month')
    return dict(row)

def set_state(identifier,request,action):
    storage=request.app.state.storage
    if identifier.startswith('mention-'):
        items=mention_items(request,identifier)
        if not items:raise HTTPException(404,'Notification not found')
        changes={'read_at':now() if action=='read' else None} if action in ('read','unread') else {'archived_at':now() if action=='archive' else None}
        with storage.connection(immediate=True) as db:
            db.sa.execute(mentions.update().where(mentions.c.id==identifier.removeprefix('mention-'),mentions.c.user_id==request.state.user['id']).values(**changes))
            event(db,'notification.'+action,'mention_notification',identifier)
        return {'read':bool(changes.get('read_at',items[0]['read_at'])),'archived':bool(changes.get('archived_at',items[0]['archived_at']))}
    from .access import notification_allowed
    if not notification_allowed(storage,identifier):raise HTTPException(404,'Notification not found')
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
