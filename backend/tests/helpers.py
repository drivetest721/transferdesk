from pathlib import Path
from backend.app.engine.models import EngineConfig
from backend.app.engine.runner import ReconciliationEngine


def tx(tid,account,amount,description,day='2026-08-25',company='NGASW',duplicate_count=1):
    from datetime import date
    return {'id':tid,'company':company,'account':account,'date':date.fromisoformat(day),'cents':amount,
            'description':description,'account_type':'Bank','currency':'','ownership_verified':True,
            'duplicate_count':duplicate_count,'origin':'Raw','direction_basis':'Signed raw amount',
            'file':'synthetic.csv','sheet':'CSV','source_row':2,'file_sha256':'synthetic'}


def action(account,day,amount,matched=False):
    return ('Matched to' if matched else 'Added to')+f': Transfer: Bank Accounts:CHECKING ({account}) {day} ${amount:,.2f}'


def synthetic(rows,actions=None):
    # Constructor requires a raw input, but these tests inject normalized rows and do no IO.
    engine=object.__new__(ReconciliationEngine)
    engine.FOCUS_COMPANY='NGASW';engine.DATE_WINDOW_DAYS=2
    engine.COMPANY_INPUTS={'NGASW':[],'Augusta':[],'JSB':[]}
    engine.COMPANY_ALIASES=EngineConfig('NGASW',Path('.')).aliases
    engine.EVIDENCE_RULES=[]
    engine.transactions=rows;engine.focus=[t for t in rows if t['company']=='NGASW']
    engine.by_id={t['id']:t for t in rows}
    engine.categorized_evidence={tid:[{'action':value}] for tid,value in (actions or {}).items()}
    from collections import defaultdict
    engine.verified_bank_owners=defaultdict(set)
    for t in rows:engine.verified_bank_owners[t['account']].add(t['company'])
    engine.verified_bank_owners['5504'].add('NGASW')
    engine.verified_bank_owners['0143'].add('JSB')
    return engine.match()
