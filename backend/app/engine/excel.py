"""Shared excel logic extracted from the validated notebook; no execution on import."""
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import csv
import hashlib
import json
import re
import sqlite3
import sys
import pandas as pd
import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill, Alignment

class ExcelMixin:

    def excel_safe(self, value):
        return value if hasattr(value, 'year') else value

    def export_workbook(self, path, tables):
        # Notebook exports must describe balanced groups exactly as API exports
        # do, rather than reverting to arbitrary candidate rows from the tables.
        if hasattr(self,'input_metadata'):
            result=self.result()
            if result.summary.get('reconciled_groups'):
                from .downloads import result_workbook
                represented={a['focus_id'] for a in self.export_row_audit}
                rows=[r for r in result.rows if r['kind'] in tables and r['sourceId'] in represented]
                Path(path).write_bytes(result_workbook(rows))
                return
        book = openpyxl.Workbook()
        book.remove(book.active)
        audit_lookup = {(a['sheet'], a['excel_row']): a for a in self.export_row_audit}
        for name, frame in tables.items():
            s = book.create_sheet(name)
            s.append(list(frame.columns))
            for rn, values in enumerate(frame.itertuples(index=False, name=None), 2):
                s.append([None if pd.isna(v) else v for v in values])
                audit = audit_lookup[name, rn]
                for c in s[rn]:
                    if c.data_type == 'f':
                        c.data_type = 's'
                    c.fill = PatternFill('solid', fgColor=audit['colour'])
                    c.alignment = Alignment(vertical='top', wrap_text=c.column in (5, 10, 13, 14))
                for col in (1, 9):
                    s.cell(rn, col).number_format = 'mm/dd/yyyy - ddd'
                for col in (4, 8):
                    s.cell(rn, col).number_format = '@'
                for col in (6, 11):
                    s.cell(rn, col).number_format = '#,##0.00;(#,##0.00)'
                s.cell(rn, 12).number_format = '0%'
                s.cell(rn, 14).comment = Comment(audit['comment'], 'Source evidence')
                if audit['coding_conflict']:
                    s.cell(rn, 15).fill = PatternFill('solid', fgColor='FFEB9C')
                s.row_dimensions[rn].height = 45
                if audit.get('is_suggestion'):
                    assert all((s.cell(rn, col).value is not None for col in range(7, 12)))
                elif audit.get('is_account_only'):
                    assert all((s.cell(rn, col).value is None for col in range(9, 12)))
                elif not audit['strict_checks_passed'] and not audit.get('is_suggestion'):
                    assert all((s.cell(rn, col).value is None for col in range(7, 12)))
                if audit['bank_pair_identified']:
                    assert audit['mapped_counterpart_ids'] and audit['strict_checks_passed']
                else:
                    assert not audit['mapped_counterpart_ids']
            s.freeze_panes = 'G2'
            s.auto_filter.ref = s.dimensions
            s.sheet_view.showGridLines = True
            s.sheet_view.zoomScale = 85
            s.row_dimensions[1].height = 32
            for c in s[1]:
                c.font = Font(name='Calibri', size=11, bold=True)
                c.alignment = Alignment(wrap_text=True)
            for col in s.columns:
                heading = str(col[0].value)
                width = 50 if 'Description' in heading else 65 if heading in ('Reason', 'Coding Review') else 35 if heading == 'Mapping Status' else 22
                s.column_dimensions[col[0].column_letter].width = width
            s.cell(1, 12).comment = Comment('Rule-based evidence score, not accuracy or certainty. Green >=95%, red <75%, yellow 75% to below 95%. A green candidate is NOT automatically mapped. See Mapping Status.', 'Mapping policy')
            s.cell(1, 7).comment = Comment('Check Mapping Status. Existing QBO match corroborated recognizes an already recorded match whose other account/date/amount agree on both sides. Bank transfer matched identifies a unique compatible raw bank pair. Coding Review independently flags prior accounting conflicts. Valid but uncertain counterparts are shown as Suggested - not confirmed, with one row per option. No valid counterpart means blank fields. No new posting or approval is created.', 'Mapping policy')
        book.save(path)
        check = openpyxl.load_workbook(path, read_only=True, data_only=False)
        assert check.sheetnames == list(tables)
        for name, frame in tables.items():
            assert check[name].max_column == 15 and check[name].max_row - 1 == len(frame)
        check.close()
