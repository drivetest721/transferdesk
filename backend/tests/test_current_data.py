from backend.app.current_data import statement_coverage


def test_coverage_preserves_old_months_and_scopes_overlaps_to_the_same_bank():
    def file(bank,path,first,last):
        return {'company':'A','bank_account_id':bank,'path':path,'first_date':first,'last_date':last,'role':'raw'}
    batches={
        'new':{'files':[file('checking','new.csv','2026-06-01','2026-06-30')]},
        'old':{'files':[file('checking','old.csv','2026-05-01','2026-06-30'),file('payroll','payroll.csv','2026-06-01','2026-06-30')]},
    }
    coverage=statement_coverage(batches)
    assert coverage[('new','new.csv')]==[]
    assert coverage[('old','old.csv')]==[('2026-06-01','2026-06-30')]
    assert coverage[('old','payroll.csv')]==[]
