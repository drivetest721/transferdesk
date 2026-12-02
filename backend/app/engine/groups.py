"""Conservative reconciliation of balanced, indistinguishable bank movements.

Membership is established; no arbitrary one-to-one assignment is invented.
Only complete mutual-best, same-day, equal-value components qualify.
"""
from collections import defaultdict
import hashlib


def reconcile_groups(engine, rows):
    reserved = {r[k] for r in rows if r['matchStatus'] == 'matched' for k in ('sourceId', 'counterpartId')}
    reserved.update(t['id'] for t in engine.transactions if t.get('posting_reserved'))
    reserved.update(t['id'] for t in engine.transactions if t.get('review_reserved_partner'))
    edges = defaultdict(dict)
    for pair in engine.all_pairs:
        a, b = engine.by_id[pair['a']], engine.by_id[pair['b']]
        for left, right in ((a, b), (b, a)):
            edges[left['id']][right['id']] = (engine.pair_priority(pair), -pair['gap'])
    best = {key: {other for other, rank in options.items() if rank == max(options.values())}
            for key, options in edges.items() if options}
    graph = {key: {other for other in options if key in best.get(other, set())} for key, options in best.items()}
    seen, groups = set(), []
    for start in sorted(graph):
        if start in seen:
            continue
        pending, members = [start], set()
        while pending:
            current = pending.pop()
            if current in members:
                continue
            members.add(current)
            pending.extend(graph.get(current, set()) - members)
        seen.update(members)
        if members & reserved or len(members) < 4 or len(members) > 200:
            continue
        transactions = [engine.by_id[key] for key in sorted(members)]
        if any(t.get('origin') != 'Raw' or not t.get('ownership_verified') or t['duplicate_count'] != 1 for t in transactions):
            continue
        if len({t['date'] for t in transactions}) != 1 or len({abs(t['cents']) for t in transactions}) != 1:
            continue
        currencies = {t['currency'] for t in transactions if t['currency']}
        if len(currencies) > 1:
            continue
        outgoing = [t for t in transactions if t['cents'] < 0]
        incoming = [t for t in transactions if t['cents'] > 0]
        if len(outgoing) != len(incoming) or not outgoing or sum(t['cents'] for t in transactions):
            continue
        # One company on each side. Mixed-company components require more evidence.
        if len({t['company'] for t in outgoing}) != 1 or len({t['company'] for t in incoming}) != 1:
            continue
        outgoing_ids = {t['id'] for t in outgoing}
        incoming_ids = {t['id'] for t in incoming}
        if any(best.get(t['id']) != (incoming_ids if t['cents'] < 0 else outgoing_ids) for t in transactions):
            continue
        # Every possible edge must carry a real account reference. Generic equal
        # payments/deposits never become a confident group merely by balancing.
        if any(not (engine.bank_transfer_references(a['description'], a['cents'])[0] or
                    engine.bank_transfer_references(b['description'], b['cents'])[0])
               for a in outgoing for b in incoming):
            continue
        identifier = 'GR-' + hashlib.sha256('|'.join(sorted(members)).encode()).hexdigest()[:20]
        kind = 'Interbank' if outgoing[0]['company'] == incoming[0]['company'] else 'Intercompany'
        def leg(t):
            return {'sourceId': t['id'], 'company': t['company'], 'account': t['account'],
                    'date': str(t['date']), 'amount': t['cents']/100, 'currency': t['currency'],
                    'description': t['description'], 'provenance': engine.provenance(t)}
        group = {'id': identifier, 'kind': kind, 'memberIds': sorted(members),
                 'outgoing': [leg(t) for t in outgoing], 'incoming': [leg(t) for t in incoming],
                 'countPerSide': len(incoming), 'total': sum(t['cents'] for t in incoming)/100,
                 'currency': next(iter(currencies), ''), 'score': .99,
                 'basis': 'Balanced same-day group; exact amounts and counts; all mutual-best candidates covered; explicit bank references. Individual row links are not asserted.'}
        groups.append(group)
    membership = {key: group for group in groups for key in group['memberIds']}
    # Replace candidate suggestions with a single honest group result per focus
    # entry; no fake counterpart ID, date, amount or pair preview is populated.
    rows[:] = [r for r in rows if r['sourceId'] not in membership]
    for t in engine.focus:
        group = membership.get(t['id'])
        if not group:
            continue
        row_id = hashlib.sha256((group['id'] + ':' + t['id']).encode()).hexdigest()[:24]
        rows.append({'id': row_id, 'sourceId': t['id'], 'counterpartId': None,
                     'kind': group['kind'], 'date': str(t['date']),
                     'transaction': 'Money out' if t['cents'] < 0 else 'Money in',
                     'company': t['company'], 'account': t['account'], 'currency': t['currency'],
                     'description': t['description'], 'amount': t['cents']/100,
                     'otherCompany': None, 'otherAccount': None, 'otherDate': None,
                     'otherDescription': None, 'otherAmount': None, 'score': .99,
                     'matchStatus': 'group_matched', 'status': 'Balanced transfer group identified',
                     'existingMapped': False, 'postingApproved': False,
                     'reason': group['basis'], 'coding': 'Group reconciliation; no individual receipt assignment',
                     'groupReconciliation': group, 'provenance': {'source': engine.provenance(t)}})
    return groups
