from copy import deepcopy
from datetime import timedelta
from backend.tests.helpers import tx,action,synthetic


def rows(engine,account,amount):
    return [r for frame in engine.tables.values() for r in frame.to_dict('records') if r['Source Account']==account and r['Source Amount']==amount/100]


def test_recorded_identity_resolves_repeated_amount_and_score_is_not_gate():
    a=tx('a','5354',-150000,'Transfer to CHECKING xxx5504')
    b=tx('b','5504',150000,'Funds Transfer')
    c=tx('c','5504',150000,'Funds Transfer','2026-08-26')
    acts={'a':action('5504','08/25/2026',1500,True),'b':action('5354','08/25/2026',1500),'c':action('5354','08/25/2026',1500)}
    e=synthetic([a,b,c],acts)
    r=rows(e,'5354',-150000)[0]
    assert str(r['Counterpart Date'])=='2026-08-25'
    assert r['Mapping Status']=='Existing QBO match corroborated'
    e.pair_confidence=lambda a,b,unique:(1,['Injected score'])
    e.tables,_=e.build_review_tables()
    assert rows(e,'5354',-150000)[0]['Evidence Score']==.01
    assert rows(e,'5354',-150000)[0]['Counterpart Account']=='5504'


def test_best_identity_preserved_with_three_lower_ranked_eligible_alternatives():
    a=tx('a','5354',-150000,'Transfer to CHECKING xxx5504')
    candidates=[tx('b'+str(i),'5504',150000,'Funds Transfer','2026-08-'+str(day)) for i,day in enumerate([25,26,26,27])]
    acts={'a':action('5504','08/25/2026',1500,True)}
    acts.update({b['id']:action('5354','08/25/2026',1500) for b in candidates})
    e=synthetic([a,*candidates],acts)
    result=rows(e,'5354',-150000)
    # Alternatives satisfy the original pair checks, while only the original
    # recorded identity can retain a corroborated/identified status.
    assert len(result)==4
    assert result[0]['Mapping Status']=='Existing QBO match corroborated'
    assert all(r['Mapping Status'].startswith('Suggested') for r in result[1:])
    assert all(r['Counterpart Account']=='5504' for r in result)


def test_ambiguity_remains_suggestions_and_wrong_bank_never_substituted():
    a=tx('a','5354',-150000,'Transfer to CHECKING xxx5504')
    b=tx('b','5504',150000,'Funds Transfer')
    c=tx('c','5504',150000,'Funds Transfer','2026-08-25')
    result=rows(synthetic([a,b,c]),'5354',-150000)
    assert len(result)==2 and all(r['Mapping Status'].startswith('Suggested') for r in result)
    wrong=tx('wrong','5528',150000,'Transfer from CHECKING xxx5354')
    r=rows(synthetic([a,wrong]),'5354',-150000)[0]
    assert r['Counterpart Account']=='5504' and r['Counterpart Amount'] is None


def test_no_reference_documented_match_and_coding_conflict():
    a=tx('a','5354',100000,'Funds Transfer','2026-05-04');b=tx('b','5420',-100000,'Funds Transfer','2026-05-04')
    r=rows(synthetic([a,b],{'a':action('5420','05/04/2026',1000),'b':action('5354','05/04/2026',1000,True)}),'5354',100000)[0]
    assert r['Counterpart Account']=='5420' and r['Evidence Score']>=.90
    a=tx('a','5354',95000,'Transfer from CHECKING xxx5471','2026-06-10');b=tx('b','5471',-95000,'Transfer to CHECKING xxx5354','2026-06-10')
    r=rows(synthetic([a,b],{'a':action('5384','06/09/2026',950,True)}),'5354',95000)[0]
    assert r['Counterpart Account']=='5471' and r['Coding Review'].startswith('Conflict:')
    assert r['Mapping Status']=='Bank transfer matched'


def test_intercompany_aliases_and_missing_0143():
    a=tx('a','5354',-650000,'Transfer to CHECKING xxx2400','2026-08-07')
    b=tx('b','2400',650000,'Funds Transfer','2026-08-07','Augusta')
    r=rows(synthetic([a,b],{'a':'Added to: Expense: Due To/From Augusta SW LLC 08/07/2026 $6,500.00','b':'Added to: Deposit: Due To/From NGA SW LLC 08/07/2026 $6,500.00'}),'5354',-650000)[0]
    assert r['Counterpart Company']=='Augusta' and r['Mapping Status']=='Bank transfer matched'
    a=tx('a','5354',20000,'Transfer from CHECKING xxx0143','2026-06-02')
    r=rows(synthetic([a]),'5354',20000)[0]
    assert r['Counterpart Account']=='0143' and r['Counterpart Company']=='JSB'
    assert r['Counterpart Amount'] is None and r['Counterpart Date'] is None


def test_window_both_directions_currency_reciprocal_and_duplicate_guards():
    for delta in (-3,-2,0,2,3):
        a=tx('a','5354',-10000,'Transfer to CHECKING xxx5504')
        b=tx('b','5504',10000,'Transfer from CHECKING xxx5354');b['date']+=timedelta(days=delta)
        e=synthetic([a,b]);assert bool(e.all_pairs)==(abs(delta)<=2)
    b['date']=a['date'];b['description']='Transfer from CHECKING xxx5384'
    assert not synthetic([a,b]).all_pairs
    b['description']='Transfer from CHECKING xxx5354';a['currency']='USD';b['currency']='EUR'
    assert not synthetic([a,b]).all_pairs
    b['currency']='USD';b['duplicate_count']=2
    assert rows(synthetic([a,b]),'5354',-10000)[0]['Mapping Status'].startswith('Suggested')


def test_engine_state_is_isolated():
    a=synthetic([tx('a','5354',20000,'Transfer from CHECKING xxx0143')])
    b=synthetic([tx('b','5354',30000,'Transfer from CHECKING xxx0143')])
    assert a.by_id.keys()!=b.by_id.keys()
    assert rows(a,'5354',20000)[0]['Source Amount']==200


def test_referenced_bank_with_unique_plain_counterpart_is_matched():
    source=tx('source','5354',-90000,'Transfer to CHECKING xxx5504')
    receipt=tx('receipt','5504',90000,'Deposit')
    result=rows(synthetic([source,receipt]),'5354',-90000)
    assert len(result)==1
    assert result[0]['Counterpart Account']=='5504' and result[0]['Counterpart Amount']==900
    assert result[0]['Mapping Status']=='Bank transfer matched'
    assert result[0]['Evidence Score']>.90


def test_counterpart_reference_also_includes_plain_focus_transaction():
    receipt=tx('receipt','5354',90000,'Deposit')
    payment=tx('payment','5504',-90000,'Transfer to CHECKING xxx5354')
    result=rows(synthetic([receipt,payment]),'5354',90000)
    assert len(result)==1 and result[0]['Counterpart Account']=='5504'
    assert result[0]['Mapping Status']=='Bank transfer matched'


def test_description_match_survives_unrelated_files_and_later_date_candidates():
    source=tx('source','5354',-90000,'Transfer to CHECKING xxx5504')
    receipt=tx('receipt','5504',90000,'Deposit')
    extra=[tx('later','5504',90000,'Deposit','2026-08-26'),tx('wrong-bank','5528',90000,'Deposit')]
    for dataset in ([source,receipt],[source,receipt,*extra]):
        result=rows(synthetic(dataset),'5354',-90000)
        assert result[0]['Mapping Status']=='Bank transfer matched'
        assert str(result[0]['Counterpart Date'])=='2026-08-25'
        assert result[0]['Counterpart Account']=='5504'
        assert all(r['Counterpart Account']!='5528' for r in result)


def test_intercompany_one_sided_reference_matches_exact_bank_and_closest_date():
    source=tx('source','5354',-20000,'Transfer to CHECKING xxx0143')
    receipt=tx('receipt','0143',20000,'Deposit',company='JSB')
    later=tx('later','0143',20000,'Deposit','2026-08-26',company='JSB')
    wrong=tx('wrong','0077',20000,'Deposit',company='JSB')
    result=rows(synthetic([source,receipt,later,wrong]),'5354',-20000)
    assert result[0]['Mapping Status']=='Bank transfer matched'
    assert result[0]['Counterpart Company']=='JSB'
    assert result[0]['Counterpart Account']=='0143'
    assert str(result[0]['Counterpart Date'])=='2026-08-25'


def test_no_reference_transfer_candidates_are_suggestions_without_inventing_identity():
    payment=tx('payment','5354',-90000,'Funds Transfer')
    receipt=tx('receipt','5504',90000,'Deposit')
    result=rows(synthetic([payment,receipt]),'5354',-90000)
    assert len(result)==1 and result[0]['Counterpart Amount']==900
    assert result[0]['Mapping Status'].startswith('Suggested') and .5<=result[0]['Evidence Score']<=.9
    ordinary=rows(synthetic([tx('x','5354',-90000,'Grocery purchase'),tx('y','5504',90000,'Sales deposit')]),'5354',-90000)
    assert ordinary[0]['Mapping Status'].startswith('Suggested') and ordinary[0]['Evidence Score']<.5


def test_exact_date_unique_transfers_without_account_numbers_are_high_confidence():
    for company,account in [('NGASW','5504'),('JSB','0143')]:
        a=tx('a','5354',-90000,'Funds Transfer')
        b=tx('b',account,90000,'Funds Transfer received',company=company)
        result=rows(synthetic([a,b]),'5354',-90000)
        assert result[0]['Mapping Status']=='Bank transfer matched'
        assert result[0]['Evidence Score']==.95
        assert result[0]['Counterpart Company']==company


def test_transfer_window_rule_keeps_ties_unverified_and_inferred_in_review():
    a=tx('a','5354',-90000,'Funds Transfer')
    b=tx('b','5504',90000,'Funds Transfer received')
    variants=[
        [a,b,tx('c','5504',90000,'Transfer credit')],
        [a,{**b,'ownership_verified':False}],
        [a,{**b,'direction_basis':'Inferred direction'}],
        [a,{**b,'duplicate_count':2}],
    ]
    for dataset in variants:
        result=rows(synthetic(dataset),'5354',-90000)
        assert result and all(r['Mapping Status'].startswith('Suggested') for r in result)


def test_unique_account_free_transfers_are_supported_through_two_days():
    for gap in (0,1,2):
        a=tx('a','5354',-90000,'Funds Transfer')
        b=tx('b','5504',90000,'Funds Transfer received',day='2026-08-'+str(25+gap))
        result=rows(synthetic([a,b]),'5354',-90000)[0]
        assert result['Evidence Score']==.95
        assert result['Mapping Status']=='Bank transfer matched'
