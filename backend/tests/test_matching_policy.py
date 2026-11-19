import pytest
from backend.app.services.results import status_category
from backend.tests.helpers import synthetic,tx
from backend.tests.test_engine import rows


@pytest.mark.parametrize('score,expected',[(.4999,'manual'),(.5,'suggested'),(.9,'suggested'),(.9001,'matched'),(.95,'matched')])
def test_score_boundaries(score,expected):
    assert status_category({'matchStatus':'matched','score':score})==expected


def test_high_score_cannot_bypass_ambiguity_missing_counterpart_or_bank_exception():
    assert status_category({'matchStatus':'suggested','score':.99})=='suggested'
    assert status_category({'matchStatus':'unresolved','score':.99})=='missing'
    assert status_category({'matchStatus':'matched','score':.99,'approvalBlocked':True})=='suggested'


def test_plain_descriptions_are_compared_but_not_automatically_identified():
    a=tx('a','5354',-50000,'Payment')
    options=[tx(str(i),'5504',50000,'Deposit '+str(i)) for i in range(8)]
    result=rows(synthetic([a,*options]),'5354',-50000)
    assert len(result)==4
    assert all(r['Evidence Score']<.5 for r in result)
    assert all(r['Mapping Status'].startswith('Suggested') for r in result)


@pytest.mark.parametrize('gap,score',[(0,.95),(1,.93),(2,.91)])
def test_unique_bank_reference_is_ready_above_90_within_date_window(gap,score):
    a=tx('a','5354',-50000,'Transfer to CHECKING xxx5504')
    b=tx('b','5504',50000,'Deposit',day='2026-08-'+str(25+gap))
    result=rows(synthetic([a,b]),'5354',-50000)[0]
    assert result['Evidence Score']==score
    assert result['Mapping Status']=='Bank transfer matched'


def test_plain_suggestions_survive_notebook_excel_export(tmp_path):
    import openpyxl
    engine=synthetic([tx('a','5354',-50000,'Payment'),tx('b','5504',50000,'Deposit')])
    target=tmp_path/'review.xlsx'
    engine.export_workbook(target,engine.tables)
    book=openpyxl.load_workbook(target)
    assert book['Interbank'].cell(2,8).value=='5504'
    assert book['Interbank'].cell(2,13).value.startswith('Suggested')
