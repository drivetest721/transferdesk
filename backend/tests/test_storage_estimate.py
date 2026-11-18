from backend.app.storage_estimate import planning_estimate

def test_planning_budget_is_available_without_transactions_and_reconciles():
    result=planning_estimate();a=result['estimate_assumptions']
    expected=(2*1536+4096+6*1024+1024)*1.5*1000/1048576
    assert result['estimated_mb_per_1000']==round(expected,2)==20.51
    assert result['estimate_source']=='planning'
    assert a['activity_records_per_transfer']==6
    assert 'Backups are excluded' in result['basis']
