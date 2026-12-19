from collections import defaultdict
import hashlib
from pathlib import Path


def include_unmatched_entries(result, transactions):
    """Keep every raw focus-bank entry visible without inventing a transfer identity."""
    represented={r['sourceId'] for r in result['rows']}
    unknown={r['id']:r for r in result.get('unclassified',[])}
    focus=result.get('focus_company') or result.get('summary',{}).get('focus_company')
    for t in transactions:
        if t['company']!=focus or t.get('account_type')!='Bank' or t.get('origin','Raw')!='Raw' or t['id'] in represented:
            continue
        classification=t['id'] in unknown
        reason=('The other bank or company has not been identified reliably. Check the description and registered bank ownership.'
                if classification else 'No sufficient transfer evidence or eligible counterpart was found. This entry is retained for reassessment when more bank data is supplied.')
        result['rows'].append({'id':hashlib.sha256(('Unclassified|'+t['id']+'|missing').encode()).hexdigest()[:24],
            'sourceId':t['id'],'counterpartId':None,'kind':'Unclassified','date':str(t['date']),
            'transaction':'Money out' if t['cents']<0 else 'Money in','company':t['company'],'account':t['account'],
            'description':t['description'],'amount':t['cents']/100,'currency':t.get('currency',''),
            'otherCompany':None,'otherAccount':None,'otherDate':None,'otherDescription':None,'otherAmount':None,
            'score':0,'status':'No match found','reason':reason,'coding':'No counterpart available',
            'matchStatus':'unresolved','existingMapped':False,'postingApproved':False,
            'visibilityOnly':True,'classificationNeeded':classification,
            'provenance':{'source':{'filename':Path(t.get('file','')).name,
                'sheet':t.get('sheet'),'row':t.get('source_row'),'sha256':t.get('file_sha256'),
                'origin':t.get('origin','Raw'),'ownership_verified':t.get('ownership_verified',False)}}})
        represented.add(t['id'])
        if t.get('rules_applied'):
            result['rows'][-1].update(rulesApplied=True,status='Rules applied',
                reason='QBO rule evidence observed. Bypassed interbank and intercompany matching; book posting remains unknown.',
                coding='Bypassed: QBO rule applied',approvalBlocked=True,classificationNeeded=False)
    summary=result.setdefault('summary',{})
    summary['includes_all_bank_entries']=True
    summary['transactions']=len(represented)
    summary['rows']=len(result['rows'])
    from collections import Counter
    summary['statuses']=dict(Counter(r['matchStatus'] for r in result['rows']))
    return result


def status_category(row):
    if row['matchStatus'] in ('account_identified_missing_transaction','unresolved','missing'):
        return 'missing'
    score=round(float(row.get('score') or 0)*100,6)
    if score>=95 and row['matchStatus'] in ('matched','group_matched') and not row.get('approvalBlocked') and not row.get('managerRequired'):
        return 'matched'
    return 'suggested' if score>=75 else 'low_review'


def matches_account(row,account):
    """Filter by bank suffix, or by COMPANY|suffix when companies share a suffix."""
    company,separator,suffix=str(account).rpartition('|')
    return str(row.get('account'))==suffix and (not separator or row.get('company')==company)


def matches_companies(row,from_company='',to_company=''):
    """From is the company money leaves, To the one receiving it, as the Transfers table shows."""
    if not from_company and not to_company:return True
    own=row.get('company');group=row.get('groupReconciliation');outgoing=(row.get('amount') or 0)<0
    if group:other=group['incoming' if outgoing else 'outgoing'][0]['company']
    else:other=row.get('otherCompany') if row.get('otherAmount') is not None else None
    sender,receiver=(own,other) if outgoing else (other,own)
    return (not from_company or sender==from_company) and (not to_company or receiver==to_company)


def shown_row(group,reviews):
    """The reviewed candidate, otherwise the engine's first choice."""
    chosen=(reviews.get(group['id']) or {}).get('candidate_id')
    return next((r for r in group['options'] if r['id']==chosen),group['source'])


def amount_text(amount):
    """Amounts as stored and as displayed, so 1500, 1500.00 and 1,500.00 all match."""
    if amount is None:return ''
    value=float(amount)
    return f'{value:.2f} {value:,.2f}'


def search_text(row):
    return ' '.join([*(str(row.get(k) or '') for k in ('company','account','otherCompany','otherAccount','description','otherDescription')),amount_text(row.get('amount'))]).casefold()


def transaction_groups(result,kind=None,status=None,query='',account=None,month=None,include_rules=False):
    grouped={}
    for row in result['rows']:
        if row.get('rulesApplied') and not include_rules:continue
        key=(row['kind'],row['sourceId'])
        if key not in grouped:grouped[key]={'id':row['sourceId'],'source':row,'options':[]}
        grouped[key]['options'].append(row)
    items=[]
    for group in grouped.values():
        r=group['source']
        status_group=status_category(r)
        if kind and r['kind']!=kind:continue
        if status=='low_review' and status_group not in ('low_review','missing'):continue
        if status=='manual':continue  # Human holds are resolved from saved reviews, not engine scores.
        if status and status not in ('all','low_review','manual') and status_group!=status:continue
        if account and not matches_account(r,account):continue
        if month and not r['date'].startswith(month):continue
        if query and not any(query.strip().casefold() in search_text(x) for x in group['options']):continue
        items.append(group)
    return items
def count_breakdown(result):
    """Disjoint focus-company bank-entry counts, before reciprocal pair grouping."""
    ruled={r['sourceId'] for r in result['rows'] if r.get('rulesApplied')}
    checked=max(0,(result.get('summary') or {}).get('focus_rows',0)-len(ruled))
    unknown={r['id'] for r in result.get('unclassified',[]) if r['id'] not in ruled}
    transfers=len({r['sourceId'] for r in result['rows'] if not r.get('rulesApplied') and not r.get('visibilityOnly') and r['sourceId'] not in unknown})
    unclassified=len(unknown)
    return {'checked':checked,'transfer_entries':transfers,'classification_needed':unclassified,
            'not_selected':max(0,checked-transfers-unclassified)}
