"""Extract saved bank-account legs. Never interpret these as pending bank-feed rows."""
from decimal import Decimal,InvalidOperation
import hashlib
from fastapi import HTTPException

def bank_legs(entity,record,bank_ids,realm,environment):
    legs=[]
    def add(account,amount,leg,description=''):
        identifier=str((account or {}).get('value',''))
        if identifier not in bank_ids:return
        try:
            signed=Decimal(str(amount))
            if not signed.is_finite():raise ValueError()
        except (InvalidOperation,ValueError,TypeError):raise HTTPException(502,'A QBO bank record has an invalid amount. The fetch was not saved.')
        if not record.get('Id') or not record.get('TxnDate'):raise HTTPException(502,'A QBO bank record is missing its identity or date.')
        key=f'{environment}:{realm}:{entity}:{record["Id"]}:{identifier}:{leg}'
        descriptions=[record.get('PrivateNote',''),description]
        if not description:descriptions.extend(line.get('Description','') for line in record.get('Line',[]))
        legs.append({'id':hashlib.sha256(key.encode()).hexdigest(),'qbo_account_id':identifier,'entity_type':entity,
            'qbo_transaction_id':str(record['Id']),'qbo_line_id':str(leg),'date':record['TxnDate'],
            'amount':str(signed),'currency':(record.get('CurrencyRef') or {}).get('value'),
            'description':' | '.join(dict.fromkeys(text for text in descriptions if text)) or '(No QBO book description)',
            'document_number':record.get('DocNumber'),'sync_token':record.get('SyncToken'),'metadata':record.get('MetaData',{}),
            'exchange_rate':record.get('ExchangeRate'),'source':'qbo_accounting_api','book_status':'already_recorded',
            'feed_origin':'unknown','bank_rule_origin':'not_exposed','amount_basis':'QBO entity currency; verify any FX bank amounts',
            'realm_id':realm,'environment':environment,'raw_entity':record})
    try:
        if entity=='Transfer':
            amount=Decimal(str(record.get('Amount')))
            add(record.get('FromAccountRef'),-amount,'from');add(record.get('ToAccountRef'),amount,'to')
        elif entity=='JournalEntry':
            for index,line in enumerate(record.get('Line',[])):
                detail=line.get('JournalEntryLineDetail',{})
                if str((detail.get('AccountRef') or {}).get('value','')) not in bank_ids:continue
                if detail.get('PostingType') not in ('Debit','Credit'):raise ValueError()
                sign=1 if detail['PostingType']=='Debit' else -1
                add(detail.get('AccountRef'),sign*Decimal(str(line.get('Amount'))),line.get('Id') or f'index-{index}',line.get('Description',''))
        else:
            if entity=='Purchase':account=record.get('AccountRef');sign=1 if record.get('Credit') else -1
            elif entity=='BillPayment':account=(record.get('Check') or {}).get('BankAccountRef');sign=-1
            else:account=record.get('DepositToAccountRef');sign=-1 if entity=='RefundReceipt' else 1
            if str((account or {}).get('value','')) in bank_ids:add(account,sign*Decimal(str(record.get('TotalAmt'))),'bank')
    except (InvalidOperation,ValueError,TypeError):raise HTTPException(502,'A QBO bank record cannot be normalized safely. No partial result was saved.')
    return legs
