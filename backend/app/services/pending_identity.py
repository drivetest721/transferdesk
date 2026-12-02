"""Stable pending identities and conservative reuse of saved accountant reviews."""
import hashlib
import json
from sqlalchemy import select
from ..database import observations,runs,reviews,review_history,posting_aliases
from ..storage import now
from ..audit import event


def key(row):
    return (row.get('realm_id'),row.get('qbo_bank_account_id'),row.get('source_pending_id'))


def bind(storage,engine,batch):
    files={f['path']:f for f in batch['files']}
    by_key={}
    for transaction in engine.transactions:
        file=files.get(transaction['file']);index=transaction['source_row']-2
        if not file or not 0<=index<len(file.get('pending_rows',[])):raise ValueError('Pending transaction lost its source identity.')
        transaction['pending_observation']=file['pending_rows'][index]
        by_key[key(transaction['pending_observation'])]=transaction
    # Adopt existing IDs, including pre-upgrade file-based IDs. Posting aliases
    # take priority so verified/in-flight accounting remains reserved.
    existing={};priority={}
    with storage.connection() as db:
        aliased=set(db.sa.execute(select(posting_aliases.c.source_id)).scalars())
        records=db.sa.execute(select(observations.c.data).join(runs,runs.c.id==observations.c.run_id)
            .where(runs.c.source_system!='FILE_UPLOAD').order_by(runs.c.created)).scalars()
        for raw in records:
            old=json.loads(raw);pending=old.get('pending_observation')
            if not pending or key(pending) not in by_key:continue
            identity=key(pending);rank=int(old['id'] in aliased)
            if identity not in existing or rank>priority[identity]:existing[identity]=old['id'];priority[identity]=rank
    from ..pending_rules import rule_applied
    for identity,transaction in by_key.items():
        transaction['id']=existing.get(identity) or hashlib.sha256(json.dumps(['pending',*identity]).encode()).hexdigest()[:20]
        transaction['rules_applied']=rule_applied(transaction['pending_observation'])
    engine.by_id={t['id']:t for t in engine.transactions}
    engine.pending_approved_pairs=[]
    handled=set()
    from ..pending_sync import capture_signature
    versions={(f['company_id'],f['bank_account_id']):(f.get('company_version'),f.get('account_version')) for f in batch['files']}
    with storage.connection() as db:
        prior=db.sa.execute(select(reviews,runs.c.config.label('run_config')).join(runs,runs.c.id==reviews.c.run_id)
            .where(runs.c.status=='completed',runs.c.source_system!='FILE_UPLOAD').order_by(reviews.c.time.desc())).mappings()
        cache={}
        for review in prior:
            snapshot=json.loads(review['run_config']).get('_source_snapshot',{})
            if snapshot.get('focus_company')!=batch['focus_company']:continue
            if review['run_id'] not in cache:cache[review['run_id']]={t['id']:t for raw in db.sa.execute(select(observations.c.data).where(observations.c.run_id==review['run_id'])).scalars() for t in [json.loads(raw)]}
            old=cache[review['run_id']]
            a=old.get(review['source_id'],{}).get('pending_observation')
            if not a or key(a) not in by_key or key(a) in handled:continue
            handled.add(key(a))
            if review['decision']!='Reviewed' or not review['counterpart_id']:continue
            if any(versions.get((f['company_id'],f['bank_account_id']))!=(f.get('company_version'),f.get('account_version')) for f in snapshot.get('files',[])):continue
            b=old.get(review['counterpart_id'],{}).get('pending_observation')
            if not b or key(b) not in by_key:continue
            if any(by_key[key(t)].get('rules_applied') or capture_signature([t],t.get('capture_method'))!=capture_signature([by_key[key(t)]['pending_observation']],by_key[key(t)]['pending_observation'].get('capture_method')) for t in (a,b)):continue
            engine.pending_approved_pairs.append((by_key[key(a)]['id'],by_key[key(b)]['id']))


def carry_reviews(db,run_id,payload,transactions):
    """Only unchanged evidence and the same eligible pair/group retain approval.

    No provider change can silently approve a new amount, bank, counterpart,
    category/rule state, or group. Original runs/reviews remain immutable.
    """
    from ..pending_sync import capture_signature
    current={key(t['pending_observation']):t for t in transactions if t.get('pending_observation')}
    if not current:return
    options={}
    for row in payload['rows']:options.setdefault(row['sourceId'],[]).append(row)
    old_runs={};handled=set()
    current_config=json.loads(db.sa.execute(select(runs.c.config).where(runs.c.id==run_id)).scalar_one())['_source_snapshot']
    versions={(f['company_id'],f['bank_account_id']):(f.get('company_version'),f.get('account_version')) for f in current_config['files']}
    previous=db.sa.execute(select(reviews,runs.c.config.label('run_config')).join(runs,runs.c.id==reviews.c.run_id)
        .where(runs.c.id!=run_id,runs.c.status=='completed',runs.c.source_system!='FILE_UPLOAD').order_by(reviews.c.time.desc())).mappings()
    for prior in previous:
        config=json.loads(prior['run_config']).get('_source_snapshot',{})
        if config.get('focus_company')!=payload['focus_company'] or config.get('source_kind')!='pending_observations':continue
        if any(versions.get((f['company_id'],f['bank_account_id']))!=(f.get('company_version'),f.get('account_version')) for f in config.get('files',[])):continue
        old_id=prior['run_id']
        if old_id not in old_runs:
            old_runs[old_id]={t['id']:t for raw in db.sa.execute(select(observations.c.data).where(observations.c.run_id==old_id)).scalars() for t in [json.loads(raw)]}
        old=old_runs[old_id]
        def unchanged(identifier):
            before=old.get(identifier,{}).get('pending_observation')
            after=current.get(key(before)) if before else None
            return after if after and capture_signature([before],before.get('capture_method'))==capture_signature([after['pending_observation']],after['pending_observation'].get('capture_method')) else None
        before=old.get(prior['source_id'],{}).get('pending_observation')
        source=current.get(key(before)) if before else None
        if not source or source['id'] in handled:continue
        # Never resurrect an older approval after a more recent decision/change.
        handled.add(source['id'])
        if not unchanged(prior['source_id']):continue
        counterpart=unchanged(prior['counterpart_id']) if prior['counterpart_id'] else None
        if prior['counterpart_id'] and not counterpart:continue
        candidate=next((r for r in options.get(source['id'],[]) if not r.get('rulesApplied') and r.get('counterpartId')==(counterpart['id'] if counterpart else None)),None)
        if not candidate or candidate.get('approvalBlocked') or candidate.get('managerRequired'):continue
        if candidate.get('exceptions'):continue
        if prior['decision']=='Reviewed' and counterpart:
            pair={source['id'],counterpart['id']}
            if any((r.get('originalMatchStatus',r['matchStatus'])=='matched' and pair&{r['sourceId'],r['counterpartId']} and pair!={r['sourceId'],r['counterpartId']})
                   or (r.get('groupReconciliation') and pair&set(r['groupReconciliation']['memberIds'])) for r in payload['rows']):continue
            copied=db.sa.execute(select(reviews).where(reviews.c.run_id==run_id,reviews.c.decision=='Reviewed')).mappings()
            if any(pair&{r['source_id'],r['counterpart_id']} and pair!={r['source_id'],r['counterpart_id']} for r in copied):continue
        history=db.sa.execute(select(review_history.c.data).where(review_history.c.run_id==old_id,review_history.c.source_id==prior['source_id']).order_by(review_history.c.id.desc())).scalars().first()
        detail=json.loads(history) if history else {}
        if prior['decision']=='Reviewed' and not counterpart:
            # Group membership must still be exactly the same set of bank legs.
            members=[unchanged(i) for i in detail.get('member_ids',[])]
            if not members or any(t is None for t in members) or set(t['id'] for t in members)!=set(candidate.get('groupReconciliation',{}).get('memberIds',[])):continue
        record={k:prior[k] for k in ('decision','note')}
        record.update(run_id=run_id,source_id=source['id'],candidate_id=candidate['id'],counterpart_id=counterpart['id'] if counterpart else None,time=now(),version=1)
        db.sa.execute(reviews.insert().values(**record))
        descriptions=detail.get('entry_descriptions',{})
        detail={**detail,**record,'entry_descriptions':descriptions,'carried_from_run':old_id,'carried_from_source':prior['source_id']}
        if candidate.get('groupReconciliation'):detail.update(group_id=candidate['groupReconciliation']['id'],member_ids=candidate['groupReconciliation']['memberIds'])
        db.sa.execute(review_history.insert().values(run_id=run_id,source_id=source['id'],data=json.dumps(detail),time=record['time']))
        event(db,'review.retained','review',source['id'],details={'run_id':run_id,'previous_run_id':old_id,'decision':prior['decision'],'basis':'Unchanged pending evidence and same eligible counterpart/group; no new posting authorization.'})
