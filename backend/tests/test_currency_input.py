import pytest
from backend.tests.test_admin import admin,company
from backend.app.currency_input import normalize_currency

@pytest.mark.parametrize('value,code',[('$','USD'),(' us$ ','USD'),('usd','USD'),('€','EUR'),('£','GBP'),('₹','INR'),('¥','JPY'),('C$','CAD'),('A$','AUD'),('CN¥','CNY'),('R$','BRL'),('',''),(None,'')])
def test_symbols_are_explicit_codes_and_empty_remains_unknown(value,code):
    assert (normalize_currency(value) or '')==code

def test_bank_create_and_edit_accept_symbols_without_storing_ambiguous_symbols(admin):
    co=company(admin)
    response=admin.post('/api/admin/companies/'+co['id']+'/accounts',json={'name':'Checking','bank_name':'Bank','last_four':'1234','currency':'$'})
    assert response.status_code==201,response.text
    bank=response.json();assert bank['currency']=='USD'
    for entered,code in [('€','EUR'),('C$','CAD'),('inr','INR'),('',None)]:
        response=admin.post('/api/admin/accounts/'+bank['id'],json={'name':'Checking','bank_name':'Bank','currency':entered,'expected_version':bank['version']})
        assert response.status_code==200,response.text
        bank=response.json();assert bank['currency']==code
    bad=admin.post('/api/admin/accounts/'+bank['id'],json={'name':'Checking','bank_name':'Bank','currency':'not-a-currency','expected_version':bank['version']})
    assert bad.status_code==422

def test_company_reporting_currency_uses_same_normalization(admin):
    response=admin.post('/api/admin/companies',json={'code':'SYMBOL','name':'Symbol company','details':{'reporting_currency':'$'}})
    assert response.status_code==201,response.text
    assert response.json()['details']['reporting_currency']=='USD'
