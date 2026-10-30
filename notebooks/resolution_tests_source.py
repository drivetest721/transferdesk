def validate_resolution_cases():
    """Exercise the final resolver and exported fields, not only intermediate candidates."""
    names=['transactions','focus','by_id','categorized_evidence','verified_bank_owners','COMPANY_INPUTS','COMPANY_ALIASES',
           'FOCUS_COMPANY','all_pairs','export_row_audit','source_review_audit','pair_confidence']
    missing=object();saved={name:globals().get(name,missing) for name in names};checks=[]
    def tx(tid,account,amount,desc,day='2026-08-25',company='NGASW'):
        return {'id':tid,'company':company,'account':account,'date':parse_date(day),'cents':amount,'description':desc,
                'account_type':'Bank','currency':'','ownership_verified':True,'duplicate_count':1,'origin':'Raw',
                'direction_basis':'Signed raw amount','file':'synthetic.csv','source_row':2}
    def action(account,day,amount,matched=False):
        return ('Matched to' if matched else 'Added to')+f': Transfer: Bank Accounts:CHECKING ({account}) {day} ${amount:,.2f}'
    def run(rows,actions):
        globals().update(transactions=rows,focus=[t for t in rows if t['company']=='NGASW'],by_id={t['id']:t for t in rows},
            categorized_evidence={tid:[{'action':value}] for tid,value in actions.items()},
            verified_bank_owners={t['account']:{t['company']} for t in rows},
            COMPANY_INPUTS={'NGASW':[],'Augusta':[]},COMPANY_ALIASES={'NGASW':['NGASW','NGA SW'],'Augusta':['Augusta']},FOCUS_COMPANY='NGASW')
        # Ownership may be known even when the counterpart export is absent.
        verified_bank_owners.setdefault('5504',{'NGASW'})
        p1=possible_pairs(rows,'NGASW','Interbank',2);p2=possible_pairs(rows,'NGASW','Intercompany',2)
        globals()['all_pairs']=p1+p2
        return build_review_tables()[0]
    def find(frames,account,amount):
        records=[r for f in frames.values() for r in f.to_dict('records') if r['Source Account']==account and r['Source Amount']==amount/100]
        assert records
        return records[0]
    try:
        a=tx('a','5354',-150000,'Transfer to CHECKING xxx5504')
        b=tx('b','5504',150000,'Funds Transfer')
        acts={'a':action('5504','08/25/2026',1500,True),'b':action('5354','08/25/2026',1500)}
        row=find(run([a,b],acts),'5354',-150000)
        assert row['Counterpart Account']=='5504' and row['Mapping Status']=='Existing QBO match corroborated'
        checks.append('One-sided description + reciprocal recorded account/date/amount reaches final output')
        globals()['pair_confidence']=lambda a,b,unique:(1,['Synthetic score injection'])
        row=find(run([a,b],acts),'5354',-150000)
        assert row['Counterpart Account']=='5504' and row['Evidence Score']==.01
        globals()['pair_confidence']=saved['pair_confidence']
        checks.append('Changing score to 1% does not erase an independently corroborated identity')
        later=tx('later','5504',150000,'Funds Transfer','2026-08-26')
        row=find(run([a,b,later],{**acts,'later':action('5354','08/25/2026',1500)}),'5354',-150000)
        assert str(row['Counterpart Date'])[:10]=='2026-08-25'
        checks.append('Recorded date resolves two same-account/same-amount candidates inside the window')
        row=find(run([a,b,later],{}),'5354',-150000)
        assert row['Counterpart Account']=='5504' and row['Mapping Status'].startswith('Suggested')
        checks.append('Ambiguous counterparts are displayed as suggestions, not accepted identities')
        wrong=tx('wrong','5528',150000,'Transfer from CHECKING xxx5354')
        row=find(run([a,wrong],{}),'5354',-150000)
        assert row['Counterpart Account']=='5504' and pd.isna(row['Counterpart Date']) and pd.isna(row['Counterpart Amount'])
        assert row['Mapping Status']=='Account identified - counterpart transaction missing'
        checks.append('Wrong account is never suggested; known target account may be shown without inventing a transaction')
        a0=tx('a0','5354',100000,'Funds Transfer','2026-05-04');b0=tx('b0','5420',-100000,'Funds Transfer','2026-05-04')
        row=find(run([a0,b0],{'a0':action('5420','05/04/2026',1000),'b0':action('5354','05/04/2026',1000,True)}),'5354',100000)
        assert row['Counterpart Account']=='5420' and row['Evidence Score']<=.85
        checks.append('No bank number can still corroborate through both recorded transfer identities; 85% is not a gate')
        a1=tx('a1','5354',95000,'Transfer from CHECKING xxx5471','2026-06-10');b1=tx('b1','5471',-95000,'Transfer to CHECKING xxx5354','2026-06-10')
        row=find(run([a1,b1],{'a1':action('5384','06/09/2026',950,True),'b1':action('5354','06/10/2026',950)}),'5354',95000)
        assert row['Counterpart Account']=='5471' and row['Coding Review'].startswith('Conflict:')
        checks.append('Historical miscoding is separate from valid reciprocal raw bank identity')
        a2=tx('a2','5354',-650000,'Transfer to CHECKING xxx2400','2026-08-07');b2=tx('b2','2400',650000,'Funds Transfer','2026-08-07','Augusta')
        row=find(run([a2,b2],{'a2':'Added to: Expense: Due To/From Augusta SW LLC 08/07/2026 $6,500.00',
                               'b2':'Added to: Deposit: Due To/From NGA SW LLC 08/07/2026 $6,500.00'}),'5354',-650000)
        assert row['Counterpart Company']=='Augusta' and row['Counterpart Account']=='2400'
        checks.append('Intercompany aliases plus reciprocal company/date/amount/direction corroborate the referenced bank')
        repeated=tx('repeat','5504',150000,'Funds Transfer');repeated['duplicate_count']=2
        row=find(run([a,repeated],{'a':acts['a'],'repeat':acts['b']}),'5354',-150000)
        assert row['Counterpart Account']=='5504' and row['Mapping Status'].startswith('Suggested')
        checks.append('Repeated observations are visible suggestions, never accepted arbitrarily')
    finally:
        for name,value in saved.items():
            if value is missing:globals().pop(name,None)
            else:globals()[name]=value
    return checks

resolution_test_results=validate_resolution_cases()
print('PASS: '+str(len(resolution_test_results))+' final-resolution tests')
for result in resolution_test_results:print(' - '+result)
