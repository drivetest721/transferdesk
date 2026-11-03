from fastapi import APIRouter,Request,HTTPException
from sqlalchemy import select,func
from .database import notification_outbox as notices,notification_reads as reads
from .auth import public_user
from .audit import event
from .storage import now

router=APIRouter(prefix='/api/notifications')

def recipient(request):return public_user(request.state.user)['email'].lower()

@router.get('')
def inbox(request:Request):
    with request.app.state.storage.connection() as db:
        rows=db.sa.execute(select(notices.c.id,notices.c.subject,notices.c.text_body,notices.c.created,reads.c.read_at).outerjoin(reads,
            (reads.c.notification_id==notices.c.id)&(reads.c.user_id==request.state.user['id'])).where(
            func.lower(notices.c.recipient_key)==recipient(request)).order_by(notices.c.created.desc())).mappings().all() if recipient(request) else []
    return {'items':[dict(row) for row in rows],'unread':sum(not row['read_at'] for row in rows)}

@router.get('/{identifier}')
def notification_detail(identifier:str,request:Request):
    with request.app.state.storage.connection() as db:
        row=db.sa.execute(select(notices.c.id,notices.c.subject,notices.c.html_body,notices.c.text_body,notices.c.created).where(
            notices.c.id==identifier,func.lower(notices.c.recipient_key)==recipient(request))).mappings().first()
    if not row:raise HTTPException(404,'Notification not found')
    return dict(row)

@router.post('/{identifier}/read')
def mark_read(identifier:str,request:Request):
    storage=request.app.state.storage
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        row=db.sa.execute(select(notices.c.id).where(notices.c.id==identifier,func.lower(notices.c.recipient_key)==recipient(request))).first()
        if not row:raise HTTPException(404,'Notification not found')
        condition=(reads.c.user_id==request.state.user['id'])&(reads.c.notification_id==identifier)
        if not db.sa.execute(select(reads).where(condition)).first():
            db.sa.execute(reads.insert().values(user_id=request.state.user['id'],notification_id=identifier,read_at=now()))
            event(db,'notification.read','notification',identifier)
    return {'read':True}
