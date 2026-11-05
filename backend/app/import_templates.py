"""Plain raw-transaction templates that can be uploaded without extra report sheets."""
from io import BytesIO,StringIO
import csv
from datetime import date
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from openpyxl import Workbook
from openpyxl.comments import Comment
from .database import accounts

router=APIRouter(prefix='/api')
HEADERS=['Date','Account','Description','Amount','Currency']

def template_rows(request,bank_account_id):
    account,currency='5354',''
    if bank_account_id:
        with request.app.state.storage.connection() as db:
            bank=db.sa.execute(select(accounts).where(accounts.c.id==bank_account_id)).mappings().first()
        if not bank:raise HTTPException(404,'Choose a registered bank account')
        account,currency=bank['last_four'],bank['currency'] or ''
    target='5354' if account=='5504' else '5504'
    sender='5528' if account=='5471' else '5471'
    return [list(HEADERS),['2026-06-10',account,'Sample transfer to CHECKING xxx'+target,-100.00,currency],['2026-06-11',account,'Sample transfer from CHECKING xxx'+sender,250.00,currency]]

@router.get('/import-template.csv')
def csv_template(request:Request,bank_account_id:str|None=None):
    output=StringIO(newline='');csv.writer(output).writerows(template_rows(request,bank_account_id))
    return Response(output.getvalue().encode('utf-8-sig'),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="Raw_Transactions_Template.csv"'})

@router.get('/import-template.xlsx')
def excel_template(request:Request,bank_account_id:str|None=None):
    book=Workbook();sheet=book.active;sheet.title='Raw transactions'
    for row in template_rows(request,bank_account_id):sheet.append(row)
    for row in sheet.iter_rows(min_row=2):
        row[0].value=date.fromisoformat(row[0].value);row[0].number_format='yyyy-mm-dd'
        row[1].number_format='@';row[3].number_format='0.00'
    for column,width in zip('ABCDE',[16,14,58,16,12]):sheet.column_dimensions[column].width=width
    sheet['A1'].comment=Comment('Use YYYY-MM-DD dates. Replace both example rows with your own raw transactions.','Transfer Desk')
    sheet['B1'].comment=Comment('Source bank last four digits, including leading zeroes. Must match the bank selected during upload. Account numbers in Description can refer to the other bank.','Transfer Desk')
    sheet['D1'].comment=Comment('Signed amount: negative for money out, positive for money in. Maximum two decimal places.','Transfer Desk')
    sheet['E1'].comment=Comment('Optional ISO currency code. Use the actual bank currency; never assume a currency.','Transfer Desk')
    sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
    stream=BytesIO();book.save(stream)
    return Response(stream.getvalue(),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="Raw_Transactions_Template.xlsx"'})
