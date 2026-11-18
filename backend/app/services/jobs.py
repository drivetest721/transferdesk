import json
import uuid
from ..storage import now


def enqueue(storage,request):
    from ..registry import validate_batch_active
    validate_batch_active(storage,storage.get_import(request.import_id))
    from ..company_periods import ensure_period_access
    batch=storage.get_import(request.import_id)
    from .statement_sources import freeze_sources
    batch=freeze_sources(storage,batch)
    permissions=ensure_period_access(storage,[f['company'] for f in batch['files']])
    identifier=uuid.uuid4().hex
    config=request.model_dump(mode='json',exclude={'import_id'})
    from ..audit import context
    config['_requested_by']=context.get().get('user_id')
    config['_source_snapshot']=batch
    with storage.connection(immediate=True) as db:
        db.execute('INSERT INTO runs(id,import_id,status,created,updated,config) VALUES(?,?,?,?,?,?)',
                   (identifier,request.import_id,'queued',now(),now(),json.dumps(config)))
        from ..audit import event
        event(db,'run.queued','run',identifier,details={'import_id':request.import_id,'period_permissions':permissions})
    return storage.get_run(identifier)


def claim(storage):
    with storage.connection(immediate=True) as db:
        suffix=' FOR UPDATE SKIP LOCKED' if storage.mysql else ''
        row=db.execute("SELECT * FROM runs WHERE status='queued' ORDER BY created LIMIT 1"+suffix).fetchone()
        if not row:return None
        db.execute("UPDATE runs SET status='running',updated=?,attempts=attempts+1 WHERE id=?",(now(),row['id']))
        from ..audit import event
        event(db,'run.started','run',row['id'])
        return dict(row)


def recover(storage):
    # Called only after taking the exclusive worker lock.
    with storage.connection(immediate=True) as db:
        db.execute("UPDATE runs SET status='queued',updated=?,error='Restarted after worker interruption' WHERE status='running'",(now(),))


def public_run(storage,run):
    result={k:run[k] for k in ('id','import_id','status','created','updated','error','attempts')}
    if run['status']=='completed':result['summary']=storage.result(run)['summary']
    return result
