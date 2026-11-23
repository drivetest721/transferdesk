"""Accountant-facing Excel generated from persisted run results and reviews."""
from io import BytesIO
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from .runner import FIELDS

HEADERS=['Date','Transaction','Source Company','Source Account','Source Description','Source Amount',
         'Counterpart Company','Counterpart Account','Counterpart Date','Counterpart Description','Counterpart Amount',
         'Evidence Score','Mapping Status','Reason','Coding Review','Accountant Decision','Review Note',
         'Reviewed Candidate','Review Saved At','QBO Accounting Status','Verified QBO IDs','QBO Verified At','Bank-feed Matching']


def result_workbook(rows,reviews=None,decisions_only=False):
    reviews=reviews or {}
    book=openpyxl.Workbook();book.remove(book.active)
    for kind in ('Interbank','Intercompany',*(['Unclassified'] if any(r['kind']=='Unclassified' for r in rows) else [])):
        sheet=book.create_sheet(kind);sheet.append(HEADERS)
        for row in rows:
            if row['kind']!=kind:continue
            review=reviews.get(row['sourceId'])
            if decisions_only and not review:continue
            values=[row.get(k) for k in FIELDS]
            for i in (0,8):
                if values[i]:values[i]=datetime.fromisoformat(values[i]).replace(tzinfo=None)
            values += [review['decision'] if review else None,review['note'] if review else None,
                       ('Yes' if review['candidate_id']==row['id'] else 'No') if review else None,
                       datetime.fromisoformat(review['time']).replace(tzinfo=None) if review else None]
            posting=row.get('qboPosting') or {};receipts=posting.get('receipts',[])
            values += [posting.get('source_status',posting.get('status')),', '.join((r.get('company','')+': '+r.get('entity_type','')+' #'+r.get('qbo_id','')).strip() for r in receipts),
                       max((r.get('verified_at','') for r in receipts),default=''),
                       'Match downloaded bank items in QBO' if receipts else '']
            sheet.append(values)
            colour='C6EFCE' if row['score']>=.95 else 'FFC7CE' if row['score']<.75 else 'FFEB9C'
            for cell in sheet[sheet.max_row]:
                if cell.data_type=='f':cell.data_type='s'
                cell.fill=PatternFill('solid',fgColor=colour)
                cell.alignment=Alignment(vertical='top',wrap_text=True)
            for col in (1,9):sheet.cell(sheet.max_row,col).number_format='mm/dd/yyyy - ddd'
            for col in (4,8):sheet.cell(sheet.max_row,col).number_format='@'
            for col in (6,11):sheet.cell(sheet.max_row,col).number_format='#,##0.00;(#,##0.00)'
            sheet.cell(sheet.max_row,12).number_format='0%'
            sheet.cell(sheet.max_row,19).number_format='mm/dd/yyyy - ddd hh:mm AM/PM'
        for cell in sheet[1]:
            cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='256D1B');cell.alignment=Alignment(wrap_text=True)
        for i,header in enumerate(HEADERS,1):
            sheet.column_dimensions[openpyxl.utils.get_column_letter(i)].width=55 if header in ('Reason','Coding Review') else 45 if 'Description' in header or header=='Review Note' else 24
        sheet.freeze_panes='G2';sheet.auto_filter.ref=sheet.dimensions;sheet.row_dimensions[1].height=32
    groups={r['groupReconciliation']['id']:r['groupReconciliation'] for r in rows if r.get('groupReconciliation')}
    if groups:
        sheet=book.create_sheet('Group members')
        sheet.append(['Sr no','Group reference','Company','Bank account','Date','Description','Signed amount','Currency','Source file','Source row'])
        ordinal=0
        for group in groups.values():
            for member in group['outgoing']+group['incoming']:
                ordinal+=1
                sheet.append([ordinal,group['id'],member['company'],member['account'],
                              datetime.fromisoformat(member['date']),member['description'],member['amount'],member['currency'],
                              member['provenance']['filename'],member['provenance']['row']])
                sheet.cell(sheet.max_row,5).number_format='mm/dd/yyyy - ddd'
                sheet.cell(sheet.max_row,7).number_format='#,##0.00;(#,##0.00)'
                for cell in sheet[sheet.max_row]:
                    if cell.data_type=='f':cell.data_type='s'
        for cell in sheet[1]:
            cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='256D1B')
        for column in range(1,11):sheet.column_dimensions[openpyxl.utils.get_column_letter(column)].width=50 if column in (6,9) else 25
        sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
    buffer=BytesIO();book.save(buffer);return buffer.getvalue()
