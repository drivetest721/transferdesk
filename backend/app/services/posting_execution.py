"""Reviewed accounting operations, stable bank identities and verified receipts.

No transport runs during plan preparation. Execution is an explicit, versioned
Manager action, guarded independently by the server environment configuration.
"""
from copy import deepcopy
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
import json
import uuid
import re
from fastapi import HTTPException
from sqlalchemy import select,delete
from .. import qbo_client as api
from ..database import (posting_intents,posting_operations,posting_attempts,posting_receipts,posting_identities,
    posting_aliases,posting_realm_locks,posting_source_links,observations,review_history,users,audit_events,qbo_connections)
from ..storage import now
from ..audit import event
from ..preferences import workspace,DEFAULT_POLICY
from .posting_plans import approval_context,preflight,encoded,digest,cents,read_plan,nearby_message,DUE_TYPES


def require(condition,message,status=409):
    if not condition:raise HTTPException(status,message)


def approval_basis(approval):
    """Economic approval identity, independent of labels and policy revisions."""
    return {**{key:approval[key] for key in ('run_id','source_id','candidate_id','version','decision','note','entry_descriptions')},
            'legs':sorted([{key:leg.get(key) for key in ('source_id','company_id','customer_id','bank_account_id','qbo_account_id','date','cents','currency','bank_reference')} for leg in approval['legs']],key=lambda leg:(leg['company_id'],leg['source_id'])),
            'bindings':{key:{field:value[field] for field in ('company_id','environment','realm_id')} for key,value in approval['bindings'].items()}}


def snapshot(storage,plan,user):
    from ..posting_routes import PlanRequest
    body=PlanRequest(run_id=plan['run_id'],transaction_id=plan['source_id'],candidate_id=plan['candidate_id'],expected_version=plan['approval_version'])
    row,review,legs,bindings,approval=approval_context(storage,body,user)
    for binding in bindings.values():binding.pop('connection_updated',None)
    return row,review,legs,bindings,approval


def preferences(storage,company_id):
    value=api.get(storage,company_id,'preferences').get('Preferences')
    if isinstance(value,list):value=value[0] if len(value)==1 else None
    require(isinstance(value,dict) and isinstance(value.get('AccountingInfoPrefs'),dict),'QuickBooks accounting preferences could not be verified.')
    home=(value.get('CurrencyPrefs',{}).get('HomeCurrency') or {}).get('value')
    close=value['AccountingInfoPrefs'].get('BookCloseDate')
    if close:
        try:date.fromisoformat(close)
        except (ValueError,TypeError):raise HTTPException(409,'QuickBooks closing date could not be verified.')
    return close,home


def entity_read(storage,company_id,entity,qbo_id):
    require(entity in api.ENTITIES and bool(re.fullmatch(r'[A-Za-z0-9-]{1,80}',qbo_id)),'Invalid accounting entity identity.',422)
    record=api.get(storage,company_id,entity.lower()+'/'+qbo_id).get(entity)
    require(isinstance(record,dict) and str(record.get('Id'))==qbo_id and record.get('SyncToken') is not None,'QuickBooks entity identity/version could not be verified.')
    return record


def effects(entity,record):
    """Signed ledger effects; unsupported item/tax representations fail closed."""
    result={}
    def add(account,amount):
        key=str((account or {}).get('value',''));require(bool(key),'Accounting line has no account identity.')
        result[key]=result.get(key,0)+cents(amount)
    if entity=='Transfer':
        add(record.get('FromAccountRef'),-Decimal(str(record['Amount'])));add(record.get('ToAccountRef'),record['Amount'])
    elif entity=='JournalEntry':
        for line in record.get('Line',[]):
            if line.get('DetailType')=='DescriptionOnly':continue
            detail=line.get('JournalEntryLineDetail',{});kind=detail.get('PostingType')
            require(kind in ('Debit','Credit'),'Unsupported journal posting type.')
            add(detail.get('AccountRef'),Decimal(str(line['Amount']))*(1 if kind=='Debit' else -1))
    elif entity in ('Purchase','Deposit'):
        sign=(-1 if record.get('Credit') else 1) if entity=='Purchase' else -1
        add(record.get('AccountRef') if entity=='Purchase' else record.get('DepositToAccountRef'),Decimal(str(record['TotalAmt']))*-sign)
        for line in record.get('Line',[]):
            detail=line.get('AccountBasedExpenseLineDetail') if entity=='Purchase' else line.get('DepositLineDetail')
            require(isinstance(detail,dict),'Only explicit account-based expense/deposit lines are supported for this correction or link.')
            add(detail.get('AccountRef'),Decimal(str(line['Amount']))*sign)
    else:raise HTTPException(409,'This entity type requires a separately supported accounting treatment.')
    require(sum(result.values())==0,'The accounting effects do not balance.')
    return {key:value for key,value in result.items() if value}


def protected(record):
    if isinstance(record,dict):
        if record.get('LinkedTxn'):return True
        for key in ('ReconcileStatus','ClearedStatus','ClrStatus'):
            if record.get(key) not in (None,'','NotCleared','Not Reconciled','Uncleared'):return True
        return any(protected(v) for v in record.values())
    return isinstance(record,list) and any(protected(v) for v in record)


def business_value(key,value):
    if key=='Amount' and value is not None:return cents(value)
    if key in ('FromAccountRef','ToAccountRef','CurrencyRef') and isinstance(value,dict):return value.get('value')
    return value


def journal(own,due_account,day,descriptions):
    lines=[]
    for index,leg in enumerate(own):
        description=leg.get('approved_description') or 'AV_'+re.sub(r'^(?:AV_\s*)+','',leg.get('description','Transfer'),flags=re.I)[:997]
        lines.append({'Id':str(len(lines)+1),'Amount':str(Decimal(abs(leg['cents']))/100),'Description':description,
                      'DetailType':'JournalEntryLineDetail','JournalEntryLineDetail':{'PostingType':'Debit' if leg['cents']>0 else 'Credit','AccountRef':{'value':leg['qbo_account_id']}}})
        if due_account:
            lines.append({'Id':str(len(lines)+1),'Amount':str(Decimal(abs(leg['cents']))/100),'Description':description,
                          'DetailType':'JournalEntryLineDetail','JournalEntryLineDetail':{'PostingType':'Credit' if leg['cents']>0 else 'Debit','AccountRef':{'value':due_account}}})
    return {'TxnDate':day,'CurrencyRef':{'value':own[0]['currency']},'Line':lines}


def desired_operation(storage,binding,legs,review,choice,options,is_group,intent_id):
    own=[t for t in legs if t['company_id']==binding['company_id']]
    close,home=preferences(storage,binding['company_id'])
    require(choice.mode=='link' or home==own[0]['currency'],'Posting requires verified company home currency matching these banks; foreign-currency treatment must be handled separately.')
    day=options.effective_dates.get(binding['company_id']) or (own[0]['date'] if len({t['date'] for t in own})==1 else '')
    require(bool(day),'Choose the accounting date explicitly when bank dates differ.')
    try:date.fromisoformat(day)
    except ValueError:raise HTTPException(422,'Invalid accounting date.')
    require(choice.mode=='link' or not close or day>close,'The accounting date is in closed QuickBooks books. No override is performed.')
    from ..company_periods import ensure_period_access
    try:ensure_period_access(storage,[binding['company']],[(binding['company'],day)])
    except ValueError as exc:raise HTTPException(409,str(exc))
    require((max([date.fromisoformat(t['date']) for t in legs]+[date.fromisoformat(day)])-min([date.fromisoformat(t['date']) for t in legs]+[date.fromisoformat(day)])).days<=88,'The statement and accounting dates exceed the supported 93-day ledger search. Resolve a wider date discrepancy in QBO first.')
    check=preflight(storage,binding,legs,review,home_currency=home,accounting_date=day)
    require(check['evidence']['complete'],'Fresh ledger check is incomplete: '+'; '.join(check['blockers']))
    intercompany=len({t['company_id'] for t in legs})>1
    due=choice.due_account_id
    if intercompany:
        require(len({t['company_id'] for t in legs})==2,'Group postings spanning more than two companies require an explicit multi-company allocation.')
        require(bool(due),'Choose the verified QBO Due to / Due from account ID for each company.')
        live=api.query_all(storage,binding['company_id'],'Account','Active = true')
        account=next((a for a in live if str(a.get('Id'))==due),None)
        require(account is not None and account.get('Active') is True and account.get('AccountType') in DUE_TYPES,'Choose an active Due to / Due from asset or liability account in this company.')
        require((account.get('CurrencyRef') or {}).get('value',home)==own[0]['currency'],'Due-account currency is unknown or conflicts with the banks.')
        require(due not in {t['qbo_account_id'] for t in own},'A Due account cannot be a source bank.')
        check['evidence']['account_labels'][due]=account.get('Name',due)
    else:require(not due,'Same-company transfers do not use an intercompany Due account.')
    journal_preference=workspace(storage,'posting_policy',{})['value'].get('intrabank_method')=='journal'
    if intercompany or is_group or journal_preference:
        require(not is_group or options.group_representation_confirmed,'Confirm the group journal representation and separate bank-feed matching plan.')
        payload=journal(own,due if intercompany else None,day,review.get('entry_descriptions',{}));entity='JournalEntry'
    else:
        out=next(t for t in own if t['cents']<0);inc=next(t for t in own if t['cents']>0)
        memo=options.memo if options.memo is not None else ' | '.join(dict.fromkeys((review.get('entry_descriptions') or {}).values()))
        require(bool(memo) and memo.startswith('AV_') and len(memo)<=1000,'Approve a nonempty AV_ Transfer memo of at most 1,000 characters.')
        payload={'TxnDate':day,'Amount':str(Decimal(inc['cents'])/100),'CurrencyRef':{'value':inc['currency']},
                 'FromAccountRef':{'value':out['qbo_account_id']},'ToAccountRef':{'value':inc['qbo_account_id']},'PrivateNote':memo};entity='Transfer'
    expected=effects(entity,payload)
    baseline=None;changes={};action=choice.mode
    candidates=check['evidence']['candidates']
    if action=='create':
        require(not any(t.get('pending_match_candidate') for t in own),'QuickBooks indicates a possible match for a pending bank item. Verify and link the existing QBO entry instead of creating another.')
        if candidates:
            with storage.connection() as db:
                reserved={(r['entity_type'],r['qbo_id']):r['intent_id'] for r in db.sa.execute(select(posting_receipts).where(posting_receipts.c.environment==binding['environment'],posting_receipts.c.realm_id==binding['realm_id'])).mappings()}
            require(options.distinct_transactions_confirmed and all(reserved.get((c['entity_type'],c['qbo_id'])) not in (None,intent_id) for c in candidates),
                    'Possible existing ledger entries must be resolved before a create. Equal-looking distinct entries require verified attribution of the prior entries and explicit identity confirmation.')
            for candidate in candidates:candidate['reserved_other_entry']=True
        nearby=check['evidence']['nearby']
        require(not nearby or options.distinct_transactions_confirmed,nearby_message(nearby))
        require(options.absence_confirmed,'Confirm the completed ledger search and absence of a corresponding entry.')
    else:
        require(bool(choice.qbo_id) and bool(choice.entity_type),'Select the existing QBO entry to link or correct.')
        baseline=entity_read(storage,binding['company_id'],choice.entity_type,choice.qbo_id)
        currency=(baseline.get('CurrencyRef') or {}).get('value',home)
        require(currency==own[0]['currency'],'Existing-entry currency cannot be verified or differs from the banks.')
        other_candidates=[c for c in candidates if (c['entity_type'],c['qbo_id'])!=(choice.entity_type,choice.qbo_id)]
        if other_candidates:
            with storage.connection() as db:
                reserved={(r['entity_type'],r['qbo_id']):r['intent_id'] for r in db.sa.execute(select(posting_receipts).where(posting_receipts.c.environment==binding['environment'],posting_receipts.c.realm_id==binding['realm_id'])).mappings()}
            require(options.distinct_transactions_confirmed and all(reserved.get((c['entity_type'],c['qbo_id'])) not in (None,intent_id) for c in other_candidates),'Other possible existing entries must be resolved before linking or correcting this one.')
        if action=='link':
            require(baseline.get('TxnDate')==day and effects(choice.entity_type,baseline)==expected,'The selected existing entry does not have the approved accounting effects/date.')
            if is_group:
                require(choice.entity_type=='JournalEntry','A grouped link must retain the actual bank-line membership in a journal.')
                bank_ids={t['qbo_account_id'] for t in own}
                bank_lines=[(str((line.get('JournalEntryLineDetail',{}).get('AccountRef') or {}).get('value')),cents(line.get('Amount'))*(1 if line.get('JournalEntryLineDetail',{}).get('PostingType')=='Debit' else -1)) for line in baseline.get('Line',[]) if str((line.get('JournalEntryLineDetail',{}).get('AccountRef') or {}).get('value')) in bank_ids]
                require(sorted(bank_lines)==sorted((t['qbo_account_id'],t['cents']) for t in own),'The existing journal collapses or changes actual group bank members. Resolve that representation in QuickBooks first.')
            entity=choice.entity_type;payload=None
        else:
            require(choice.unreconciled_confirmed and len(options.reason)>=10,'Corrections require an accountant to confirm the entry is unreconciled and record the reason.')
            require(not protected(baseline),'Linked, cleared or reconciled entries cannot be corrected here.')
            require(not close or baseline.get('TxnDate','')>close,'The existing entry belongs to closed QuickBooks books.')
            entity=choice.entity_type
            if entity=='Transfer':
                require(not intercompany and not is_group,'A Transfer cannot represent this cross-company/group treatment.')
                out=next(t for t in own if t['cents']<0);incoming=next(t for t in own if t['cents']>0)
                memo=options.memo if options.memo is not None else ' | '.join(dict.fromkeys((review.get('entry_descriptions') or {}).values()))
                require(bool(memo) and memo.startswith('AV_') and len(memo)<=1000,'Approve a supported AV_ Transfer memo.')
                desired={'TxnDate':day,'Amount':str(Decimal(incoming['cents'])/100),'CurrencyRef':{'value':incoming['currency']},
                         'FromAccountRef':{'value':out['qbo_account_id']},'ToAccountRef':{'value':incoming['qbo_account_id']},'PrivateNote':memo}
                payload={**desired,'Id':choice.qbo_id,'SyncToken':str(baseline['SyncToken']),'sparse':True}
            else:
                require(entity in ('JournalEntry','Purchase','Deposit'),'Unsupported correction type.')
                lines=deepcopy(baseline.get('Line',[]));by_id={str(line.get('Id')):line for line in lines}
                require(bool(choice.line_changes),'Select the exact existing lines and supported changes.')
                accounts_live={str(a.get('Id')):a for a in api.query_all(storage,binding['company_id'],'Account','Active = true')}
                for change in choice.line_changes:
                    line=by_id.get(change.line_id);require(line is not None,'Correction line no longer exists.')
                    if change.description is not None:
                        require(change.description.startswith('AV_'),'Corrected descriptions must retain AV_.')
                        line['Description']=change.description
                    if change.account_id:
                        require(not baseline.get('TxnTaxDetail') and baseline.get('GlobalTaxCalculation') in (None,'NotApplicable'),'Tax-bearing account corrections require a separate accounting review in QuickBooks.')
                        a=accounts_live.get(change.account_id);require(a is not None and a.get('Active') is True,'Correction account is missing or inactive.')
                        detail_key={'JournalEntry':'JournalEntryLineDetail','Purchase':'AccountBasedExpenseLineDetail','Deposit':'DepositLineDetail'}[entity]
                        require(detail_key in line,'Only explicit account-based lines can be recoded.')
                        if str((line[detail_key].get('AccountRef') or {}).get('value'))!=change.account_id:
                            line[detail_key]['AccountRef']={'value':change.account_id}
                payload={'Id':choice.qbo_id,'SyncToken':str(baseline['SyncToken']),'sparse':True,'TxnDate':day,'Line':lines}
            after={**baseline,**payload}
            require(after.get('TxnDate')==day and effects(entity,after)==expected,'Correction does not produce exactly the approved balanced accounting effects/date.')
            changes={k:{'before':baseline.get(k),'after':v} for k,v in payload.items() if k not in ('Id','SyncToken','sparse') and business_value(k,baseline.get(k))!=business_value(k,v)}
            require(bool(changes),'The selected correction has no changes; use link existing instead.')
    default_memo=' | '.join(dict.fromkeys((review.get('entry_descriptions') or {}).values()))
    human_input=action=='correct' or len({t['date'] for t in own}|{day})>1 or entity=='Transfer' and payload is not None and payload.get('PrivateNote')!=default_memo
    return {**binding,'entity_type':entity,'action':action,'payload':payload,'expected_effects':expected,'accounting_date':day,'human_input':human_input,
            'currency':own[0]['currency'],'home_currency':home,'baseline':baseline,'baseline_hash':digest(baseline) if baseline else None,
            'target_id':str(baseline['Id']) if baseline else None,'due_account_id':due,
            'changes':changes,'evidence':check['evidence'],'source_ids':[t['source_id'] for t in own],'status':'planned','blockers':[]}


def configure(storage,identifier,options,user):
    require(user['role'] in ('manager','developer'),'A Manager must confirm posting identities and accounting treatment.',403)
    plan=read_plan(storage,identifier)
    require(plan['revision']==options.expected_revision and plan.get('approval_current'),'Plan or approval changed; refresh before configuring it.')
    require(plan['status'] not in ('posted','linked'),'Completed accounting entries cannot be replaced with a new posting plan.')
    plan['candidate_id']=storage.reviews(plan['run_id'])[plan['source_id']]['candidate_id']
    row,review,legs,bindings,approval=snapshot(storage,plan,user)
    choices={c.company_id:c for c in options.operations}
    require(len(choices)==len(options.operations) and set(choices)==set(bindings),'Supply one accounting operation for every affected company.',422)
    with storage.connection() as db:
        saved_operations={r['company_id']:dict(r) for r in db.sa.execute(select(posting_operations).where(posting_operations.c.id.in_([o['id'] for o in plan['operations'] if o.get('id')]))).mappings()}
    repair=any(o['status']=='confirmed' for o in saved_operations.values())
    if repair:
        original=json.loads(next(o for o in saved_operations.values() if o['status']=='confirmed')['data'])['approval']
        require(approval_basis(approval)==approval_basis(original),'A partial posting can only repair its unconfirmed operations under the same economic approval and bank mappings.')
    operations=[]
    for binding in sorted(bindings.values(),key=lambda b:b['company_id']):
        saved=saved_operations.get(binding['company_id'])
        if saved and saved['status']=='confirmed':
            original=next(o for o in plan['operations'] if o.get('id')==saved['id'])
            operations.append({**json.loads(saved['data']),'id':saved['id'],'status':'confirmed','receipt':original.get('receipt')})
        else:operations.append(desired_operation(storage,binding,legs,review,choices[binding['company_id']],options,bool(row.get('groupReconciliation')),identifier))
    references={};aliases=[]
    with storage.connection() as db:
        observed={r['id']:json.loads(r['data']) for r in db.sa.execute(select(observations).where(observations.c.run_id==plan['run_id'])).mappings()}
    for leg in legs:
        source=observed.get(leg['source_id'],{})
        supplied=options.source_references.get(leg['source_id'],'').strip()
        require(not source.get('bank_reference') or not supplied or supplied==source['bank_reference'],'An imported bank reference cannot be replaced with a different reference.')
        reference=source.get('bank_reference') or supplied
        pending=source.get('pending_observation') or {}
        if not reference and pending.get('source_pending_id'):reference='pending:'+str(pending['source_pending_id'])
        require(bool(reference) and len(reference)<=200,'Each bank entry needs its stable bank transaction reference. Reuse the same reference across revised exports.')
        binding=bindings[leg['company_id']]
        stable=digest([binding['environment'],binding['realm_id'],leg['bank_account_id'],reference])
        facts={'date':leg['date'],'cents':leg['cents'],'currency':leg['currency'],'environment':binding['environment'],'realm_id':binding['realm_id']}
        references[stable]={'leg':leg,'reference':reference,'facts':facts}
        aliases.append({'id':digest([binding['environment'],binding['realm_id'],leg['company_id'],leg['source_id']]),'identity_id':stable,'source_id':leg['source_id'],'company_id':leg['company_id']})
    require(len(references)==len(legs),'Every distinct bank entry needs a distinct reference, including equal-looking transactions.')
    require(options.identities_confirmed and len(options.reason)>=10,'Confirm the bank references and explain the accounting treatment.')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db);storage.lock_run(db,plan['run_id'])
        _,_,_,_,current=snapshot(storage,plan,user)
        require(digest(current)==digest(approval),'Approval, mappings or policy changed during configuration.')
        current_record=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identifier)).mappings().one()
        require(current_record['revision']==options.expected_revision,'Another user updated this plan. Refresh.')
        states=set(db.sa.execute(select(posting_operations.c.status).where(posting_operations.c.intent_id==identifier)).scalars())
        require(not states-{'planned','superseded','failed','confirmed'} and (repair or 'confirmed' not in states),'This intent has an uncertain or completed operation. Recover it instead of replacing it.')
        owners=set()
        for stable,item in references.items():
            old=db.sa.execute(select(posting_identities).where(posting_identities.c.id==stable)).mappings().first()
            if old:
                require(json.loads(old['facts'])==item['facts'],'A bank reference was reused with different bank facts. Resolve it before posting.')
                owners.add(old['intent_id'])
            else:
                # Equal-looking transactions are not merged. A Manager must
                # explicitly distinguish them when assigning another reference.
                lookalikes=db.sa.execute(select(posting_identities).where(posting_identities.c.bank_account_id==item['leg']['bank_account_id'],posting_identities.c.facts==encoded(item['facts']))).mappings().all()
                require(not lookalikes or options.distinct_transactions_confirmed,'An equal-looking bank entry has another saved reference. Resolve its identity, or explicitly confirm these are distinct transactions.')
        require(len(owners)<=1,'These bank entries are reserved by different existing intents.')
        target=next(iter(owners),identifier)
        if target!=identifier:
            old_plan=read_plan(storage,target)
            old_states=set(db.sa.execute(select(posting_operations.c.status).where(posting_operations.c.intent_id==target)).scalars())
            require(len(owners)==1 and all(db.sa.execute(select(posting_identities.c.id).where(posting_identities.c.id==stable)).first() for stable in references),'A source is already reserved by a different pairing.')
            for alias in aliases:
                old_alias=db.sa.execute(select(posting_aliases).where(posting_aliases.c.id==alias['id'])).mappings().first()
                require(not old_alias or old_alias['identity_id']==alias['identity_id'],'A source alias cannot be reassigned to a different bank identity.')
                if not old_alias:db.sa.execute(posting_aliases.insert().values(**alias,created=now()))
            if old_states-{'planned','superseded','failed'}:
                event(db,'posting.identity_reused','transfer',plan['run_id']+':'+plan['source_id'],details={'plan_id':target,'qbo_write':False})
                old_plan['alias_source_ids']=[t['source_id'] for t in legs]
                return old_plan
            db.sa.execute(posting_intents.update().where(posting_intents.c.id==identifier).values(status='superseded',updated=now()))
            db.sa.execute(posting_operations.update().where(posting_operations.c.intent_id==identifier).values(status='superseded'))
        existing=db.sa.execute(select(posting_intents).where(posting_intents.c.id==target)).mappings().one()
        for operation in operations:
            if operation.get('target_id'):
                receipt=db.sa.execute(select(posting_receipts).where(posting_receipts.c.environment==operation['environment'],posting_receipts.c.realm_id==operation['realm_id'],posting_receipts.c.entity_type==operation['entity_type'],posting_receipts.c.qbo_id==operation['target_id'])).mappings().first()
                require(not receipt or receipt['intent_id']==target,'This QBO entry is already verified for different bank identities. Reuse the original references for the same transaction; distinct transactions require separate accounting entries.')
        revision=existing['revision']+1
        plan.update(id=target,revision=revision,status='ready',executable=True,candidate_id=approval['candidate_id'],operations=operations,
                    configured_by=user['id'],reason=options.reason,checked_at=now(),approval_hash=digest(approval),limitations=[],
                    source_identities=list(references),group_representation_confirmed=options.group_representation_confirmed)
        plan['human_input']=review.get('entry_descriptions_edited',False) or any(o.get('human_input') for o in operations)
        by_source={item['leg']['source_id']:item['reference'] for item in references.values()}
        for statement in plan['statement_dates']:statement['bank_reference']=by_source[statement['source_id']]
        db.sa.execute(posting_operations.update().where(posting_operations.c.intent_id==target,posting_operations.c.status.in_(('planned','failed'))).values(status='superseded'))
        for stable,item in references.items():
            if not db.sa.execute(select(posting_identities.c.id).where(posting_identities.c.id==stable)).first():
                db.sa.execute(posting_identities.insert().values(id=stable,company_id=item['leg']['company_id'],bank_account_id=item['leg']['bank_account_id'],reference=item['reference'],facts=encoded(item['facts']),intent_id=target,created=now()))
        for alias in aliases:
            old_alias=db.sa.execute(select(posting_aliases).where(posting_aliases.c.id==alias['id'])).mappings().first()
            require(not old_alias or old_alias['identity_id']==alias['identity_id'],'Source identity cannot be reassigned.')
            if not old_alias:db.sa.execute(posting_aliases.insert().values(**alias,created=now()))
        for operation in operations:
            if operation['status']=='confirmed':continue
            operation['id']=uuid.uuid4().hex
            db.sa.execute(posting_operations.insert().values(id=operation['id'],intent_id=target,revision=revision,company_id=operation['company_id'],environment=operation['environment'],realm_id=operation['realm_id'],
                action=operation['action'],status='planned',request_id=str(uuid.uuid4()),payload_hash=digest(operation['payload']),data=encoded({'approval':approval,**operation}),created=now()))
        plan['confirmation_hash']=digest([{'id':o['id'],'payload':o['payload'],'baseline':o['baseline_hash'],'action':o['action']} for o in operations])
        db.sa.execute(posting_intents.update().where(posting_intents.c.id==target).values(run_id=plan['run_id'],source_id=plan['source_id'],approval_version=plan['approval_version'],revision=revision,status='ready',plan=encoded(plan),approval_hash=digest(approval),updated=now()))
        event(db,'posting.plan_configured','transfer',plan['run_id']+':'+plan['source_id'],details={'plan_id':target,'revision':revision,'reason':options.reason,'actions':[o['action'] for o in operations],'qbo_write':False})
    return plan


def verify_record(operation,record,link=False):
    require(effects(operation['entity_type'],record)==operation['expected_effects'],'QBO ledger effects differ from the approved operation.')
    require(record.get('TxnDate')==operation['accounting_date'],'QBO accounting date differs from the approved date.')
    require((record.get('CurrencyRef') or {}).get('value',operation['home_currency'])==operation['currency'],'QBO currency differs from the approved currency.')
    if not link:
        payload=operation['payload']
        if 'PrivateNote' in payload:require(record.get('PrivateNote')==payload['PrivateNote'],'QBO Transfer memo differs from the approved memo.')
        if 'Line' in payload:
            # QBO may assign new line IDs on creation. Validate every requested
            # line and its complete accounting detail without inventing links.
            remaining=list(record.get('Line',[]))
            for expected in payload['Line']:
                keys=('Amount','Description','DetailType','JournalEntryLineDetail','AccountBasedExpenseLineDetail','DepositLineDetail')
                wanted={k:expected[k] for k in keys if k in expected}
                def same(actual):
                    for key,value in wanted.items():
                        if key=='Amount':
                            if cents(actual.get(key))!=cents(value):return False
                        elif isinstance(value,dict):
                            # QBO enriches AccountRef with account names.
                            for field,entry in value.items():
                                got=(actual.get(key) or {}).get(field)
                                if isinstance(entry,dict):
                                    if not isinstance(got,dict) or any(got.get(k)!=v for k,v in entry.items()):return False
                                elif got!=entry:return False
                        elif actual.get(key)!=value:return False
                    return True
                found=next((i for i,line in enumerate(remaining) if same(line)),None)
                require(found is not None,'QBO lines/descriptions differ from the approved operation.')
                remaining.pop(found)
            require(not remaining,'QBO returned unexpected accounting lines.')


def execution_policy(storage,plan,user):
    with storage.connection() as db:
        current=db.sa.execute(select(users).where(users.c.id==user['id'])).mappings().first()
    require(current and current['status']=='active' and current['role'] in ('manager','developer'),'An active Manager must execute accounting operations.',403)
    row,review,legs,bindings,approval=snapshot(storage,plan,user)
    if digest(approval)!=plan['approval_hash']:
        recovery=plan['status'] in ('partial','uncertain','executing')
        with storage.connection() as db:
            original=db.sa.execute(select(posting_operations.c.data).where(posting_operations.c.id==plan['operations'][0]['id'])).scalar_one()
        require(recovery and approval_basis(approval)==approval_basis(json.loads(original)['approval']),'Approval, policy or mappings changed. An unstarted plan must be configured again; a partial operation needs review.')
    policy={**DEFAULT_POLICY,**workspace(storage,'posting_policy',{})['value']}
    amount=max(max(sum(-t['cents'] for t in legs if t['company_id']==company and t['cents']<0),sum(t['cents'] for t in legs if t['company_id']==company and t['cents']>0)) for company in bindings)
    allowance=json.loads(current['team_details'] or '{}')
    require(allowance.get('posting_mode','none') in ('limited','unlimited'),'Grant this Manager a posting allowance in Team access before execution.',403)
    if allowance.get('posting_mode')=='limited':
        require(allowance.get('posting_limit_cents') is not None and amount<=allowance['posting_limit_cents'] and all(t['currency']==allowance.get('posting_currency') for t in legs),'Posting exceeds this Manager\'s amount or currency allowance.',403)
    if policy.get('second_approval') or amount>policy.get('approval_limit_cents',5000000):
        with storage.connection() as db:
            events=db.sa.execute(select(audit_events).where(audit_events.c.action=='review.saved',audit_events.c.entity_id==plan['source_id']).order_by(audit_events.c.time.desc())).mappings()
            actor=next((e['actor_id'] for e in events if json.loads(e['details'] or '{}').get('run_id')==plan['run_id'] and json.loads(e['after_data'] or '{}').get('version')==plan['approval_version']),None)
        require(actor and actor!=user['id'],'A different Manager must provide the second approval for this operation.',403)
    return legs,bindings


def check_before_write(storage,binding,legs,saved,operation):
    """Read-only checks an unstarted operation must pass immediately before writing."""
    close,home=preferences(storage,saved['company_id'])
    require(operation['action']=='link' or not close or operation['accounting_date']>close,'QuickBooks books closed after the preview.')
    check=preflight(storage,binding,legs,{},home_currency=home,accounting_date=operation['accounting_date'])
    require(check['evidence']['complete'],'Ledger preflight is incomplete; execution is blocked.')
    require(entries(check['evidence'])==entries(operation['evidence']),'QBO ledger changed after the preview. Refresh before posting.')
    require(operation['action']!='create' or entries(check['evidence'],'nearby')<=entries(operation['evidence'],'nearby'),'QBO ledger changed after the preview. Refresh before posting.')
    if operation['baseline']:
        live=entity_read(storage,saved['company_id'],operation['entity_type'],str(operation['baseline']['Id']))
        require(digest(live)==operation['baseline_hash'],'The existing entry or SyncToken changed. Refresh the correction preview.')


def entries(evidence,kind='candidates'):
    return {(c['entity_type'],c['qbo_id'],c['sync_token']) for c in evidence.get(kind,[])}


def earlier_attempt_absent(storage,binding,legs,saved,operation):
    """Prove an earlier unknown attempt left no trace before calling it failed."""
    try:
        if operation['baseline']:
            live=entity_read(storage,saved['company_id'],operation['entity_type'],str(operation['baseline']['Id']))
            return digest(live)==operation['baseline_hash']
        _,home=preferences(storage,saved['company_id'])
        evidence=preflight(storage,binding,legs,{},home_currency=home,accounting_date=operation['accounting_date'])['evidence']
        return evidence['complete'] and entries(evidence)<=entries(operation['evidence'])
    except Exception:return False


def execute(storage,identifier,body,user):
    plan=read_plan(storage,identifier)
    require(plan.get('candidate_id') and plan.get('confirmation_hash'),'Configure the accounting operations first.')
    require(body.expected_revision==plan['revision'] and body.confirmation_hash==plan['confirmation_hash'],'The accounting preview changed. Refresh before confirming.')
    legs,bindings=execution_policy(storage,plan,user)
    require(all(o.get('status')=='confirmed' or o['action']=='link' or o.get('verification_only') or api.write_enabled(o['environment']) for o in plan['operations']),'QBO writes are disabled for an affected environment. Configure the server write guards first.',403)
    with storage.connection() as db:
        unstarted=[dict(r) for r in db.sa.execute(select(posting_operations).where(posting_operations.c.id.in_([o['id'] for o in plan['operations']]))).mappings()]
    # Two QBO companies cannot commit together, so every company must pass its
    # checks before the first one is written. Recovery of a started plan skips this.
    checked_together=len(unstarted)>1 and all(r['status'] in ('planned','failed') for r in unstarted)
    if checked_together:
        for saved in unstarted:check_before_write(storage,bindings[saved['company_id']],legs,saved,json.loads(saved['data']))
    for position,original in enumerate(plan['operations']):
        execution_policy(storage,plan,user)
        # Confirmed operations are never repeated, even after another realm failed.
        with storage.connection() as db:
            saved=db.sa.execute(select(posting_operations).where(posting_operations.c.id==original['id'])).mappings().one()
        if saved['status']=='confirmed':continue
        operation=json.loads(saved['data'])
        require(digest(operation['payload'])==saved['payload_hash'],'Persisted operation payload changed; execution is blocked.')
        require(saved['status'] in ('planned','failed','uncertain','executing'),'Operation is not executable.')
        if saved['status'] in ('uncertain','executing'):require(body.retry,'Use explicit recovery for an uncertain operation; its saved request ID will be reused.')
        if saved['status'] in ('uncertain','executing') and not operation.get('response_id') and operation['action']!='link':
            close,_=preferences(storage,saved['company_id'])
            require(not close or operation['accounting_date']>close,'QuickBooks books are now closed. Resolve the existing QBO identity instead of replaying a possibly new write.')
        # Fresh preflight before each unstarted operation. A retry replays the
        # original write and verifies it instead of proposing another create.
        if saved['status'] in ('planned','failed'):
            if not (checked_together and position==0):
                try:check_before_write(storage,bindings[saved['company_id']],legs,saved,operation)
                except HTTPException:
                    if position:refresh_status(storage,identifier)  # Show the first company's saved result.
                    raise
        claim=uuid.uuid4().hex;realm_key=digest([saved['environment'],saved['realm_id']]);started=now()
        with storage.connection(immediate=True) as db:
            storage.lock_admin(db);storage.lock_run(db,plan['run_id'])
            execution_policy(storage,plan,user)
            latest=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identifier)).mappings().one()
            require(latest['revision']==body.expected_revision,'Plan changed before execution.')
            live_op=db.sa.execute(select(posting_operations).where(posting_operations.c.id==saved['id']).with_for_update()).mappings().one()
            if live_op['status']=='confirmed':continue
            require(live_op['status'] not in ('uncertain','executing') or body.retry,'An operation became uncertain concurrently; use explicit recovery.')
            lease=db.sa.execute(select(posting_realm_locks).where(posting_realm_locks.c.id==realm_key)).mappings().first()
            require(not lease or lease['expires']<started,'Another QBO operation is in flight for this company. Wait before retrying.')
            if lease:db.sa.execute(delete(posting_realm_locks).where(posting_realm_locks.c.id==realm_key))
            db.sa.execute(posting_realm_locks.insert().values(id=realm_key,operation_id=saved['id'],claim=claim,expires=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()))
            operation['claim']=claim;operation['started_at']=started
            db.sa.execute(posting_operations.update().where(posting_operations.c.id==saved['id']).values(status='executing',data=encoded(operation)))
            attempt_id=uuid.uuid4().hex
            db.sa.execute(posting_attempts.insert().values(id=attempt_id,operation_id=saved['id'],outcome='started',details=encoded({'request_id':saved['request_id'],'claim':claim}),created=started))
            db.sa.execute(posting_intents.update().where(posting_intents.c.id==identifier).values(status='executing',updated=started))
        outcome='confirmed';error=None;correlation=None;record=None
        try:
            if operation['action']=='link':
                record=entity_read(storage,saved['company_id'],operation['entity_type'],str(operation['baseline']['Id']))
                require(digest(record)==operation['baseline_hash'],'Existing entry changed since the approved linking preview.')
            elif operation.get('response_id') and saved['status'] in ('uncertain','executing'):
                record=entity_read(storage,saved['company_id'],operation['entity_type'],operation['response_id'])
            else:
                response,correlation=api.write(storage,saved['company_id'],operation['entity_type'],operation['payload'],saved['request_id'],operation)
                operation['response_id']=str(response['Id'])
                # Save the returned identity before performing the verification read.
                with storage.connection(immediate=True) as db:db.sa.execute(posting_operations.update().where(posting_operations.c.id==saved['id']).values(data=encoded(operation)))
                record=entity_read(storage,saved['company_id'],operation['entity_type'],str(response['Id']))
            verify_record(operation,record,operation['action']=='link')
        except api.WriteError as exc:
            outcome='uncertain' if exc.uncertain else 'failed';error=str(exc);correlation=exc.correlation_id
            # This refusal describes only the retry. The earlier attempt may have
            # reached QBO, so it keeps its recovery state unless proven absent.
            if outcome=='failed' and saved['status'] in ('uncertain','executing') and not (
                    exc.rejected and earlier_attempt_absent(storage,bindings[saved['company_id']],legs,saved,operation)):
                outcome='uncertain';error+=' The earlier attempt may already exist in QuickBooks, so it still needs recovery.'
        except HTTPException as exc:
            outcome='failed' if operation['action']=='link' else 'uncertain';error=str(exc.detail)
        except Exception:
            outcome='uncertain';error='Operation could not be verified. Recover the saved operation with its original request identity.'
        with storage.connection(immediate=True) as db:
            storage.lock_admin(db)
            lease=db.sa.execute(select(posting_realm_locks).where(posting_realm_locks.c.id==realm_key)).mappings().first()
            require(lease and lease['claim']==claim,'Execution lease changed. The saved operation needs recovery.')
            if outcome=='confirmed':
                conflict=db.sa.execute(select(posting_receipts).where(posting_receipts.c.environment==saved['environment'],posting_receipts.c.realm_id==saved['realm_id'],posting_receipts.c.entity_type==operation['entity_type'],posting_receipts.c.qbo_id==str(record['Id']))).mappings().first()
                if conflict and conflict['intent_id']!=identifier:outcome='uncertain';error='This QBO entity is already reserved by another verified intent. Resolve its identity.'
                else:
                    receipt={'qbo_id':str(record['Id']),'sync_token':str(record['SyncToken']),'accounting_date':operation['accounting_date'],
                             'effects':operation['expected_effects'],'correlation_id':correlation,'bank_feed_status':'requires_qbo_ui_matching'}
                    if not conflict:db.sa.execute(posting_receipts.insert().values(operation_id=saved['id'],intent_id=identifier,environment=saved['environment'],realm_id=saved['realm_id'],entity_type=operation['entity_type'],qbo_id=str(record['Id']),kind=operation['action'],data=encoded(receipt),verified_at=now()))
            operation['last_error']=error
            db.sa.execute(posting_operations.update().where(posting_operations.c.id==saved['id']).values(status=outcome,data=encoded(operation)))
            db.sa.execute(posting_attempts.update().where(posting_attempts.c.id==attempt_id).values(outcome=outcome,details=encoded({'request_id':saved['request_id'],'error':error,'correlation_id':correlation,'qbo_id':str(record['Id']) if record else operation.get('response_id')})))
            db.sa.execute(delete(posting_realm_locks).where(posting_realm_locks.c.id==realm_key,posting_realm_locks.c.claim==claim))
            event(db,'posting.'+outcome,'transfer',plan['run_id']+':'+plan['source_id'],details={'plan_id':identifier,'operation_id':saved['id'],'company':operation['company'],'kind':operation['action'],'error':error,'qbo_id':str(record['Id']) if record else None})
        if outcome!='confirmed':break
    return refresh_status(storage,identifier)


def refresh_status(storage,identifier):
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        plan=read_plan(storage,identifier)
        if not plan.get('confirmation_hash'):return plan
        rows=list(db.sa.execute(select(posting_operations).where(posting_operations.c.id.in_([o['id'] for o in plan['operations']]))).mappings())
        receipts={r['operation_id']:{**json.loads(r['data']),'kind':r['kind'],'verified_at':r['verified_at']} for r in db.sa.execute(select(posting_receipts).where(posting_receipts.c.intent_id==identifier)).mappings()}
        for operation in plan['operations']:
            saved=next(r for r in rows if r['id']==operation['id']);data=json.loads(saved['data'])
            operation.update(status=saved['status'],last_error=data.get('last_error'),receipt=receipts.get(saved['id']))
        states={r['status'] for r in rows}
        complete=states=={'confirmed'}
        plan['status']=('posted' if any(receipts.get(r['id'],{}).get('kind')!='link' for r in rows) else 'linked') if complete else 'partial' if 'confirmed' in states else 'uncertain' if 'uncertain' in states or 'executing' in states else 'failed' if 'failed' in states else 'ready'
        if not plan.get('approval_current') and states<={'planned'}:plan['status']='stale'
        plan['executable']=not complete
        db.sa.execute(posting_intents.update().where(posting_intents.c.id==identifier).values(status=plan['status'],plan=encoded(plan),updated=now()))
    return plan


def annotations(storage,source_ids):
    if not source_ids:return {}
    result={};source_ids=list(set(source_ids))
    with storage.connection() as db:
        for offset in range(0,len(source_ids),500):
            rows=db.sa.execute(select(posting_aliases.c.source_id,posting_aliases.c.identity_id,posting_identities.c.company_id,posting_identities.c.facts,posting_intents.c.id,posting_intents.c.status,posting_intents.c.plan,qbo_connections.c.environment,qbo_connections.c.realm_id)
                .join(posting_identities,posting_aliases.c.identity_id==posting_identities.c.id).join(posting_intents,posting_identities.c.intent_id==posting_intents.c.id)
                .join(qbo_connections,qbo_connections.c.company_id==posting_identities.c.company_id)
                .where(posting_aliases.c.source_id.in_(source_ids[offset:offset+500]))).mappings()
            for r in rows:
                facts=json.loads(r['facts'])
                if (facts['environment'],facts['realm_id'])!=(r['environment'],r['realm_id']):continue
                plan=json.loads(r['plan'])
                own=next((o for o in plan.get('operations',[]) if o['company_id']==r['company_id']),{})
                source_status='linked' if r['status']=='posted' and (own.get('receipt') or {}).get('kind')=='link' else r['status']
                result[(r['company_id'],r['source_id'])]={'plan_id':r['id'],'status':r['status'],'source_status':source_status,'identity_id':r['identity_id'],'identity_facts':facts,'human_input':plan.get('human_input',False),
                    'receipts':[{**o['receipt'],**{key:o[key] for key in ('company_id','company','entity_type','environment','realm_id')}} for o in plan.get('operations',[]) if o.get('receipt')]}
    return result


def find_plan(storage,run_id,source_id):
    from ..database import companies
    run=storage.get_run(run_id)
    require(run is not None,'Matching run not found.',404)
    result=storage.result(run)
    row=next((r for r in result['rows'] if r['sourceId']==source_id),None)
    require(row is not None,'Source bank entry not found.',404)
    ids=[row['sourceId'],row.get('counterpartId')]
    found=annotations(storage,list(filter(None,ids)))
    with storage.connection() as db:
        company_id=db.sa.execute(select(companies.c.id).where(companies.c.code==row['company'])).scalar_one_or_none()
        existing=found.get((company_id,source_id))
        if existing:return read_plan(storage,existing['plan_id'])
        binding=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==company_id)).mappings().first()
        candidates=db.sa.execute(select(posting_intents).where(posting_intents.c.run_id==run_id,posting_intents.c.source_id.in_(list(filter(None,ids)))).order_by(posting_intents.c.updated.desc())).mappings()
        record=next((r['id'] for r in candidates if not binding or all((o['environment'],o['realm_id'])==(binding['environment'],binding['realm_id']) for o in json.loads(r['plan'])['operations'] if o['company_id']==company_id)),None)
    return read_plan(storage,record) if record else None


def annotate_result(storage,result):
    from ..database import companies
    found=annotations(storage,list({r['sourceId'] for r in result['rows']}))
    if not found:return result
    with storage.connection() as db:ids=dict(db.sa.execute(select(companies.c.code,companies.c.id)).all())
    for row in result['rows']:
        posting=found.get((ids.get(row['company']),row['sourceId']))
        if posting:
            row['qboPosting']=posting
            row['postingApproved']=posting['source_status']=='posted' and bool(posting['receipts'])
    return result


def reserve_known_observations(storage,transactions,run_id):
    """Exact bank references carry receipts across exports before new matching.

    Completed/in-flight membership is excluded from new candidate selection,
    while every original observation remains in the register and result view.
    """
    from ..database import companies,accounts
    found=annotations(storage,[t['id'] for t in transactions])
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        banks={(r['code'],r['last_four']):dict(r) for r in db.sa.execute(select(accounts.c.id,accounts.c.company_id,accounts.c.last_four,companies.c.code,qbo_connections.c.environment,qbo_connections.c.realm_id)
            .join(companies,companies.c.id==accounts.c.company_id).join(qbo_connections,qbo_connections.c.company_id==companies.c.id)).mappings()}
        for transaction in transactions:
            bank=banks.get((transaction['company'],transaction['account']))
            if not bank:continue
            source_id=transaction['id'];known=found.get((bank['company_id'],source_id))
            if known:
                facts={'date':str(transaction['date']),'cents':transaction['cents'],'currency':transaction.get('currency',''),'environment':bank['environment'],'realm_id':bank['realm_id']}
                require(known['identity_facts']==facts,'A bank observation changed after its accounting identity was recorded.')
            reference=transaction.get('bank_reference')
            if not known and reference:
                stable=digest([bank['environment'],bank['realm_id'],bank['id'],reference])
                identity=db.sa.execute(select(posting_identities).where(posting_identities.c.id==stable)).mappings().first()
                if identity:
                    facts={'date':str(transaction['date']),'cents':transaction['cents'],'currency':transaction.get('currency',''),'environment':bank['environment'],'realm_id':bank['realm_id']}
                    require(json.loads(identity['facts'])==facts,'A stable bank reference has changed amount, date or currency. Resolve that bank identity before matching.')
                    intent=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identity['intent_id'])).mappings().one()
                    known={'status':intent['status']}
                    alias_id=digest([bank['environment'],bank['realm_id'],bank['company_id'],source_id])
                    alias=db.sa.execute(select(posting_aliases).where(posting_aliases.c.id==alias_id)).mappings().first()
                    require(not alias or alias['identity_id']==stable,'A source observation is already assigned to another bank identity.')
                    if not alias:
                        db.sa.execute(posting_aliases.insert().values(id=alias_id,identity_id=stable,source_id=source_id,company_id=bank['company_id'],created=now()))
                        event(db,'posting.identity_reused','transfer',run_id+':'+source_id,details={'plan_id':identity['intent_id'],'bank_reference':reference,'qbo_write':False})
            if known and known['status'] in ('posted','linked','partial','uncertain','executing'):
                transaction['posting_reserved']=True


def discard(storage,identifier,revision,reason,user):
    require(user['role'] in ('manager','developer'),'A Manager must discard an unsubmitted draft.',403)
    plan=read_plan(storage,identifier)
    require(plan['revision']==revision and len(reason.strip())>=10,'Refresh the plan and supply the reason for discarding it.')
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        current=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identifier)).mappings().one()
        require(current['revision']==revision,'Plan changed before discard.')
        states=set(db.sa.execute(select(posting_operations.c.status).where(posting_operations.c.intent_id==identifier)).scalars())
        require(not states-{'planned','failed','superseded'},'A submitted, uncertain or verified operation cannot be discarded.')
        require(not db.sa.execute(select(posting_receipts.c.operation_id).where(posting_receipts.c.intent_id==identifier)).first(),'Verified receipts must be preserved.')
        identities=list(db.sa.execute(select(posting_identities.c.id).where(posting_identities.c.intent_id==identifier)).scalars())
        db.sa.execute(delete(posting_aliases).where(posting_aliases.c.identity_id.in_(identities)))
        db.sa.execute(delete(posting_identities).where(posting_identities.c.intent_id==identifier))
        db.sa.execute(delete(posting_source_links).where(posting_source_links.c.intent_id==identifier))
        db.sa.execute(posting_operations.update().where(posting_operations.c.intent_id==identifier).values(status='superseded'))
        plan.update(status='discarded',executable=False);plan.pop('confirmation_hash',None)
        db.sa.execute(posting_intents.update().where(posting_intents.c.id==identifier).values(status='discarded',plan=encoded(plan),updated=now()))
        event(db,'posting.draft_discarded','transfer',plan['run_id']+':'+plan['source_id'],details={'plan_id':identifier,'reason':reason,'qbo_write':False})
    return plan


def resolve_existing(storage,identifier,body,user):
    """Resolve uncertainty by reading an explicit identity, never by creating.

    A write is attributed to this app only when its returned ID was persisted.
    Otherwise this records a verified existing link, not an invented write receipt.
    """
    require(user['role'] in ('manager','developer'),'A Manager must resolve an accounting identity.',403)
    plan=read_plan(storage,identifier)
    require(plan['revision']==body.expected_revision and plan.get('confirmation_hash')==body.confirmation_hash,'The saved preview changed.')
    require(body.identity_confirmed,'Confirm the exact QBO entry against the bank references and saved preview.')
    require(body.operation_id in {o.get('id') for o in plan['operations']},'Operation is outside this posting plan.',404)
    with storage.connection() as db:
        saved=db.sa.execute(select(posting_operations).where(posting_operations.c.id==body.operation_id)).mappings().one()
        connection=db.sa.execute(select(qbo_connections).where(qbo_connections.c.company_id==saved['company_id'])).mappings().first()
    require(connection and connection['status']=='connected' and (connection['environment'],connection['realm_id'])==(saved['environment'],saved['realm_id']),'Reconnect the original QBO company before verifying its entity.')
    operation=json.loads(saved['data'])
    require(saved['status'] in ('uncertain','executing','confirmed'),'Only an uncertain operation can be resolved this way.')
    require(digest(operation['payload'])==saved['payload_hash'],'The persisted accounting payload changed.')
    if operation.get('response_id'):require(operation['response_id']==body.qbo_id,'Use the QBO ID actually returned by this operation.')
    with storage.connection() as db:
        lease=db.sa.execute(select(posting_realm_locks).where(posting_realm_locks.c.operation_id==body.operation_id,posting_realm_locks.c.expires>now())).first()
    require(not lease,'An accounting request is still in flight. Wait for its outcome before resolving it.')
    record=entity_read(storage,saved['company_id'],operation['entity_type'],body.qbo_id)
    verify_record(operation,record,operation['action']=='link')
    kind=operation['action'] if operation.get('response_id') else 'link'
    receipt={'qbo_id':body.qbo_id,'sync_token':str(record['SyncToken']),'accounting_date':operation['accounting_date'],'effects':operation['expected_effects'],
             'bank_feed_status':'requires_qbo_ui_matching','resolution':'verified_returned_id' if operation.get('response_id') else 'manual_existing_identity','reason':body.reason}
    with storage.connection(immediate=True) as db:
        storage.lock_admin(db)
        actor=db.sa.execute(select(users).where(users.c.id==user['id'])).mappings().first()
        require(actor and actor['status']=='active' and actor['role'] in ('manager','developer'),'An active Manager must confirm the identity.',403)
        intent=db.sa.execute(select(posting_intents).where(posting_intents.c.id==identifier)).mappings().one()
        require(intent['revision']==body.expected_revision,'The posting plan changed during verification.')
        current=db.sa.execute(select(posting_operations).where(posting_operations.c.id==body.operation_id).with_for_update()).mappings().one()
        require(current['status'] in ('uncertain','executing','confirmed'),'Operation changed during verification.')
        lease=db.sa.execute(select(posting_realm_locks).where(posting_realm_locks.c.operation_id==body.operation_id,posting_realm_locks.c.expires>now())).first()
        require(not lease,'A request started concurrently. Wait for its result.')
        existing=db.sa.execute(select(posting_receipts).where(posting_receipts.c.environment==saved['environment'],posting_receipts.c.realm_id==saved['realm_id'],posting_receipts.c.entity_type==operation['entity_type'],posting_receipts.c.qbo_id==body.qbo_id)).mappings().first()
        require(not existing or existing['operation_id']==body.operation_id,'This QBO identity is already verified for another operation.')
        if not existing:
            require(current['status']!='confirmed','A confirmed operation cannot be assigned a different QBO identity.')
            db.sa.execute(posting_receipts.insert().values(operation_id=body.operation_id,intent_id=identifier,environment=saved['environment'],realm_id=saved['realm_id'],entity_type=operation['entity_type'],qbo_id=body.qbo_id,kind=kind,data=encoded(receipt),verified_at=now()))
        operation['last_error']=None;operation['resolved_qbo_id']=body.qbo_id
        db.sa.execute(posting_operations.update().where(posting_operations.c.id==body.operation_id).values(status='confirmed',data=encoded(operation)))
        db.sa.execute(delete(posting_realm_locks).where(posting_realm_locks.c.operation_id==body.operation_id))
        db.sa.execute(posting_attempts.insert().values(id=uuid.uuid4().hex,operation_id=body.operation_id,outcome='resolved_existing',details=encoded({'qbo_id':body.qbo_id,'reason':body.reason,'write_attributed':kind!='link'}),created=now()))
        event(db,'posting.identity_resolved','transfer',plan['run_id']+':'+plan['source_id'],details={'plan_id':identifier,'qbo_id':body.qbo_id,'reason':body.reason,'write_attributed':kind!='link','qbo_write':False})
    return refresh_status(storage,identifier)
