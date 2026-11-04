import json
from ..storage import now
from ..audit import context


class ReviewConflict(ValueError):pass


def save_review(storage,run,request):
    from ..bank_exceptions import flagged_result
    result=flagged_result(storage,storage.result(run))
    row=next((r for r in result['rows'] if r['sourceId']==request.transaction_id and r['id']==request.candidate_id),None)
    if not row:raise ValueError('This candidate does not belong to the selected transaction and run')
    if request.decision in ('Reviewed','Candidate rejected') and not row['counterpartId']:
        raise ValueError('No counterpart transaction is available; keep this entry for review instead')
    if request.decision=='Reviewed':
        codes=', '.join(row.get('exceptionCodes',[]))
        if row.get('approvalBlocked'):raise ValueError('Approval blocked by bank exception: '+codes)
        if row.get('managerRequired') and context.get().get('role') not in ('manager','developer'):raise ValueError('A Manager must approve this exception: '+codes)
        if any(r.get('action','require_note') in ('require_note','require_manager') for r in row.get('exceptions',[])) and not request.note.strip():raise ValueError('Explain the bank exception before approving: '+codes)
    period_permissions=[]
    if request.decision=='Reviewed':
        from ..company_periods import ensure_period_access
        period_permissions=ensure_period_access(storage,[row['company'],row.get('otherCompany')],[(row['company'],row['date']),(row.get('otherCompany'),row.get('otherDate'))])
    with storage.connection(immediate=True) as db:
        storage.lock_run(db,run['id'])
        current=db.execute('SELECT version FROM reviews WHERE run_id=? AND source_id=?',(run['id'],row['sourceId'])).fetchone()
        version=current['version'] if current else 0
        if version!=request.expected_version:raise ReviewConflict('This review changed. Refresh it before saving.')
        if request.decision=='Reviewed':
            # Source legs and counterpart legs both participate in the reservation.
            other_reviews=db.execute("SELECT * FROM reviews WHERE run_id=? AND decision='Reviewed' AND source_id<>?",(run['id'],row['sourceId']))
            pair={row['sourceId'],row['counterpartId']}
            for other in other_reviews:
                prior={other['source_id'],other['counterpart_id']}
                if pair & prior and pair!=prior:
                    raise ReviewConflict('This bank entry is already reserved by a different reviewed pair')
            # Algorithmically accepted legs also cannot be reassigned to another pair.
            for accepted in result['rows']:
                if accepted.get('originalMatchStatus',accepted['matchStatus'])=='matched':
                    prior={accepted['sourceId'],accepted['counterpartId']}
                    if pair & prior and pair!=prior:raise ReviewConflict('This bank entry belongs to another identified pair')
        record={'run_id':run['id'],'source_id':row['sourceId'],'candidate_id':row['id'],
                'counterpart_id':row['counterpartId'],'decision':request.decision,'note':request.note,
                'time':now(),'version':version+1}
        from ..database import reviews
        if current:
            db.sa.execute(reviews.update().where(reviews.c.run_id==run['id'],reviews.c.source_id==row['sourceId']).values(**record))
        else:db.sa.execute(reviews.insert().values(**record))
        db.execute('INSERT INTO review_history(run_id,source_id,data,time) VALUES(?,?,?,?)',
                   (run['id'],row['sourceId'],json.dumps({**record,'actor_name':context.get().get('username','Imported review')}),record['time']))
        from ..audit import event
        event(db,'review.saved','review',row['sourceId'],after=record,details={'run_id':run['id'],'transaction':row,'period_permissions':period_permissions})
    return record
