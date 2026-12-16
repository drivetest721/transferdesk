"""Small cached facts about immutable run snapshots and capture batches.

A run's saved config and a capture's rows never change after they are inserted,
but each is megabytes of JSON. Screens only need a few facts from them (company,
files, content signature), so each payload is parsed once per process and the
facts are kept. Mutable values (run status, linked run) are always read live.
"""
from collections import OrderedDict
import json
import re
import threading
from sqlalchemy import func,select
from .database import imports,pending_batches,runs

_attach=threading.Lock()


class FactCache:
    """Bounded, thread-safe, least-recently-used map owned by one Storage."""
    def __init__(self,size):self.size=size;self.values=OrderedDict();self.lock=threading.Lock()
    def get(self,key):
        with self.lock:
            if key in self.values:self.values.move_to_end(key)
            return self.values.get(key)
    def put(self,key,value):
        with self.lock:
            self.values[key]=value;self.values.move_to_end(key)
            while len(self.values)>self.size:self.values.popitem(last=False)
        return value


def cache(storage,name,size):
    attribute='_facts_'+name
    found=getattr(storage,attribute,None)
    if found is None:
        with _attach:
            found=getattr(storage,attribute,None)
            if found is None:
                found=FactCache(size);setattr(storage,attribute,found)
    return found


def summarize_run(config,batch_data):
    from .pending_sync import capture_signature
    batch=json.loads(batch_data) if batch_data else {}
    sources=json.loads(config).get('_source_snapshot') or batch
    files=[]
    for f in sources.get('files',[]):
        rows=f.get('pending_rows') or []
        methods={r.get('capture_method') for r in rows}
        fact={k:f.get(k) for k in ('company','company_id','bank_account_id','company_version','account_version')}
        fact['methods']=methods
        fact['signature']=capture_signature(rows,rows[0].get('capture_method')) if rows else None
        files.append(fact)
    return {'focus_company':batch.get('focus_company') or sources.get('focus_company'),
        'pending_fingerprint':sources.get('pending_fingerprint'),
        # Same shape the access checks accept, without any transaction rows.
        'sources':{'focus_company':sources.get('focus_company'),'source_kind':sources.get('source_kind'),'files':files}}


def run_facts(storage,db,identifiers):
    """Facts by run ID. Only runs not seen before are read from the database."""
    store=cache(storage,'runs',1000);found={}
    for identifier in identifiers:
        value=store.get(identifier)
        if value is None:
            row=db.sa.execute(select(runs.c.config,imports.c.data).join(imports,imports.c.id==runs.c.import_id).where(runs.c.id==identifier)).first()
            if not row:continue
            value=store.put(identifier,summarize_run(*row))
        found[identifier]=value
    return found


def run_rows(storage,db,identifier,bank_account_id):
    """Per-row signatures of one bank in a run; needed only for partial captures."""
    from .pending_sync import row_signatures
    store=cache(storage,'run_rows',64);key=(identifier,bank_account_id);value=store.get(key)
    if value is None:
        config=json.loads(db.sa.execute(select(runs.c.config).where(runs.c.id==identifier)).scalar_one())
        file=next((f for f in config.get('_source_snapshot',{}).get('files',[]) if f.get('bank_account_id')==bank_account_id),{})
        value=store.put(key,row_signatures(file.get('pending_rows') or []))
    return value


def capture_facts(storage,db,identifier):
    """Counts and signatures for one immutable capture batch."""
    from .pending_sync import capture_signature,row_signatures
    from .pending_rules import rule_applied
    store=cache(storage,'captures',256);value=store.get(identifier)
    if value is not None:return value
    data=json.loads(db.sa.execute(select(pending_batches.c.data).where(pending_batches.c.id==identifier)).scalar_one())
    rows=data['rows'];method=data.get('capture_method');days={};accept={}
    for row in rows:
        day=days.setdefault(row['txn_date'],{'total':0,'rules_applied':0})
        day['total']+=1;day['rules_applied']+=int(rule_applied(row))
        accept[row['accept_type']]=accept.get(row['accept_type'],0)+1
    result=dict(data['result']);result.pop('match_run_id',None)
    return store.put(identifier,{'capture_method':method,'captured_at':data['captured_at'],'observed':data['observed_item_count'],
        'declared':data['declared_total'],'result':result,'rows_seen':len(rows),'rules_applied':sum(d['rules_applied'] for d in days.values()),
        'accept_types':{k:accept[k] for k in ('ADD','MATCH','TRANSFER') if k in accept},'daily_counts':days,
        'signature':capture_signature(rows,method),'row_signatures':row_signatures(rows,method)})


LINK='"match_run_id":'


def linked_runs(db,identifiers):
    """Live capture -> matching-run links.

    Batches are saved by pending_sync.encoded(): compact, with sorted keys, so
    "result" precedes "rows" and the first occurrence is the link itself. A text
    lookup avoids parsing the whole payload (JSON_EXTRACT costs ~13 ms each).
    """
    if not identifiers:return {}
    data=pending_batches.c.data;found={}
    for identifier,value in db.sa.execute(select(pending_batches.c.id,func.substr(data,func.instr(data,LINK)+len(LINK),34)).where(pending_batches.c.id.in_(list(identifiers)))):
        match=re.fullmatch(r'"([0-9a-f]{32})"',value or '');found[identifier]=match[1] if match else None
    return found
