"""Read-only, scoped historical context. Similarity never creates an approval."""
from difflib import SequenceMatcher
import json
import re
from fastapi import HTTPException
from sqlalchemy import select
from ..database import candidates, observations, runs


def similar_history(storage, run_id, source_id, candidate_id=None):
    run=storage.get_run(run_id)
    if not run or run['status']!='completed':raise HTTPException(404,'Matching result not found')
    rows=storage.result(run)['rows']
    source=next((r for r in rows if r['sourceId']==source_id and (not candidate_id or r['id']==candidate_id)),None)
    if not source:raise HTTPException(404,'Transaction not found in this matching result')
    with storage.connection() as db:
        records=list(db.sa.execute(select(candidates.c.run_id,candidates.c.data).join(
            observations,(observations.c.run_id==candidates.c.run_id)&(observations.c.id==candidates.c.source_id)).join(
            runs,runs.c.id==candidates.c.run_id).where(runs.c.status=='completed',
            observations.c.company_code==source['company'],observations.c.account==source['account'],
            observations.c.date<source['date'],observations.c.id!=source_id,
            observations.c.cents<0 if source['amount']<0 else observations.c.cents>0)
            .order_by(observations.c.date.desc(),runs.c.created.desc(),candidates.c.score.desc()).limit(500)).mappings())
    normalize=lambda value:re.sub(r'\s+',' ',str(value or '').casefold()).strip()
    permitted={};reviews={};found={}
    for record in records:
        identifier=record['run_id']
        if identifier not in permitted:
            try:permitted[identifier]=bool(storage.get_run(identifier))
            except HTTPException:permitted[identifier]=False
        if not permitted[identifier]:continue
        row=json.loads(record['data'])
        if identifier not in reviews:reviews[identifier]=storage.reviews(identifier)
        decision=reviews[identifier].get(row['sourceId'],{})
        if decision.get('candidate_id') and decision['candidate_id']!=row['id']:continue
        if source.get('currency') and row.get('currency') and source['currency']!=row['currency']:continue
        equal_amount=round(row['amount']*100)==round(source['amount']*100)
        similarity=SequenceMatcher(None,normalize(source.get('description')),normalize(row.get('description'))).ratio()
        same_bank=bool(source.get('otherAccount') and row.get('otherAccount')==source['otherAccount'] and row.get('otherCompany')==source.get('otherCompany'))
        if not equal_amount and similarity<.65:continue
        rank=4*equal_amount+2*same_bank+similarity
        if row['sourceId'] in found:continue  # Newest saved snapshot wins for repeated observations.
        reasons=[label for yes,label in [(equal_amount,'Same signed amount'),(same_bank,'Same counterpart bank'),(similarity>=.65,'Similar description')] if yes]
        found[row['sourceId']]={'id':row['sourceId'],'run_id':identifier,'date':row['date'],
            'company':row['company'],'account':row['account'],'description':row['description'],'amount':row['amount'],
            'currency':row.get('currency',''),'otherCompany':row.get('otherCompany'),'otherAccount':row.get('otherAccount'),
            'status':decision.get('decision') or row['status'],'reviewed_by':None,'reviewed_at':decision.get('time'),
            'note':decision.get('note',''),'reasons':reasons,'rank':rank}
    items=sorted(found.values(),key=lambda item:(item['rank'],item['date']),reverse=True)[:5]
    for item in items:item.pop('rank')
    return {'items':items,'basis':'Earlier saved entries from this company and bank. Similarity is historical context, not a new match or approval.'}
