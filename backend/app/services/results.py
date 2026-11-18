from collections import defaultdict


def status_category(row):
    return 'missing' if row['matchStatus'] in ('account_identified_missing_transaction','unresolved') else row['matchStatus']


def transaction_groups(result,kind=None,status=None,query='',account=None,month=None):
    grouped={}
    for row in result['rows']:
        key=(row['kind'],row['sourceId'])
        if key not in grouped:grouped[key]={'id':row['sourceId'],'source':row,'options':[]}
        grouped[key]['options'].append(row)
    items=[]
    for group in grouped.values():
        r=group['source']
        status_group=status_category(r)
        if kind and r['kind']!=kind:continue
        if status and status!='all' and status_group!=status:continue
        if account and r['account']!=account:continue
        if month and not r['date'].startswith(month):continue
        if query and not any(query.casefold() in ' '.join(str(x.get(k) or '') for k in ('description','otherDescription','account','otherAccount','otherCompany','amount')).casefold() for x in group['options']):continue
        items.append(group)
    return items
