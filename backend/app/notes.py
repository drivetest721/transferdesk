"""Authenticated notes with explicit user-ID mentions and in-app notifications."""
import json
import uuid
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field,ConfigDict
from sqlalchemy import select
from .database import users,collaboration_notes as notes,mention_notifications as notices,companies,accounts,customers,runs,notification_rules
from .storage import now
from .audit import event

router=APIRouter(prefix='/api/notes')

class NoteRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    entity_type:str
    entity_id:str=Field(min_length=1,max_length=100)
    body:str=Field(min_length=1,max_length=5000)
    mention_ids:list[str]=Field(default_factory=list,max_length=50)

def verify(storage,kind,identifier):
    from .access import entity
    entity(storage,kind,identifier)
    tables={'company':companies,'bank_account':accounts,'customer':customers,'user':users,'notification_rule':notification_rules}
    if kind=='transfer':
        run_id,separator,source=identifier.partition(':')
        run=storage.get_run(run_id)
        if not separator or not run or run['status']!='completed':raise HTTPException(404,'Matching result no longer available. Refresh transfers.')
        if not any(row['sourceId']==source for row in storage.result(run)['rows']):raise HTTPException(404,'Transfer not found')
        from .pending_sync import enforce_pending_scope
        enforce_pending_scope(json.loads(run['config']).get('_source_snapshot',{}))
    elif kind in tables:
        with storage.connection() as db:
            if not db.sa.execute(select(tables[kind].c.id).where(tables[kind].c.id==identifier)).first():raise HTTPException(404,'Record not found')
    elif kind=='bank_exception':
        from .preferences import workspace
        if not any(r['code']==identifier for r in workspace(storage,'bank_exceptions',[])['value']):raise HTTPException(404,'Exception not found')
    elif kind!='workspace' or identifier!='settings':raise HTTPException(422,'Unsupported note context')

@router.get('/users')
def available_users(request:Request):
    with request.app.state.storage.connection() as db:
        from .access import shares_customer
        return {'items':[{k:r[k] for k in ('id','display_name','username')} for r in db.sa.execute(select(users).where(users.c.status=='active').order_by(users.c.display_name)).mappings() if shares_customer(r)]}

@router.get('')
def list_notes(request:Request,entity_type:str,entity_id:str):
    storage=request.app.state.storage;verify(storage,entity_type,entity_id)
    from .access import current
    scope=current();conditions=[notes.c.entity_type==entity_type,notes.c.entity_id==entity_id]
    if scope is not None and entity_type=='workspace':conditions.append(notes.c.author_id==scope['user_id'])
    with storage.connection() as db:
        rows=db.sa.execute(select(notes,users.c.display_name.label('author')).join(users,users.c.id==notes.c.author_id).where(*conditions).order_by(notes.c.created)).mappings()
        return {'items':[dict(r) for r in rows]}

@router.post('')
def add_note(payload:NoteRequest,request:Request):
    storage=request.app.state.storage;verify(storage,payload.entity_type,payload.entity_id)
    body=payload.body.strip()
    if not body:raise HTTPException(422,'Write a note before sending.')
    mentions=set(payload.mention_ids);identifier=uuid.uuid4().hex;created=now()
    with storage.connection(immediate=True) as db:
        targets=list(db.sa.execute(select(users).where(users.c.id.in_(mentions),users.c.status=='active')).mappings())
        if len(targets)!=len(mentions):raise HTTPException(422,'A mentioned user is no longer active. Choose the user again.')
        from .access import entity_customers
        required=entity_customers(storage,payload.entity_type,payload.entity_id)
        from .access import shares_customer
        if any(not shares_customer(u) for u in targets):raise HTTPException(422,'A mentioned user is outside your customer access.')
        if any(u['role'] not in ('manager','developer') and not required<=set(json.loads(u.get('team_details') or '{}').get('customer_ids',[])) for u in targets):
            raise HTTPException(422,'A mentioned user is not assigned to this customer. Ask an administrator to assign access first.')
        if any('@'+u['display_name'] not in body for u in targets):raise HTTPException(422,'A selected mention was removed from the note. Choose the user again.')
        db.sa.execute(notes.insert().values(id=identifier,author_id=request.state.user['id'],entity_type=payload.entity_type,entity_id=payload.entity_id,body=body,mention_ids=json.dumps(sorted(mentions)),created=created))
        for target in targets:
            db.sa.execute(notices.insert().values(id=uuid.uuid4().hex,note_id=identifier,user_id=target['id'],created=created))
        event(db,'note.created',payload.entity_type,payload.entity_id,after={'note_id':identifier,'body':body,'mention_ids':sorted(mentions)})
    return {'id':identifier,'body':body,'created':created,'author':request.state.user['display_name'],'notified':len(targets)}
