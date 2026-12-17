"""Persist inspectable preflight evidence without executing accounting operations.

Local source reservations survive reruns of the same observations. CSV identities
include export provenance, so they cannot yet authorize creates across revised
exports. Execution is deliberately unavailable until stable identity and sandbox
write acceptance are implemented.
"""
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
import hashlib
import json
import os
import uuid
from fastapi import HTTPException
from sqlalchemy import select
from .. import qbo_client as api
from ..database import (posting_intents,posting_operations,posting_source_links,posting_receipts,
                        companies,accounts,customers,qbo_bank_links,qbo_connections,reviews,workspace_preferences)
from ..storage import now
from ..audit import event
from ..qbo_normalize import bank_legs


def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,default=str)
def digest(value):return hashlib.sha256(encoded(value).encode()).hexdigest()


def cents(value):
    try:
        amount=Decimal(str(value))
        if not amount.is_finite() or amount*100!=(amount*100).to_integral_value():raise ValueError()
        return int(amount*100)
    except (InvalidOperation,ValueError,TypeError):
        raise HTTPException(409,'Posting requires exact finite amounts with at most two decimal places.')


def approval_context(storage,body,user):
    from ..bank_exceptions import flagged_result
    from ..access import company as require_company
    from ..database import observations
    from ..company_periods import ensure_period_access
    run=storage.get_run(body.run_id)
    if not run:raise HTTPException(404,'Matching run not found.')
    if run['status']!='completed':raise HTTPException(409,'Complete matching before preparing a posting plan.')
    result=flagged_result(storage,storage.result(run))
    review=storage.reviews(run['id']).get(body.transaction_id)
    if not review or review['decision']!='Reviewed':raise HTTPException(409,'Approve this transfer locally before preparing a posting plan.')
    if review['version']!=body.expected_version or review['candidate_id']!=body.candidate_id:
        raise HTTPException(409,'The approved selection changed. Refresh the review before checking QBO.')
    row=next((r for r in result['rows'] if r['sourceId']==body.transaction_id and r['id']==body.candidate_id),None)
    if not row:raise HTTPException(409,'The approved candidate is no longer available.')
    group=row.get('groupReconciliation')
    if not group and (not row.get('counterpartId') or row.get('otherAmount') is None):
        raise HTTPException(409,'Both actual bank entries are required for a posting plan.')
    if row.get('approvalBlocked'):raise HTTPException(409,'A current bank exception blocks this approval.')
    if row.get('managerRequired') and user['role'] not in ('manager','developer'):
        raise HTTPException(403,'A Manager must prepare the posting plan for this bank exception.')
    if any(r.get('action','require_note') in ('require_note','require_manager') for r in row.get('exceptions',[])) and not review['note'].strip():
        raise HTTPException(409,'The current bank exception requires an approved explanation. Review this transfer again.')
    if group:
        legs=[{'source_id':t['sourceId'],'company':t['company'],'account':t['account'],'date':t['date'],'description':t.get('description',''),'cents':cents(t['amount'])} for t in group['outgoing']+group['incoming']]
    else:
        legs=[{'source_id':row['sourceId'],'company':row['company'],'account':row['account'],'date':row['date'],'description':row.get('description',''),'cents':cents(row['amount'])},
              {'source_id':row['counterpartId'],'company':row['otherCompany'],'account':row['otherAccount'],'date':row['otherDate'],'description':row.get('otherDescription',''),'cents':cents(row['otherAmount'])}]
        descriptions=review.get('entry_descriptions') or {}
        for index,leg in enumerate(legs):leg['approved_description']=descriptions.get(str(index*2 if row['company']!=row['otherCompany'] else index))
    if not legs[0]['cents'] or sum(t['cents'] for t in legs)!=0:
        raise HTTPException(409,'The two bank amounts must be nonzero and exactly opposite.')
    for leg in legs:
        require_company(leg['company'])
        try:date.fromisoformat(leg['date'])
        except (ValueError,TypeError):raise HTTPException(409,'Both bank entries need valid statement dates.')
    try:ensure_period_access(storage,[t['company'] for t in legs],[(t['company'],t['date']) for t in legs])
    except ValueError as exc:raise HTTPException(409,str(exc))
    bindings={}
    with storage.connection() as db:
        for leg in legs:
            co=db.sa.execute(select(companies,customers.c.status.label('customer_status')).join(customers,companies.c.customer_id==customers.c.id).where(companies.c.code==leg['company'])).mappings().first()
            if not co or co['status']!='active' or co['customer_status']!='active':raise HTTPException(409,'Resume both companies and their customer before preparing a posting plan.')
            bank=db.sa.execute(select(accounts).where(accounts.c.company_id==co['id'],accounts.c.last_four==leg['account'])).mappings().first()
            if not bank or bank['status']!='active' or bank['account_type']!='Bank' or not bank['ownership_verified']:
                raise HTTPException(409,'Both banks must be active, registered and ownership verified.')
            conn=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==co['id'])).mappings().first()
            if not conn or conn['status']!='connected':raise HTTPException(409,'Connect and confirm both companies in QuickBooks before checking their books.')
            config=api.ready(co['customer_id'])
            if conn['environment']!=config['environment']:raise HTTPException(409,'The configured QBO environment differs from the company connection.')
            link=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==co['id'],qbo_bank_links.c.bank_account_id==bank['id'])).mappings().first()
            if not link:raise HTTPException(409,'Map both registered banks to live QBO bank accounts first.')
            if not bank['currency']:raise HTTPException(409,'Set the verified currency on both registered banks first.')
            leg.update(company_id=co['id'],customer_id=co['customer_id'],bank_account_id=bank['id'],qbo_account_id=link['qbo_account_id'],currency=bank['currency'],bank_version=bank['version'],company_version=co['version'])
            bindings[co['id']]={'company_id':co['id'],'company':co['code'],'environment':conn['environment'],'realm_id':conn['realm_id'],'connection_updated':conn['updated']}
    if len({t['currency'] for t in legs})!=1:raise HTTPException(409,'Cross-currency posting requires a separate approved FX treatment.')
    if len({t['customer_id'] for t in legs})!=1:raise HTTPException(409,'Both companies must belong to the same customer.')
    if len(bindings)==1 and len({t['qbo_account_id'] for t in legs})<2:
        raise HTTPException(409,'A same-company transfer requires two distinct QBO banks.')
    with storage.connection() as db:
        settings=[list(r) for r in db.sa.execute(select(workspace_preferences.c.key,workspace_preferences.c.version).where(workspace_preferences.c.key!='operational_data_reset').order_by(workspace_preferences.c.key))]
        source_data={r['id']:json.loads(r['data']) for r in db.sa.execute(select(observations).where(observations.c.run_id==run['id'])).mappings()}
    for leg in legs:
        original=source_data.get(leg['source_id'],{})
        if original.get('origin')!='Raw' or original.get('account_type')!='Bank':
            raise HTTPException(409,'Posting requires an actual raw bank observation for every member. Categorized/book evidence alone cannot authorize a new accounting entry.')
        if (original.get('company'),str(original.get('account')),str(original.get('date'))[:10],original.get('cents'))!=(leg['company'],str(leg['account']),leg['date'],leg['cents']):
            raise HTTPException(409,'The approved bank values differ from the immutable source observations.')
        pending=original.get('pending_observation') or {}
        leg['pending_match_candidate']=bool(pending.get('accept_type')=='MATCH' or pending.get('linked_txns') or pending.get('match_transactions_map'))
        if original.get('bank_reference'):leg['bank_reference']=original['bank_reference']
        elif pending.get('source_pending_id'):leg['bank_reference']='pending:'+str(pending['source_pending_id'])
    approval={'run_id':run['id'],'source_id':body.transaction_id,'candidate_id':body.candidate_id,'version':review['version'],
              'decision':review['decision'],'note':review['note'],'entry_descriptions':review.get('entry_descriptions',{}),
              'legs':legs,'bindings':bindings,'exceptions':row.get('exceptions',[]),'settings_versions':settings}
    return row,review,legs,bindings,approval


NEAR_DAYS=2      # Same window as bank matching: any equal bank effect is a candidate.
NEARBY_DAYS=10   # Wider search: only entries that look like this same transfer.
DUE_TYPES=('Other Current Asset','Other Current Liability','OtherCurrentAsset','OtherCurrentLiability')


def looks_like_this_transfer(entity,record,own,matching_accounts,account_types,intercompany):
    """Keep ordinary equal payments outside the matching window out of the way."""
    banks={t['qbo_account_id'] for t in own}
    if not intercompany:return matching_accounts==banks
    from .posting_execution import effects
    try:others=set(effects(entity,record))-banks
    except (HTTPException,KeyError,InvalidOperation):return False
    return any(account_types.get(account) in DUE_TYPES for account in others)


def nearby_message(nearby):
    found=', '.join(f"{c['entity_type']} #{c['qbo_id']} dated {c['date']}" for c in nearby[:5])
    return ('QuickBooks already has a similar transfer for this amount a few days away: '+found+
            '. If it is the same transfer, match the bank items to it in QuickBooks. Post only after confirming that these are different transfers.')


def preflight(storage,binding,legs,review,home_currency=None,accounting_date=None):
    """Every entity/page must complete. Possible duplicates are never absence."""
    own=[t for t in legs if t['company_id']==binding['company_id']]
    ids={t['qbo_account_id'] for t in own}
    dates=[date.fromisoformat(t['date']) for t in legs]
    if accounting_date:dates.append(date.fromisoformat(accounting_date))
    near_first=min(dates)-timedelta(days=NEAR_DAYS);near_last=max(dates)+timedelta(days=NEAR_DAYS)
    first=min(dates)-timedelta(days=NEARBY_DAYS);last=max(dates)+timedelta(days=NEARBY_DAYS)
    intercompany=len({t['company_id'] for t in legs})>1
    evidence={'checked_at':now(),'date_from':str(first),'date_to':str(last),'entities':{},'complete':False,'candidates':[],'nearby':[]}
    op={**binding,'action':'blocked','status':'planned','entity_type':'Transfer' if len({t['company_id'] for t in legs})==1 else 'JournalEntry',
        'payload':None,'blockers':[],'evidence':evidence}
    try:
        live=api.query_all(storage,binding['company_id'],'Account','Active = true')
        if any(not isinstance(a,dict) for a in live):raise HTTPException(502,'QuickBooks returned an invalid account record.')
        banks={str(a.get('Id')):a for a in live}
        evidence['account_labels']={key:value.get('Name',key) for key,value in banks.items() if key in ids}
        for leg in own:
            bank=banks.get(leg['qbo_account_id'])
            if not bank or bank.get('Active') is not True or bank.get('AccountType')!='Bank':
                raise HTTPException(409,'A mapped QBO bank is missing, inactive or no longer a bank account.')
            if (bank.get('CurrencyRef') or {}).get('value',home_currency)!=leg['currency']:
                raise HTTPException(409,'Confirm the live QBO bank currency; unknown or changed currencies block posting.')
        account_types={key:value.get('AccountType') for key,value in banks.items()}
        with storage.connection() as db:
            attributed={(r['entity_type'],r['qbo_id']) for r in db.sa.execute(select(posting_receipts.c.entity_type,posting_receipts.c.qbo_id).where(
                posting_receipts.c.environment==binding['environment'],posting_receipts.c.realm_id==binding['realm_id'])).mappings()}
        matches=[];nearby=[]
        for entity in api.ENTITIES:
            records=api.query_all(storage,binding['company_id'],entity,f"TxnDate >= '{first}' AND TxnDate <= '{last}'")
            evidence['entities'][entity]=len(records)
            for record in records:
                if not isinstance(record,dict):raise HTTPException(502,'QuickBooks returned an invalid accounting record.')
                normalized=bank_legs(entity,record,ids,binding['realm_id'],binding['environment'])
                totals={bank:sum(cents(n['amount']) for n in normalized if n['qbo_account_id']==bank) for bank in ids}
                matching_accounts={t['qbo_account_id'] for t in own if totals[t['qbo_account_id']]==t['cents'] or
                                   any(n['qbo_account_id']==t['qbo_account_id'] and cents(n['amount'])==t['cents'] for n in normalized)}
                relevant=[n for n in normalized if n['qbo_account_id'] in matching_accounts]
                if not relevant:continue
                try:record_date=date.fromisoformat(record['TxnDate'])
                except (ValueError,TypeError,KeyError):raise HTTPException(502,'An existing bank entry has an invalid date.')
                if not first<=record_date<=last:raise HTTPException(502,'QuickBooks returned an entry outside the requested ledger window.')
                if not record.get('Id') or record.get('SyncToken') is None:
                    raise HTTPException(502,'A possible existing entry is missing its QBO identity or version.')
                currency=(record.get('CurrencyRef') or {}).get('value',home_currency)
                exact=(entity=='Transfer' and len(own)==2 and currency==own[0]['currency'] and
                       record.get('TxnDate') in {t['date'] for t in own} and len(relevant)==2)
                candidate={'entity_type':entity,'qbo_id':str(record['Id']),'sync_token':str(record['SyncToken']),
                           'date':record.get('TxnDate'),'currency':currency,'accounting_effect_matches':exact,
                           'legs':[{k:n[k] for k in ('qbo_account_id','amount','qbo_line_id')} for n in relevant]}
                if near_first<=record_date<=near_last:matches.append(candidate)
                # A verified receipt already ties that entry to other bank items.
                elif ((entity,candidate['qbo_id']) not in attributed
                      and looks_like_this_transfer(entity,record,own,matching_accounts,account_types,intercompany)):nearby.append(candidate)
        evidence.update(complete=True,candidates=matches,nearby=nearby)
        if len(own)==2 and len({t['company_id'] for t in legs})==1 and sum(t['cents'] for t in own)==0:
            if len({t['date'] for t in own})>1:
                op['blockers'].append('The bank dates differ. An accountant must choose an effective date and confirm the transfer-in-transit treatment.')
            if len(matches)==1 and matches[0]['accounting_effect_matches']:
                op['action']='link-existing'
                op['existing_entry']=matches[0]
                op['blockers'].append('Confirm this QBO entry belongs to the approved bank observations. Equal accounting effects alone do not prove transaction identity.')
            elif matches:
                op['blockers'].append('Existing bank effects require review for duplicates or incorrect coding. No new entry is proposed.')
            else:
                out=next(t for t in own if t['cents']<0);incoming=next(t for t in own if t['cents']>0)
                descriptions=review.get('entry_descriptions') or {}
                memo=' | '.join(dict.fromkeys(descriptions.values()))
                if len(memo)>1000:
                    op['blockers'].append('Approved descriptions exceed this application\'s 1,000-character Transfer memo preview limit. Approve a shorter memo before posting.')
                op['action']='create-missing' if not op['blockers'] else 'blocked'
                op['payload']={'TxnDate':out['date'] if out['date']==incoming['date'] else None,
                               'Amount':str(Decimal(incoming['cents'])/100),'CurrencyRef':{'value':incoming['currency']},
                               'FromAccountRef':{'value':out['qbo_account_id']},'ToAccountRef':{'value':incoming['qbo_account_id']},
                               'PrivateNote':memo}
        else:
            op['blockers'].append('Intercompany posting needs verified QBO Due to / Due from account IDs and an approved balanced treatment in each company.')
            if matches:op['blockers'].append('This company has possible existing bank effects. Resolve its side before creating a journal.')
    except HTTPException as exc:
        # Transport errors contain sanitized messages; never persist raw responses.
        evidence['complete']=False
        op['action']='blocked';op['payload']=None
        op['blockers'].append(str(exc.detail))
    return op


def build_plan(storage,body,user):
    row,review,legs,bindings,approval=approval_context(storage,body,user)
    operations=[preflight(storage,binding,legs,review) for binding in sorted(bindings.values(),key=lambda b:b['company_id'])]
    # Token refresh legitimately changes connection.updated during reads. Bind to
    # realm/environment rather than token rotation timestamps.
    for b in approval['bindings'].values():b.pop('connection_updated',None)
    approval_hash=digest(approval)
    identity=sorted((t['company_id'],t['source_id']) for t in legs)
    identifier=digest({'sources':identity,'realms':sorted((b['company_id'],b['realm_id'],b['environment']) for b in bindings.values())})
    plan={'id':identifier,'run_id':body.run_id,'source_id':body.transaction_id,'approval_version':body.expected_version,
          'candidate_id':body.candidate_id,
          'status':'blocked' if any(o['action']=='blocked' for o in operations) else 'preview',
          'executable':False,'bank_feed_status':'requires_qbo_ui_matching','operations':operations,
          'limitations':['Posting execution is not enabled in this implementation stage.',
                         'Local source reservations recognize unchanged observations across reruns. Revised exports need durable identity resolution before creates can be enabled.',
                         'Existing-entry candidates require explicit identity confirmation; the preview does not link or correct QBO entries.'],
          'statement_dates':[{k:t.get(k) for k in ('source_id','company_id','company','account','date','bank_reference')} for t in legs]}
    # Serialize reservations across runs; revalidate after network I/O and while
    # holding the same run lock used by approval writes.
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db);storage.lock_run(db,body.run_id)
        current=db.sa.execute(select(reviews).where(reviews.c.run_id==body.run_id,reviews.c.source_id==body.transaction_id)).mappings().first()
        if not current or current['version']!=body.expected_version or current['decision']!='Reviewed' or current['candidate_id']!=body.candidate_id:
            raise HTTPException(409,'Approval changed while QBO was being checked. Prepare a fresh plan.')
        settings=[list(r) for r in db.sa.execute(select(workspace_preferences.c.key,workspace_preferences.c.version).where(workspace_preferences.c.key!='operational_data_reset').order_by(workspace_preferences.c.key))]
        if settings!=approval['settings_versions']:raise HTTPException(409,'Workspace settings changed during preflight. Prepare a fresh plan.')
        from ..company_periods import ensure_period_access
        try:ensure_period_access(storage,[t['company'] for t in legs],[(t['company'],t['date']) for t in legs])
        except ValueError as exc:raise HTTPException(409,str(exc))
        # Registry/mapping writes use lock_admin. Check them again under that lock.
        for leg in legs:
            bank=db.sa.execute(select(accounts).where(accounts.c.id==leg['bank_account_id'])).mappings().one()
            co=db.sa.execute(select(companies).where(companies.c.id==leg['company_id'])).mappings().one()
            customer=db.sa.execute(select(customers).where(customers.c.id==co['customer_id'])).mappings().one()
            conn=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==co['id'])).mappings().first()
            link=db.sa.execute(select(qbo_bank_links).where(qbo_bank_links.c.company_id==co['id'],qbo_bank_links.c.bank_account_id==bank['id'])).mappings().first()
            binding=bindings[co['id']]
            if bank['version']!=leg['bank_version'] or co['version']!=leg['company_version'] or customer['status']!='active' or not conn or conn['status']!='connected' or (conn['environment'],conn['realm_id'])!=(binding['environment'],binding['realm_id']) or not link or link['qbo_account_id']!=leg['qbo_account_id']:
                raise HTTPException(409,'Company, bank or QBO mapping changed during preflight. Prepare a fresh plan.')
        previous=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identifier)).mappings().first()
        # Later execution must never permit this preview path to replace a
        # submitted or confirmed operation with a fresh request ID.
        states=set(db.sa.execute(select(posting_operations.c.status).where(posting_operations.c.intent_id==identifier)).scalars())
        if states-{'planned','superseded','failed'}:raise HTTPException(409,'A posting operation already started. Resolve its existing operation instead of preparing a replacement.')
        revision=previous['revision']+1 if previous else 1
        plan.update(revision=revision,checked_at=now())
        values={'run_id':body.run_id,'source_id':body.transaction_id,'approval_version':body.expected_version,'revision':revision,
                'status':plan['status'],'approval_hash':approval_hash,'plan':encoded(plan),'updated':plan['checked_at']}
        if previous:db.sa.execute(posting_intents.update().where(posting_intents.c.id==identifier).values(**values))
        else:db.sa.execute(posting_intents.insert().values(id=identifier,created=plan['checked_at'],**values))
        for leg in legs:
            binding=bindings[leg['company_id']]
            source_key=digest([binding['environment'],binding['realm_id'],leg['bank_account_id'],leg['source_id']])
            reserved=db.sa.execute(select(posting_source_links).where(posting_source_links.c.source_key==source_key)).mappings().first()
            if reserved and reserved['intent_id']!=identifier:
                # Draft checks do not authorize writes. Supersede only untouched
                # plans; submitted/uncertain/confirmed operations keep the lock.
                old=reserved['intent_id']
                old_record=db.sa.execute(select(posting_intents).where(posting_intents.c.id==old)).mappings().one()
                storage.get_run(old_record['run_id'])  # Apply access boundaries before replacing a draft.
                old_states=set(db.sa.execute(select(posting_operations.c.status).where(posting_operations.c.intent_id==old)).scalars())
                if old_states-{'planned','superseded'}:raise HTTPException(409,'A bank observation belongs to a posting operation already started. Resolve that operation first.')
                db.sa.execute(posting_source_links.delete().where(posting_source_links.c.intent_id==old))
                db.sa.execute(posting_intents.update().where(posting_intents.c.id==old).values(status='superseded',updated=now()))
                db.sa.execute(posting_operations.update().where(posting_operations.c.intent_id==old,posting_operations.c.status=='planned').values(status='superseded'))
                event(db,'posting.plan_superseded','transfer',old_record['run_id']+':'+old_record['source_id'],details={'plan_id':old,'replacement_plan_id':identifier,'qbo_write':False})
                reserved=None
            if not reserved:db.sa.execute(posting_source_links.insert().values(source_key=source_key,intent_id=identifier,company_id=leg['company_id'],source_id=leg['source_id'],identity_basis='local_observation',created=plan['checked_at']))
        for operation in operations:
            db.sa.execute(posting_operations.insert().values(id=uuid.uuid4().hex,intent_id=identifier,revision=revision,
                company_id=operation['company_id'],environment=operation['environment'],realm_id=operation['realm_id'],
                action=operation['action'],status='planned',request_id=str(uuid.uuid4()),payload_hash=digest(operation['payload']),
                data=encoded({'approval':approval,**operation}),created=plan['checked_at']))
        event(db,'posting.plan_prepared','transfer',body.run_id+':'+body.transaction_id,
              details={'plan_id':identifier,'revision':revision,'status':plan['status'],'actions':[o['action'] for o in operations],'qbo_write':False})
    return plan


def read_plan(storage,identifier):
    with storage.connection() as db:
        record=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identifier)).mappings().first()
    if not record:raise HTTPException(404,'Posting plan not found.')
    # Reuse run/customer and pending-company access controls on every read.
    run=storage.get_run(record['run_id'])
    if not run:raise HTTPException(404,'Matching run not found.')
    plan=json.loads(record['plan'])
    plan['status']=record['status']
    review=storage.reviews(record['run_id']).get(record['source_id'])
    plan['approval_current']=bool(review and review['decision']=='Reviewed' and review['version']==record['approval_version'])
    if not plan['approval_current'] and plan['status'] in ('ready','preview','blocked'):plan['status']='stale'
    for operation in plan.get('operations',[]):operation.pop('baseline',None)
    if plan.get('confirmation_hash'):
        with storage.connection() as db:
            current={r['id']:dict(r) for r in db.sa.execute(select(posting_operations).where(posting_operations.c.id.in_([o['id'] for o in plan['operations']]))).mappings()}
            receipts={r['operation_id']:{**json.loads(r['data']),'kind':r['kind'],'verified_at':r['verified_at']} for r in db.sa.execute(select(posting_receipts).where(posting_receipts.c.intent_id==identifier)).mappings()}
        for operation in plan['operations']:
            saved=current[operation['id']];details=json.loads(saved['data'])
            operation.update(status=saved['status'],last_error=details.get('last_error'),receipt=receipts.get(operation['id']))
            operation['verification_only']=saved['status'] in ('uncertain','executing') and bool(details.get('response_id'))
            operation['known_qbo_id']=details.get('response_id') or operation.get('target_id')
        states={r['status'] for r in current.values()}
        if states=={'confirmed'}:plan['status']='posted' if any(receipts.get(r['id'],{}).get('kind')!='link' for r in current.values()) else 'linked';plan['executable']=False
        elif 'confirmed' in states:plan['status']='partial'
        elif states&{'uncertain','executing'}:plan['status']='uncertain'
        elif 'failed' in states:plan['status']='failed'
    plan['write_enabled']=all(api.write_enabled(o['environment']) for o in plan.get('operations',[]))
    plan['write_guard_problems']=(["QBO_WRITE_ENABLED is not true in the running backend"] if os.environ.get('QBO_WRITE_ENABLED','').strip().lower()!='true' else [])+(["QBO_PRODUCTION_WRITE_ENABLED is not true in the running backend"] if any(o['environment']=='production' for o in plan.get('operations',[])) and os.environ.get('QBO_PRODUCTION_WRITE_ENABLED','').strip().lower()!='true' else [])
    plan['execution_allowed']=all(o.get('status')=='confirmed' or o.get('action')=='link' or o.get('verification_only') or api.write_enabled(o['environment']) for o in plan.get('operations',[]))
    return plan
