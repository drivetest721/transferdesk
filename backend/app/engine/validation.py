"""Result invariants applied to every API and notebook run."""
def validate_result(result, engine):
    validate_pair_sets(engine)
    partners = {}
    seen = set()
    for row in result.rows:
        assert row['id'] not in seen, 'Candidate identity collision'
        seen.add(row['id'])
        a=engine.by_id[row['sourceId']]
        if row['counterpartId']:
            b=engine.by_id[row['counterpartId']]
            assert a['cents']==-b['cents'] and abs((a['date']-b['date']).days)<=2
            for left,right in ((a,b),(b,a)):
                refs,bad=engine.bank_transfer_references(left['description'],left['cents'])
                assert not bad and (not refs or right['account'] in refs)
            assert not (a['currency'] and b['currency'] and a['currency']!=b['currency'])
            if row['matchStatus']=='matched':
                assert engine.bank_identity_support(a,b)
                for left,right in ((a['id'],b['id']),(b['id'],a['id'])):
                    assert left not in partners or partners[left]==right, 'Accepted counterpart reused'
                    partners[left]=right
        else:
            assert row['otherDate'] is None and row['otherAmount'] is None and row['otherDescription'] is None
        if row['matchStatus'] == 'group_matched':
            group = row['groupReconciliation']
            legs = group['outgoing'] + group['incoming']
            assert len({t['sourceId'] for t in legs}) == len(legs)
            assert row['sourceId'] in group['memberIds']
            assert sum(engine.by_id[t['sourceId']]['cents'] for t in legs) == 0
            assert len(group['outgoing']) == len(group['incoming'])
            for key in group['memberIds']:
                assert key not in partners or partners[key] == group['id'], 'Group member reused'
                partners[key] = group['id']
        assert not row['postingApproved']


def validate_pair_sets(engine):
    """Reconstruct full candidate sets with a separate indexed SQL join."""
    import sqlite3
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE tx(id TEXT,company TEXT,account TEXT,day TEXT,cents INTEGER,bank INTEGER,currency TEXT,refs TEXT,bad INTEGER,reserved INTEGER)')
        db.executemany('INSERT INTO tx VALUES(?,?,?,?,?,?,?,?,?,?)',[
            (t['id'],t['company'],t['account'],str(t['date']),t['cents'],t['account_type']=='Bank',t['currency'],
             '|'.join(sorted(engine.bank_transfer_references(t['description'],t['cents'])[0])),
             engine.bank_transfer_references(t['description'],t['cents'])[1],bool(t.get('posting_reserved') or t.get('rules_applied'))) for t in engine.transactions])
        db.execute('CREATE INDEX ix_cents_day ON tx(cents,day)')
        db.create_function('eligible_evidence',2,lambda a,b:int(engine.current_evidence_allows_pair(engine.by_id[a],engine.by_id[b])))
        predicate="""SELECT a.id,b.id FROM tx a JOIN tx b ON a.cents=-b.cents
            AND b.day BETWEEN date(a.day,'-2 days') AND date(a.day,'+2 days')
            WHERE a.company=? AND a.bank=1 AND b.bank=1 AND a.bad=0 AND b.bad=0 AND a.reserved=0 AND b.reserved=0
            AND (a.currency='' OR b.currency='' OR a.currency=b.currency)
            AND (a.refs='' OR instr('|'||a.refs||'|','|'||b.account||'|')>0)
            AND (b.refs='' OR instr('|'||b.refs||'|','|'||a.account||'|')>0)
            AND eligible_evidence(a.id,b.id)=1"""
        for kind,extra,pairs in [('Interbank',' AND a.cents<0 AND b.company=a.company AND a.account<>b.account',engine.interbank_pairs),
                                 ('Intercompany',' AND b.company<>a.company',engine.intercompany_pairs)]:
            expected=set(db.execute(predicate+extra,(engine.FOCUS_COMPANY,)))
            assert expected=={(p['a'],p['b']) for p in pairs},f'{kind} independent SQL candidates differ'
