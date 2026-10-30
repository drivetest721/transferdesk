def pair_priority(p):
    a,b=by_id[p['a']],by_id[p['b']]
    ar,_=bank_transfer_references(a['description'],a['cents'])
    br,_=bank_transfer_references(b['description'],b['cents'])
    historical=any(historical_targets(t)[0] or historical_targets(t)[1] for t in (a,b))
    if existing_qbo_match_corroborated(a,b):return 100
    if cross_company_corroborated(a,b):return 90
    base=50 if ar and br else 30 if ar or br else 20 if historical else 10
    # Recorded dates only break ties when accounts and amounts agree too; no raw same-day shortcut.
    if ar and br and historical_pair_allowed(a,b):
        base+=int(historical_match_support(a,b))+int(historical_match_support(b,a))
    return base


def pair_confidence(a,b,unique):
    """Transparent evidence score; not an estimated probability of correctness."""
    ar,ad=bank_transfer_references(a['description'],a['cents'])
    br,bd=bank_transfer_references(b['description'],b['cents'])
    if ad or bd or (ar and b['account'] not in ar) or (br and a['account'] not in br):return 0,['Conflicting account reference']
    days=abs((a['date']-b['date']).days)
    if a['cents']!=-b['cents'] or days>DATE_WINDOW_DAYS:return 0,['Amount/date rule failed']
    ownership=all(t.get('ownership_verified',False) and len(verified_bank_owners[t['account']])==1 for t in (a,b))
    history_a=bool(categorized_evidence.get(a['id']));history_b=bool(categorized_evidence.get(b['id']))
    score=25+(15 if days==0 else 12 if days==1 else 10)+(10 if ownership else 5)
    score+=30 if ar and br else 20 if ar or br else 15 if any(historical_targets(t)[0] or historical_targets(t)[1] for t in (a,b)) else 0
    score+=5*history_a+5*history_b+5*(transfer_evidence(a) and transfer_evidence(b))+5*unique
    reasons=['Opposite amount',f'Date gap {days}d','COA ownership checked' if ownership else 'Ownership not fully verified',
             'Reciprocal bank references' if ar and br else 'One-sided bank reference' if ar or br else 'No description bank reference']
    if not (ar and br) and not existing_qbo_match_corroborated(a,b) and not cross_company_corroborated(a,b):score=min(score,85)
    if not ownership:score=min(score,75)
    if not (ar or br) and not any(historical_targets(t)[0] or historical_targets(t)[1] for t in (a,b)):score=min(score,49)
    if not unique:score=min(score,60);reasons.append('Competing counterpart transactions')
    if any(t['duplicate_count']>1 for t in (a,b)):score=min(score,49);reasons.append('Repeated source observations')
    if any(t.get('origin','Raw')!='Raw' for t in (a,b)):score=min(score,75);reasons.append('Categorized-only counterpart; raw month absent')
    if any('inferred' in t.get('direction_basis','').lower() for t in (a,b)):score=min(score,60);reasons.append('Direction inferred; verify')
    if not (a['currency'] and b['currency']):score=min(score,95);reasons.append('Currency not supplied; verify')
    if not historical_pair_allowed(a,b):reasons.append('Bank pair evidence agrees; historical QBO coding needs separate correction')
    elif existing_qbo_match_corroborated(a,b):reasons.append('Existing QBO match corroborated by other account, recorded date and amount on both sides')
    elif cross_company_corroborated(a,b):reasons.append('Referenced bank plus reciprocal company/date/amount/direction accounting evidence')
    return int(score),reasons


def confidence_colour(score):
    return 'C6EFCE' if score>85 else 'FFC7CE' if score<50 else 'FFEB9C'


def build_candidate_review():
    columns=['Date','Transaction','Account Number','Description','Amount','Mapped To']
    owners=defaultdict(set)
    for account,companies in verified_bank_owners.items():owners[account].update(companies)
    for t in transactions:
        if t['account_type']=='Bank' and not owners[t['account']]:owners[t['account']].add(t['company'])
    nodes=defaultdict(list)
    for p in all_pairs:
        if p['decision']=='Rejected' or p['status'].startswith('Eliminated'):continue
        priority=pair_priority(p)
        nodes[p['a']].append((priority,by_id[p['b']],p))
        nodes[p['b']].append((priority,by_id[p['a']],p))
    def best(tid,blocked=None):
        options=[x for x in nodes[tid] if not blocked or x[1]['id'] not in blocked]
        return [x for x in options if x[0]==max(y[0] for y in options)] if options else []
    # Description matches first: reserve only unique, mutually supported reference pairs.
    resolved={};reserved={}
    changed=True
    while changed:
        changed=False
        for a in focus:
            if a['id'] in resolved:continue
            blocked={tid for tid,partner in reserved.items() if partner!=a['id']}
            options=best(a['id'],blocked)
            if len(options)!=1 or a['duplicate_count']>1:continue
            _,b,p=options[0]
            if not bank_identity_support(a,b):continue
            back=best(b['id'],{tid for tid,partner in reserved.items() if partner!=b['id']})
            if len(back)==1 and back[0][1]['id']==a['id']:
                resolved[a['id']]=(b,p);reserved[a['id']]=b['id'];reserved[b['id']]=a['id'];changed=True
    frames={'Interbank':[],'Intercompany':[]};audit=[];omitted=[]
    for a in sorted(focus,key=lambda t:(not bool(bank_transfer_references(t['description'],t['cents'])[0]),t['date'],t['account'],t['source_row'])):
        if a['account_type']!='Bank':continue
        refs,bad=bank_transfer_references(a['description'],a['cents'])
        historical_accounts,historical_companies=historical_targets(a)
        if not transfer_evidence(a) and not refs:continue
        if a['id'] in resolved:
            b,p=resolved[a['id']];options=[(pair_priority(p),b,p)]
        else:
            blocked={tid for tid,partner in reserved.items() if partner!=a['id']}
            options=best(a['id'],blocked)
        companies=set().union(*(owners[acct] for acct in refs)) if refs else historical_companies or ({a['company']} if historical_accounts else {b['company'] for priority,b,p in options})
        if refs and not companies and historical_companies:companies=historical_companies
        if companies=={FOCUS_COMPANY}:sheet='Interbank'
        elif companies and FOCUS_COMPANY not in companies:sheet='Intercompany'
        else:
            omitted.append({'id':a['id'],'account':a['account'],'date':str(a['date']),'description':a['description'],
                            'amount':a['cents']/100,'reason':'Counter-account ownership/classification unavailable; not forced into a sheet'})
            continue
        account_ids=refs or historical_accounts
        known=' / '.join(f'{co} account {acct}' for acct in sorted(account_ids) for co in sorted(owners[acct]) if co in companies)
        if not known:known=', '.join(sorted(companies))+((' account '+', '.join(sorted(account_ids))) if account_ids else '')
        counterpart_details=[];scores=[];all_reasons=[];candidate_ids=[]
        unique=a['id'] in resolved
        for priority,b,p in options:
            score,reasons=pair_confidence(a,b,unique)
            if p['status'].startswith('CONFLICT'):score=0;reasons.append(p['status'])
            scores.append(score);all_reasons.extend(reasons);candidate_ids.append(b['id'])
            counterpart_details.append(f'{b["company"]} account {b["account"]} | {b["date"]:%m/%d/%Y} | {b["cents"]/100:,.2f} | Candidate score {score}%\n{b["description"]}'+
                (f'\nSource: {b["origin"]}; {b["direction_basis"]}' if b.get('origin','Raw')!='Raw' else ''))
        score=max(scores) if scores else 0
        if not options:
            reason='Account identified, but no valid opposite transfer within date window; inspect raw coverage and categorized evidence'
            mapped=f'{known} | Confidence {score}%\n{reason}'
        else:
            label='Reference-supported transaction (review)' if unique else 'Counterpart transaction options (review)'
            reason='; '.join(dict.fromkeys(all_reasons))
            mapped=f'{known} | Confidence {score}% | {label}\n'+'\nOR\n'.join(counterpart_details)+'\nWhy: '+reason
        if bad:mapped+='\nDirection contradicts signed amount; review';score=0
        if len(mapped)>32767:raise ValueError('Too many counterpart details for one Excel cell; tighten verified account mappings before exporting')
        row=[a['date'],'Money out' if a['cents']<0 else 'Money in',a['account'],a['description'],a['cents']/100,mapped]
        frames[sheet].append(row)
        audit.append({'sheet':sheet,'excel_row':len(frames[sheet])+1,'focus_id':a['id'],'account':a['account'],'date':str(a['date']),
                      'description_references':sorted(refs),'identified_companies':sorted(companies),'counterpart_ids':candidate_ids,
                      'unique_supported_match':unique,'confidence':score,'colour':confidence_colour(score),'reasons':reason,
                      'source_file':a['file'],'source_row':a['source_row'],'comment':
                      'Evidence score, NOT measured match probability. No automatic approval.\nFocus source: '+a['file']+':'+str(a['source_row'])+
                      '\nFocus historical actions: '+' | '.join(r['action'] for r in categorized_evidence.get(a['id'],[]))+
                      '\n'+'\n'.join('Counterpart source: '+by_id[tid]['file']+':'+str(by_id[tid]['source_row'])+
                      '\nHistorical actions: '+' | '.join(r['action'] for r in categorized_evidence.get(tid,[])) for tid in candidate_ids)})
    globals()['export_row_audit']=audit
    return {name:pd.DataFrame(values,columns=columns) for name,values in frames.items()},omitted


def excel_safe(value):
    return value if hasattr(value,'year') else value
