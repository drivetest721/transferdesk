"""Single bounded worker process, with persistent queue and restart recovery."""
from pathlib import Path
import os
import sys
import time
import traceback
import threading
from .storage import Storage, now
from .services.jobs import claim, recover
from .services.reconciliation import process_run


def work(root,parent_pipe=False):
    if parent_pipe:
        def parent_closed():
            sys.stdin.buffer.read()
            # Abrupt API death must not leave an orphan owning the queue lock.
            # The next worker recovers this run's persisted 'running' state.
            os._exit(0)
        threading.Thread(target=parent_closed,daemon=True).start()
    storage=Storage(root,os.environ.get('QBO_WORKER_DATABASE_URL'));storage.initialize()
    from . import customer_config
    customer_config.STORAGE=storage
    from .logging_config import configure_logging
    logger=configure_logging(storage.root,'worker-events')
    lock=(storage.root/'worker.lock').open('a+b')
    lock.seek(0);lock.write(b'0');lock.flush();lock.seek(0)
    try:
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        lock.close();return
    database_lock=None
    try:
        if storage.mysql:
            from sqlalchemy import text
            import hashlib
            lock_name='transfer_desk_'+hashlib.sha256(str(storage.engine.url.database).encode()).hexdigest()[:24]
            database_lock=storage.engine.connect()
            if database_lock.execute(text('SELECT GET_LOCK(:name,0)'),{'name':lock_name}).scalar_one()!=1:
                return
        recover(storage)
        with storage.connection() as db:
            db.execute("UPDATE notification_outbox SET status='failed',next_attempt=? WHERE status='sending'",(now(),))
        ticks=0;next_token_check=0
        while True:
            ticks+=1
            if time.monotonic()>=next_token_check:
                next_token_check=time.monotonic()+60
                try:
                    from .services.qbo_token_sync import refresh_due
                    result=refresh_due(storage)
                    if result['refreshed'] or result['failed']:logger.info('qbo.token_maintenance refreshed=%s failed=%s',result['refreshed'],result['failed'])
                except Exception:logger.error('qbo.token_maintenance unavailable')
            if database_lock and ticks%40==0:database_lock.exec_driver_sql('SELECT 1')
            run=claim(storage)
            if not run:
                from .notifications import deliver_one
                if not deliver_one(storage):time.sleep(.25)
                continue
            try:
                target=process_run(storage,run)
                with storage.connection() as db:
                    db.execute("UPDATE runs SET status='completed',updated=?,result_path=?,error=NULL WHERE id=?",(now(),str(target),run['id']))
            except Exception as exc:
                import json
                logger.error(json.dumps({'event':'run.failed','run_id':run['id'],'error_type':type(exc).__name__,
                                         'stack':traceback.format_tb(exc.__traceback__)}))
                with storage.connection() as db:
                    message='Matching failed. Check the run log or contact the administrator.'
                    if isinstance(exc,ValueError):message=str(exc)
                    db.execute("UPDATE runs SET status='failed',updated=?,error=? WHERE id=?",(now(),message,run['id']))
                    from .audit import event
                    event(db,'run.failed','run',run['id'],details={'error':message},outcome='failure')
    finally:
        if database_lock:database_lock.close()
        lock.close()


if __name__=='__main__':work(Path(sys.argv[1]),'--parent-pipe' in sys.argv)
