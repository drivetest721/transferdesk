def build_review_tables():
    """Show every valid candidate; label suggestions distinctly from accepted bank-pair identities."""
    candidate_frames,omitted=build_candidate_review()
    columns=['Date','Transaction','Source Company','Source Account','Source Description','Source Amount',
             'Counterpart Company','Counterpart Account','Counterpart Date','Counterpart Description','Counterpart Amount',
             'Evidence Score','Mapping Status','Reason','Coding Review']
    base_audits={(a['sheet'],a['excel_row']):a for a in export_row_audit}
    frames={};expanded_audits=[];source_audits=[]
    for name,frame in candidate_frames.items():
        values=[]
        for rn,_ in enumerate(frame.itertuples(index=False,name=None),2):
            base=dict(base_audits[(name,rn)]);a=by_id[base['focus_id']]
            options=[by_id[tid] for tid in base['counterpart_ids']]
            strong=bool(base['unique_supported_match'] and len(options)==1 and bank_identity_support(a,options[0]))
            source_record=dict(base)
            source_record['bank_pair_identified']=strong
            source_record['strict_checks_passed']=strong
            source_record['mapped_counterpart_ids']=[options[0]['id']] if strong else []
            source_record['proposal_id']=options[0]['id'] if options else None
            source_record['mapping_status']='Suggestions available - not confirmed' if options and not strong else 'Not mapped - no valid counterpart'
            for option_index,b in enumerate(options or [None],1):
                suggestion=bool(b and not strong)
                existing=bool(strong and existing_qbo_match_corroborated(a,b))
                currencies=bool(b and a['currency'] and b['currency'] and a['currency']==b['currency'])
                reviewed=bool(b and any(p['decision']=='Confirmed' and p['status']=='Confirmed' and {p['a'],p['b']}=={a['id'],b['id']} for p in all_pairs))
                approved=bool(strong and currencies and reviewed)
                coding_conflict=bool(b and not historical_pair_allowed(a,b))
                score,reasons=pair_confidence(a,b,strong) if b else (0,['No account-consistent opposite transfer within the configured date window'])
                if existing:status='Existing QBO match corroborated'
                elif approved:status='Mapped - reviewed and validated'
                elif strong and any(t.get('origin')!='Raw' for t in (a,b)):status='Bank transfer matched - categorized counterpart'
                elif strong:status='Bank transfer matched'
                elif suggestion and (a['duplicate_count']>1 or b['duplicate_count']>1):status='Suggested - repeated rows; not confirmed'
                elif suggestion and coding_conflict:status='Suggested - coding conflict; not confirmed'
                elif suggestion and len(options)>1:status='Suggested - multiple options; not confirmed'
                elif suggestion:status='Suggested - not confirmed'
                else:status='No valid suggestion - counterpart missing'
                account_only=None
                if not b:
                    reference_accounts=set(base['description_references']) or historical_targets(a)[0]
                    identified=[(company,acct) for acct in reference_accounts for company in verified_bank_owners.get(acct,set())]
                    if len(identified)==1:
                        account_only=identified[0];status='Account identified - counterpart transaction missing'
                refs=', '.join(base['description_references'])
                reason=('Description names account '+refs+'. ' if refs else '')+'; '.join(reasons)
                if suggestion:reason=f'Option {option_index} of {len(options)}. Suggested counterpart for review, NOT a confirmed mapping. '+reason
                elif existing:reason+='; Recognizes an existing QBO match; no new posting or approval.'
                elif strong:reason+='; Bank pair identified; no accounting entry is posted or approved.'
                if account_only:reason+=f'; Description/ownership identifies {account_only[0]} account {account_only[1]}. Expected opposite amount {-a["cents"]/100:,.2f} within ±{DATE_WINDOW_DAYS} days was not found. Counterpart date/description/amount are unknown, not invented.'
                values.append([a['date'],'Money out' if a['cents']<0 else 'Money in',a['company'],a['account'],a['description'],a['cents']/100,
                               b['company'] if b else account_only[0] if account_only else None,b['account'] if b else account_only[1] if account_only else None,b['date'] if b else None,
                               b['description'] if b else None,b['cents']/100 if b else None,score/100,status,reason,
                               'Conflict: historical QBO coding differs from this counterpart' if coding_conflict else 'No coding conflict detected' if b else 'No counterpart available'])
                audit=dict(base)
                audit.update(excel_row=len(values)+1,confidence=score,colour=confidence_colour(score),proposal_id=b['id'] if b else None,
                    counterpart_ids=[b['id']] if b else [],existing_recorded_match_id=b['id'] if existing else None,
                    mapping_status=status,mapped_counterpart_ids=[b['id']] if strong else [],posting_approved=approved,
                    bank_pair_identified=strong,coding_conflict=coding_conflict,strict_checks_passed=strong,
                    is_suggestion=suggestion,is_account_only=bool(account_only),option_number=option_index,option_count=len(options),reasons=reason)
                audit['comment']='This row is a SUGGESTION, not confirmed.\n' if suggestion else 'Bank-pair evidence; no posting approval.\n'
                audit['comment']+='Source: '+a['file']+':'+str(a['source_row'])
                if b:audit['comment']+='\nCounterpart: '+b['file']+':'+str(b['source_row'])+'\nHistorical action: '+' | '.join(x['action'] for x in categorized_evidence.get(b['id'],[]))
                expanded_audits.append(audit)
                if strong:
                    source_record.update(mapping_status=status,posting_approved=approved,coding_conflict=coding_conflict,
                                         existing_recorded_match_id=b['id'] if existing else None)
                elif not b:source_record['mapping_status']=status
            source_audits.append(source_record)
        frames[name]=pd.DataFrame(values,columns=columns)
    globals()['source_review_audit']=source_audits
    globals()['export_row_audit']=expanded_audits
    return frames,omitted



def export_workbook(path,tables):
    book=openpyxl.Workbook();book.remove(book.active)
    audit_lookup={(a['sheet'],a['excel_row']):a for a in export_row_audit}
    for name,frame in tables.items():
        s=book.create_sheet(name);s.append(list(frame.columns))
        for rn,values in enumerate(frame.itertuples(index=False,name=None),2):
            s.append([None if pd.isna(v) else v for v in values]);audit=audit_lookup[(name,rn)]
            for c in s[rn]:
                if c.data_type=='f':c.data_type='s'
                c.fill=PatternFill('solid',fgColor=audit['colour'])
                c.alignment=Alignment(vertical='top',wrap_text=c.column in (5,10,13,14))
            for col in (1,9):s.cell(rn,col).number_format='mm/dd/yyyy'
            for col in (4,8):s.cell(rn,col).number_format='@'
            for col in (6,11):s.cell(rn,col).number_format='#,##0.00;(#,##0.00)'
            s.cell(rn,12).number_format='0%';s.cell(rn,14).comment=Comment(audit['comment'],'Source evidence')
            if audit['coding_conflict']:s.cell(rn,15).fill=PatternFill('solid',fgColor='FFEB9C')
            s.row_dimensions[rn].height=45
            if audit.get('is_suggestion'):assert all(s.cell(rn,col).value is not None for col in range(7,12))
            elif audit.get('is_account_only'):assert all(s.cell(rn,col).value is None for col in range(9,12))
            elif not audit['strict_checks_passed']:assert all(s.cell(rn,col).value is None for col in range(7,12))
            if audit['bank_pair_identified']:
                assert audit['mapped_counterpart_ids'] and audit['strict_checks_passed']
            else:assert not audit['mapped_counterpart_ids']
        s.freeze_panes='G2';s.auto_filter.ref=s.dimensions;s.sheet_view.showGridLines=True;s.sheet_view.zoomScale=85
        s.row_dimensions[1].height=32
        for c in s[1]:c.font=Font(name='Calibri',size=11,bold=True);c.alignment=Alignment(wrap_text=True)
        for col in s.columns:
            heading=str(col[0].value)
            width=50 if 'Description' in heading else 65 if heading in ('Reason','Coding Review') else 35 if heading=='Mapping Status' else 22
            s.column_dimensions[col[0].column_letter].width=width
        s.cell(1,12).comment=Comment('Rule-based evidence score, not accuracy or certainty. Green >85%, red <50%, yellow 50–85%. A green candidate is NOT automatically mapped. See Mapping Status.','Mapping policy')
        s.cell(1,7).comment=Comment('Check Mapping Status. Existing QBO match corroborated recognizes an already recorded match whose other account/date/amount agree on both sides. Bank transfer matched identifies a unique compatible raw bank pair. Coding Review independently flags prior accounting conflicts. Valid but uncertain counterparts are shown as Suggested - not confirmed, with one row per option. No valid counterpart means blank fields. No new posting or approval is created.','Mapping policy')
    book.save(path)
    check=openpyxl.load_workbook(path,read_only=True,data_only=False)
    assert check.sheetnames==['Interbank','Intercompany']
    for name,frame in tables.items():
        assert check[name].max_column==15 and check[name].max_row-1==len(frame)
    check.close()
