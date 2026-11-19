"""Human-readable mention context, resolved only after entity authorization."""
from html import escape
from datetime import date
from sqlalchemy import select
from .database import accounts, companies, customers, users, notification_rules


def details(storage, kind, identifier):
    fields = [('Location', {'bank_account':'Companies & banks / Bank account',
        'company':'Companies & banks / Company', 'customer':'Companies & banks / Customer',
        'transfer':'Transfers / Transfer review', 'user':'Team access',
        'notification_rule':'Notifications / Rule', 'bank_exception':'Intercompany accounts / Exception',
        'workspace':'Settings'}.get(kind, kind))]
    def company(db, company_id):
        row = db.sa.execute(select(companies).where(companies.c.id == company_id)).mappings().first()
        if row:
            customer = db.sa.execute(select(customers.c.name).where(customers.c.id == row['customer_id'])).scalar()
            if customer: fields.append(('Customer', customer))
            fields.append(('Company', row['name']))
    with storage.connection() as db:
        if kind == 'bank_account':
            bank = db.sa.execute(select(accounts).where(accounts.c.id == identifier)).mappings().first()
            if bank:
                company(db, bank['company_id'])
                fields.extend([('Bank',bank['bank_name']),('Account',bank['name']),
                    ('Account ending',bank['last_four']),('Currency',bank['currency'] or 'Not supplied'),
                    ('Account status',bank['status'])])
        elif kind == 'company': company(db, identifier)
        elif kind in ('customer','user','notification_rule'):
            table = {'customer':customers,'user':users,'notification_rule':notification_rules}[kind]
            row = db.sa.execute(select(table).where(table.c.id == identifier)).mappings().first()
            if row: fields.append((kind.replace('_',' ').title(),row.get('display_name') or row.get('name') or 'Not specified'))
        elif kind == 'bank_exception': fields.append(('Exception code',identifier))
    if kind == 'transfer':
        run_id, _, source = identifier.partition(':')
        run = storage.get_run(run_id)
        rows = storage.result(run)['rows'] if run else []
        row = next((r for r in rows if r['sourceId'] == source),None)
        if row:
            # Export fields are already safe, display-oriented values; never expose bank secrets.
            labels={'company':'Source company','account':'Source account ending','date':'Source date',
                    'amount':'Source amount','description':'Source description','otherCompany':'Counterpart company',
                    'otherAccount':'Counterpart account ending','otherDate':'Counterpart date',
                    'otherAmount':'Counterpart amount','otherDescription':'Counterpart description','status':'Result'}
            for key,label in labels.items():
                value=row.get(key)
                if value is None: continue
                if key in ('date','otherDate'):
                    try: value=date.fromisoformat(str(value)[:10]).strftime('%d %b %Y - %a')
                    except ValueError: pass
                elif key in ('amount','otherAmount'): value=f'{float(value):,.2f}'
                fields.append((label,str(value)))
            with storage.connection() as db:
                for prefix,co_key,account_key in [('Source','company','account'),('Counterpart','otherCompany','otherAccount')]:
                    bank=db.sa.execute(select(accounts.c.bank_name,accounts.c.name,accounts.c.currency).join(companies,companies.c.id==accounts.c.company_id).where(
                        companies.c.code==row.get(co_key),accounts.c.last_four==row.get(account_key))).mappings().first()
                    if bank:
                        fields.extend([(prefix+' bank',bank['bank_name']),(prefix+' account name',bank['name']),
                                       (prefix+' currency',bank['currency'] or 'Not supplied')])
            fields.append(('Matching status',row.get('matchStatus','Not available')))
    return fields


def render(storage, row):
    fields = details(storage, row['entity_type'], row['entity_id'])
    fields.insert(0, ('Action', 'Mention in a saved note'))
    text = row['body'] + '\n\n' + '\n'.join(f'{k}: {v}' for k,v in fields)
    body = '<div style="padding:24px;font-family:Arial;line-height:1.6"><h2>' + escape(row['display_name']) + ' mentioned you</h2><p style="white-space:pre-wrap">' + escape(row['body']) + '</p><table style="width:100%;border-collapse:collapse">'
    body += ''.join('<tr><th style="text-align:left;padding:8px;border-bottom:1px solid #dde3e8">'+escape(k)+'</th><td style="padding:8px;overflow-wrap:anywhere;border-bottom:1px solid #dde3e8">'+escape(str(v))+'</td></tr>' for k,v in fields)
    return text,body+'</table></div>'
