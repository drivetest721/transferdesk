def validate_description_mapping():
    assert confidence_colour(49)=='FFC7CE' and confidence_colour(50)=='FFEB9C'
    assert confidence_colour(85)=='FFEB9C' and confidence_colour(86)=='C6EFCE'
    result_rows={r['focus_id']:r for r in source_review_audit}
    audit=[]
    for a in focus:
        refs,bad=bank_transfer_references(a['description'],a['cents'])
        if not refs or a['account_type']!='Bank':continue
        mapped=result_rows.get(a['id']);counterparts=[by_id[tid] for tid in mapped['counterpart_ids']] if mapped else []
        for b in counterparts:
            assert b['account'] in refs
            reverse,reverse_bad=bank_transfer_references(b['description'],b['cents'])
            assert not bad and not reverse_bad and (not reverse or a['account'] in reverse)
            assert a['cents']==-b['cents'] and abs((a['date']-b['date']).days)<=DATE_WINDOW_DAYS
        potential=[b for b in transactions if b['account_type']=='Bank' and b['account'] in refs and b['cents']==-a['cents'] and abs((a['date']-b['date']).days)<=DATE_WINDOW_DAYS]
        status='Compatible reference candidate - not mapping approval' if counterparts else 'Account identified; no qualifying counterpart' if mapped else 'Ownership/classification unavailable'
        audit.append({'focus_id':a['id'],'account':a['account'],'date':str(a['date']),'amount':a['cents']/100,
                      'description':a['description'],'referenced_accounts':' / '.join(sorted(refs)),
                      'raw_or_categorized_amount_date_entries':len(potential),'exported_counterpart_count':len(counterparts),
                      'counterpart_ids':' / '.join(b['id'] for b in counterparts),'confidence':mapped['confidence'] if mapped else 0,
                      'historical_coding_conflict':any(not historical_pair_allowed(a,b) for b in counterparts),
                      'bank_pair_identified':bool(mapped and mapped.get('bank_pair_identified')),
                      'final_mapping_status':mapped.get('mapping_status','Unclassified ownership') if mapped else 'Unclassified ownership',
                      'final_counterpart_populated':bool(mapped and mapped.get('proposal_id')),
                      'status':status,'source_file':a['file'],'source_row':a['source_row']})
    fixtures=[('5354','2026-06-24',-70000,'5471','NGASW'),('5384','2026-05-21',-150000,'5471','NGASW'),
              ('5384','2026-06-11',-150000,'5354','NGASW'),('5420','2026-06-24',-100000,'5354','NGASW'),
              ('5504','2026-05-22',-150000,'5354','NGASW'),('4239','2026-08-11',1250,'2685','JSB')]
    fixtures += [('5354','2026-05-05',20000,acct,'JSB') for acct in ('0215','0188','0077','0143','0155','0218','0239')]
    fixtures += [('5354','2026-06-10',95000,'5471','NGASW'),('5354','2026-06-10',90000,'5420','NGASW'),
                 ('5354','2026-06-11',90000,'5504','NGASW'),('5420','2026-06-10',-90000,'5354','NGASW'),
                 ('5354','2026-06-10',90000,'5504','NGASW'),('5354','2026-08-25',-150000,'5504','NGASW'),('5354','2026-08-25',-550000,'5420','NGASW')]
    checked=0
    if FOCUS_COMPANY=='NGASW' and not DATE_FROM and not DATE_TO:
        for account,day,amount,target,company in fixtures:
            matches=[a for a in focus if a['account']==account and str(a['date'])==day and a['cents']==amount and target in bank_transfer_references(a['description'],a['cents'])[0]]
            if not matches:continue
            for a in matches:
                exported=result_rows.get(a['id']);assert exported and exported['counterpart_ids'],(account,day,target,'counterpart absent/conflicting under current sources')
                bs=[by_id[tid] for tid in exported['counterpart_ids']]
                assert all(b['account']==target and b['company']==company for b in bs)
                if exported['strict_checks_passed'] and any(not historical_pair_allowed(a,b) for b in bs):
                    assert exported['mapped_counterpart_ids'] and exported['coding_conflict']
                if account=='4239':assert all(str(b['date'])=='2026-08-11' and 'transfer' in b['description'].lower() for b in bs),'Service-charge false match'
                if account=='5354' and day=='2026-06-10' and amount==90000 and target=='5504':
                    assert len(bs)==1 and str(bs[0]['date'])=='2026-06-10'
                    assert existing_qbo_match_corroborated(a,bs[0])
                    assert exported['mapping_status']=='Existing QBO match corroborated'
            checked+=1
    return pd.DataFrame(audit),checked
