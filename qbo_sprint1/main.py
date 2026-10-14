import csv
import hashlib
import io
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

DB = Path(os.environ.get('QBO_DB_PATH', str(Path(__file__).with_name('qbo_pilot.db'))))
app = FastAPI(title='QBO Intercompany Pilot - Sprint 1', version='0.1.0')

def utcnow(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally: c.close()

def audit(c, action, payload):
    c.execute('INSERT INTO audit_logs(event_time,action,payload) VALUES(?,?,?)',(utcnow(),action,json.dumps(payload,sort_keys=True)))

def init_db():
    with conn() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, qbo_realm_id TEXT UNIQUE, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS bank_accounts(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), code TEXT NOT NULL, bank_name TEXT NOT NULL, nickname TEXT NOT NULL, masked_number TEXT, currency TEXT NOT NULL DEFAULT 'USD', active INTEGER NOT NULL DEFAULT 1, UNIQUE(company_id,code));
        CREATE TABLE IF NOT EXISTS intercompany_mappings(id INTEGER PRIMARY KEY, from_company_id INTEGER NOT NULL REFERENCES companies(id), to_company_id INTEGER NOT NULL REFERENCES companies(id), due_from_account TEXT NOT NULL, due_to_account TEXT NOT NULL, UNIQUE(from_company_id,to_company_id), CHECK(from_company_id<>to_company_id));
        CREATE TABLE IF NOT EXISTS import_batches(id INTEGER PRIMARY KEY, filename TEXT NOT NULL, file_sha256 TEXT NOT NULL, uploaded_at TEXT NOT NULL, imported INTEGER NOT NULL, duplicates INTEGER NOT NULL, rejected INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS bank_transactions(id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), bank_account_id INTEGER NOT NULL REFERENCES bank_accounts(id), transaction_date TEXT NOT NULL, amount_cents INTEGER NOT NULL, description TEXT NOT NULL, source_id TEXT, bank_reference TEXT, currency TEXT NOT NULL, source_fingerprint TEXT NOT NULL, batch_id INTEGER NOT NULL REFERENCES import_batches(id), imported_at TEXT NOT NULL, UNIQUE(bank_account_id,source_fingerprint));
        CREATE INDEX IF NOT EXISTS ix_transactions_date_amount ON bank_transactions(transaction_date,amount_cents);
        CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, event_time TEXT NOT NULL, action TEXT NOT NULL, payload TEXT NOT NULL);
        ''')
init_db()

class Company(BaseModel):
    code: str = Field(min_length=1,max_length=32)
    name: str = Field(min_length=1,max_length=150)
    qbo_realm_id: str | None = None
class Bank(BaseModel):
    company_code: str
    code: str
    bank_name: str
    nickname: str
    masked_number: str | None = None
    currency: str = 'USD'
class Mapping(BaseModel):
    from_company_code: str
    to_company_code: str
    due_from_account: str
    due_to_account: str

def get_company(c, code):
    r=c.execute('SELECT * FROM companies WHERE code=?',(code,)).fetchone()
    if not r: raise HTTPException(404,f'Unknown company: {code}')
    return r

@app.get('/health')
def health(): return {'status':'ok','mode':'read-only','database':str(DB)}
@app.post('/companies',status_code=201)
def add_company(item:Company):
    with conn() as c:
        try:
            cur=c.execute('INSERT INTO companies(code,name,qbo_realm_id) VALUES(?,?,?)',(item.code,item.name,item.qbo_realm_id))
            audit(c,'company_created',{'code':item.code})
        except sqlite3.IntegrityError: raise HTTPException(409,'Company code or QBO realm ID already exists')
        return {'id':cur.lastrowid,'code':item.code}
@app.get('/companies')
def companies():
    with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM companies ORDER BY code')]
@app.post('/banks',status_code=201)
def add_bank(item:Bank):
    with conn() as c:
        company=get_company(c,item.company_code)
        try:
            cur=c.execute('INSERT INTO bank_accounts(company_id,code,bank_name,nickname,masked_number,currency) VALUES(?,?,?,?,?,?)',(company['id'],item.code,item.bank_name,item.nickname,item.masked_number,item.currency.upper()))
            audit(c,'bank_created',{'company':item.company_code,'code':item.code})
        except sqlite3.IntegrityError: raise HTTPException(409,'Bank code already exists in this company')
        return {'id':cur.lastrowid,'company_code':item.company_code,'code':item.code}
@app.get('/banks')
def banks():
    with conn() as c: return [dict(x) for x in c.execute('SELECT b.*,co.code AS company_code FROM bank_accounts b JOIN companies co ON co.id=b.company_id ORDER BY co.code,b.code')]
@app.post('/mappings',status_code=201)
def add_mapping(item:Mapping):
    with conn() as c:
        a=get_company(c,item.from_company_code); b=get_company(c,item.to_company_code)
        if a['id']==b['id']: raise HTTPException(400,'Companies must differ')
        try:
            cur=c.execute('INSERT INTO intercompany_mappings(from_company_id,to_company_id,due_from_account,due_to_account) VALUES(?,?,?,?)',(a['id'],b['id'],item.due_from_account,item.due_to_account))
            audit(c,'mapping_created',item.model_dump())
        except sqlite3.IntegrityError: raise HTTPException(409,'Mapping already exists')
        return {'id':cur.lastrowid}
@app.get('/mappings')
def mappings():
    with conn() as c: return [dict(x) for x in c.execute('SELECT m.*,a.code AS from_company_code,b.code AS to_company_code FROM intercompany_mappings m JOIN companies a ON a.id=m.from_company_id JOIN companies b ON b.id=m.to_company_id')]

REQUIRED=['company_code','bank_code','transaction_date','amount','description','currency']
@app.post('/imports/csv')
async def import_csv(file:UploadFile=File(...)):
    raw=await file.read(5_000_001)
    if len(raw)>5_000_000: raise HTTPException(413,'CSV exceeds 5 MB pilot limit')
    try:
        text=raw.decode('utf-8-sig'); reader=csv.DictReader(io.StringIO(text))
        if not reader.fieldnames or any(x not in reader.fieldnames for x in REQUIRED): raise HTTPException(400,f'Required columns: {REQUIRED}')
        rows=list(reader)
    except UnicodeDecodeError: raise HTTPException(400,'Upload a UTF-8 CSV')
    if len(rows)>20000: raise HTTPException(413,'Pilot limit: 20,000 rows')
    accepted=[]; errors=[]
    with conn() as c:
        lookup={(r['company_code'],r['code']):r for r in c.execute('SELECT b.*,co.code AS company_code FROM bank_accounts b JOIN companies co ON co.id=b.company_id')}
        for line,row in enumerate(rows,2):
            try:
                bank=lookup[(row['company_code'].strip(),row['bank_code'].strip())]
                date=datetime.strptime(row['transaction_date'].strip(),'%Y-%m-%d').date().isoformat()
                amount=Decimal(row['amount'].strip())
                if not amount.is_finite() or amount==0 or amount.as_tuple().exponent < -2: raise ValueError('Amount must be nonzero with at most 2 decimals')
                cents=int(amount*100)
                desc=row['description'].strip()
                if not desc: raise ValueError('Empty description')
                currency=row['currency'].strip().upper()
                if currency!=bank['currency']: raise ValueError('Currency differs from registered bank account')
                source=(row.get('source_id') or '').strip()
                ref=(row.get('bank_reference') or '').strip()
                # Without stable source_id, identical rows are treated as possible duplicates, not distinct transfers.
                identity=('ID:'+source) if source else ('ROW:'+json.dumps([date,cents,desc,ref,currency],separators=(',',':')))
                fingerprint=hashlib.sha256(identity.encode()).hexdigest()
                accepted.append((bank['company_id'],bank['id'],date,cents,desc,source or None,ref or None,currency,fingerprint))
            except (KeyError,ValueError,InvalidOperation,TypeError) as e: errors.append({'line':line,'error':str(e)})
        if errors: raise HTTPException(422,{'message':'No rows imported; correct errors and retry','errors':errors[:100],'total_errors':len(errors)})
        cur=c.execute('INSERT INTO import_batches(filename,file_sha256,uploaded_at,imported,duplicates,rejected) VALUES(?,?,?,?,?,?)',(Path(file.filename or 'upload.csv').name,hashlib.sha256(raw).hexdigest(),utcnow(),0,0,0))
        batch=cur.lastrowid; imported=duplicates=0
        for r in accepted:
            result=c.execute('INSERT OR IGNORE INTO bank_transactions(company_id,bank_account_id,transaction_date,amount_cents,description,source_id,bank_reference,currency,source_fingerprint,batch_id,imported_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(*r,batch,utcnow()))
            if result.rowcount: imported+=1
            else: duplicates+=1
        c.execute('UPDATE import_batches SET imported=?,duplicates=? WHERE id=?',(imported,duplicates,batch))
        audit(c,'csv_imported',{'batch_id':batch,'imported':imported,'duplicates':duplicates,'sha256':hashlib.sha256(raw).hexdigest()})
        return {'batch_id':batch,'imported':imported,'possible_duplicates_skipped':duplicates,'rejected':0}
@app.get('/transactions')
def transactions(company_code:str|None=None,limit:int=100):
    if not 1<=limit<=1000: raise HTTPException(400,'limit must be 1..1000')
    with conn() as c:
        sql='SELECT t.id,co.code AS company_code,b.code AS bank_code,t.transaction_date,t.amount_cents,t.description,t.source_id,t.bank_reference,t.currency FROM bank_transactions t JOIN companies co ON co.id=t.company_id JOIN bank_accounts b ON b.id=t.bank_account_id'
        params=[]
        if company_code: sql+=' WHERE co.code=?'; params.append(company_code)
        sql+=' ORDER BY t.transaction_date DESC,t.id DESC LIMIT ?'; params.append(limit)
        return [dict(x) for x in c.execute(sql,params)]
@app.get('/audit-logs')
def audit_logs(limit:int=100):
    with conn() as c: return [dict(x) for x in c.execute('SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?', (max(1,min(limit,1000)),))]
