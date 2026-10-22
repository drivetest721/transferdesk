"""Review navigation and presentation, shared by initial builds and repairs."""
from openpyxl.styles import Font, PatternFill, Alignment


def format_review(wb):
    tx = wb['All Transactions']
    tx_rows = {tx.cell(i, 1).value: i for i in range(2, tx.max_row + 1)}
    sources = wb['Source Inventory']
    source_rows = {sources.cell(i, 1).value: i for i in range(2, sources.max_row + 1)}
    pairs = wb['Candidate Pairs']
    review = wb['Review Decisions']
    if 'Priority Review' in wb:
        del wb['Priority Review']
    priority = wb.create_sheet('Priority Review', 1)
    priority.append(['Pair ID', 'Sender', 'Sender account', 'Out date', 'Receiver', 'Receiver account', 'In date', 'Amount', 'Supporting evidence', 'Status'])
    for row in pairs.iter_rows(min_row=2):
        rn = row[0].row
        for idx in (1, 6):
            row[idx].hyperlink = f"#'All Transactions'!A{tx_rows[row[idx].value]}"
            row[idx].font = Font(color='0563C1', underline='single')
        review.cell(rn, 1).hyperlink = f"#'Candidate Pairs'!A{rn}"
        evidence = row[25].value
        if evidence in ('Reciprocal account hints', 'One-sided account hint supports counterpart'):
            priority.append([row[0].value, row[2].value, row[3].value, row[4].value, row[7].value, row[8].value, row[9].value, row[11].value, evidence, 'Unverified; accountant review required'])
            priority.cell(priority.max_row, 1).hyperlink = f"#'Candidate Pairs'!A{rn}"
        if 'conflict' in str(evidence).lower():
            for c in row:
                c.fill = PatternFill('solid', fgColor='FCE4D6')
        row[11].number_format = '#,##0.00;[Red](#,##0.00)'
    for row in tx.iter_rows(min_row=2):
        row[7].hyperlink = f"#'Source Inventory'!A{source_rows[row[7].value]}"
        row[4].number_format = '#,##0.00;[Red](#,##0.00)'
    for row in review.iter_rows(min_row=2):
        for c in row[1:8]:
            c.fill = PatternFill('solid', fgColor='FFF2CC')
    for s in (priority,):
        s.freeze_panes = 'A2'
        s.auto_filter.ref = s.dimensions
        s.sheet_view.showGridLines = False
        s.row_dimensions[1].height = 32
        for c in s[1]:
            c.fill = PatternFill('solid', fgColor='17365D')
            c.font = Font(color='FFFFFF', bold=True)
            c.alignment = Alignment(wrap_text=True)
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width = min(52, max(16, max(len(str(c.value or '')) for c in col) + 2))
        for row in s.iter_rows(min_row=2):
            for i in (3, 6):
                row[i].number_format = 'yyyy-mm-dd'
            row[7].number_format = '#,##0.00'
    wb['Start Here'].append(['Priority Review', 'Start with the account-hint-supported shortlist. These are leads, not verified transfers. Candidate Pairs retains all amount/date candidates and reference conflicts.'])


if __name__ == '__main__':
    from pathlib import Path
    import openpyxl
    p = Path(__file__).parent / 'output/Augusta_NGASW_Intercompany_Review.xlsx'
    w = openpyxl.load_workbook(p)
    format_review(w)
    w.save(p)
    print('Navigation, shortlist and review formatting saved.')
