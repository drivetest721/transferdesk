"""Normalize explicit currency symbols to codes before storing bank metadata."""
import re
from typing import Annotated
from pydantic import BeforeValidator

SYMBOL_CODES={
    '$':'USD','US$':'USD','USD$':'USD','$USD':'USD',
    'C$':'CAD','CA$':'CAD','CAD$':'CAD',
    'A$':'AUD','AU$':'AUD','AUD$':'AUD',
    'NZ$':'NZD','S$':'SGD','SG$':'SGD','HK$':'HKD',
    'MX$':'MXN','R$':'BRL',
    '€':'EUR','£':'GBP','₹':'INR','¥':'JPY','JP¥':'JPY',
    'CN¥':'CNY','RMB':'CNY','₩':'KRW','₽':'RUB','₺':'TRY',
    '₫':'VND','฿':'THB','₱':'PHP','₪':'ILS','₦':'NGN',
}

def normalize_currency(value):
    if value is None:return None
    if not isinstance(value,str):raise ValueError('Enter a currency code or symbol, for example USD, $, EUR or €.')
    code=value.strip().upper()
    if not code:return None
    code=SYMBOL_CODES.get(code,code)
    if not re.fullmatch(r'[A-Z]{3}',code):
        raise ValueError('Use a three-letter currency code or supported symbol, for example USD/$, EUR/€, GBP/£ or INR/₹. Use CAD, AUD or CNY to specify those currencies.')
    return code

CurrencyInput=Annotated[str|None,BeforeValidator(normalize_currency)]
ReportingCurrencyInput=Annotated[str,BeforeValidator(lambda value:normalize_currency(value) or '')]
