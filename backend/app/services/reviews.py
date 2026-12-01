import json
from ..storage import now
from ..audit import context


class ReviewConflict(ValueError):pass


def save_review(storage,run,request):
    from ..bank_exceptions import flagged_result
    result=flagged_result(storage,storage.result(run))
    row=next((r for r in result['rows'] if r['sourceId']==request.transaction_id and r['id']==request.candidate_id),None)
    if not row:raise ValueError('This candidate does not belong to the selected transaction and run')
    if row.get('rulesApplied'):raise ValueError('Rule-applied transactions bypass transfer matching and review.')
    if row.get('qboPosting',{}).get('status') in ('posted','linked','partial','uncertain','executing'):
        raise ReviewConflict('Accounting operations already started for this bank entry. Use posting receipts/recovery and add a separate note instead of replacing its approval.')
    if row.get('groupReconciliation'):
        if request.entry_descriptions:raise ValueError('A balanced group has no invented individual accounting lines to edit')
        return save_group_review(storage, run, request, result, row)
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
        prior=db.execute('SELECT data FROM review_history WHERE run_id=? AND source_id=? ORDER BY id DESC LIMIT 1',(run['id'],row['sourceId'])).fetchone()
        prior=json.loads(prior['data']) if prior else {}
        from .entry_descriptions import prepared_descriptions
        previous=prior.get('entry_descriptions') if prior.get('candidate_id')==row['id'] else None
        descriptions=prepared_descriptions(row,request.entry_descriptions,previous)
        descriptions_edited=descriptions!=prepared_descriptions(row)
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
                if accepted.get('groupReconciliation') and pair & set(accepted['groupReconciliation']['memberIds']):
                    raise ReviewConflict('This bank entry belongs to an identified balanced group')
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
                   (run['id'],row['sourceId'],json.dumps({**record,'entry_descriptions':descriptions,'entry_descriptions_edited':descriptions_edited,'actor_name':context.get().get('username','Imported review')}),record['time']))
        from ..audit import event
        event(db,'review.saved','review',row['sourceId'],after={**record,'entry_descriptions':descriptions,'entry_descriptions_edited':descriptions_edited},details={'run_id':run['id'],'transaction':row,'entry_descriptions':descriptions,'period_permissions':period_permissions})
    return {**record,'entry_descriptions':descriptions,'entry_descriptions_edited':descriptions_edited}


def save_group_review(storage, run, request, result, row):
    """Review a whole balanced group atomically; never fabricate pair IDs."""
    group = row['groupReconciliation']
    members = set(group['memberIds'])
    focus_rows = [r for r in result['rows'] if r.get('groupReconciliation', {}).get('id') == group['id']]
    if request.decision == 'Candidate rejected':
        raise ValueError('This is a balanced group, not an individual pairing. Hold the group or mark it as not a transfer.')
    permissions = []
    if request.decision == 'Reviewed':
        if any(r.get('approvalBlocked') for r in focus_rows):
            raise ValueError('Approval blocked by a bank exception in this group')
        if any(r.get('managerRequired') for r in focus_rows) and context.get().get('role') not in ('manager', 'developer'):
            raise ValueError('A Manager must approve this group exception')
        if any(e.get('action', 'require_note') in ('require_note', 'require_manager') for r in focus_rows for e in r.get('exceptions', [])) and not request.note.strip():
            raise ValueError('Explain the bank exception before approving this group')
        from ..company_periods import ensure_period_access
        legs = group['outgoing'] + group['incoming']
        permissions = ensure_period_access(storage, [t['company'] for t in legs], [(t['company'], t['date']) for t in legs])
    from ..database import reviews
    from ..audit import event
    records = []
    with storage.connection(immediate=True) as db:
        storage.lock_run(db, run['id'])
        current = {r['source_id']: r for r in db.execute('SELECT * FROM reviews WHERE run_id=?', (run['id'],))}
        if any(current.get(r['sourceId'], {}).get('version', 0) != request.expected_version for r in focus_rows):
            raise ReviewConflict('A group member review changed. Refresh the group before saving.')
        if request.decision == 'Reviewed':
            for prior in current.values():
                if prior['decision'] == 'Reviewed' and prior['source_id'] not in members and ({prior['source_id'], prior['counterpart_id']} & members):
                    raise ReviewConflict('A group bank entry is reserved by another approved pair')
            for accepted in result['rows']:
                if accepted.get('originalMatchStatus', accepted['matchStatus']) == 'matched' and {accepted['sourceId'], accepted['counterpartId']} & members:
                    raise ReviewConflict('A group bank entry is reserved by an identified pair')
        for member in focus_rows:
            record = {'run_id': run['id'], 'source_id': member['sourceId'], 'candidate_id': member['id'],
                      'counterpart_id': None, 'decision': request.decision, 'note': request.note,
                      'time': now(), 'version': request.expected_version + 1}
            if member['sourceId'] in current:
                db.sa.execute(reviews.update().where(reviews.c.run_id == run['id'], reviews.c.source_id == member['sourceId']).values(**record))
            else:
                db.sa.execute(reviews.insert().values(**record))
            detail = {**record, 'group_id': group['id'], 'member_ids': group['memberIds'], 'actor_name': context.get().get('username', 'Imported review')}
            db.execute('INSERT INTO review_history(run_id,source_id,data,time) VALUES(?,?,?,?)', (run['id'], member['sourceId'], json.dumps(detail), record['time']))
            event(db, 'review.saved', 'review', member['sourceId'], after=record,
                  details={'run_id': run['id'], 'group_id': group['id'], 'member_ids': group['memberIds'], 'transaction': member, 'period_permissions': permissions})
            records.append(record)
    selected = next(r for r in records if r['source_id'] == row['sourceId'])
    return {**selected, 'group_records': records}
