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
                refs=', '.join(base['description_references'])
                reason=('Description names account '+refs+'. ' if refs else '')+'; '.join(reasons)
                if suggestion:reason=f'Option {option_index} of {len(options)}. Suggested counterpart for review, NOT a confirmed mapping. '+reason
                elif existing:reason+='; Recognizes an existing QBO match; no new posting or approval.'
                elif strong:reason+='; Bank pair identified; no accounting entry is posted or approved.'
                values.append([a['date'],'Money out' if a['cents']<0 else 'Money in',a['company'],a['account'],a['description'],a['cents']/100,
                               b['company'] if b else None,b['account'] if b else None,b['date'] if b else None,
                               b['description'] if b else None,b['cents']/100 if b else None,score/100,status,reason,
                               'Conflict: historical QBO coding differs from this counterpart' if coding_conflict else 'No coding conflict detected' if b else 'No counterpart available'])
                audit=dict(base)
                audit.update(excel_row=len(values)+1,confidence=score,colour=confidence_colour(score),proposal_id=b['id'] if b else None,
                    counterpart_ids=[b['id']] if b else [],existing_recorded_match_id=b['id'] if existing else None,
                    mapping_status=status,mapped_counterpart_ids=[b['id']] if strong else [],posting_approved=approved,
                    bank_pair_identified=strong,coding_conflict=coding_conflict,strict_checks_passed=strong,
                    is_suggestion=suggestion,option_number=option_index,option_count=len(options),reasons=reason)
                audit['comment']='This row is a SUGGESTION, not confirmed.\n' if suggestion else 'Bank-pair evidence; no posting approval.\n'
                audit['comment']+='Source: '+a['file']+':'+str(a['source_row'])
                if b:audit['comment']+='\nCounterpart: '+b['file']+':'+str(b['source_row'])+'\nHistorical action: '+' | '.join(x['action'] for x in categorized_evidence.get(b['id'],[]))
                expanded_audits.append(audit)
                if strong:
                    source_record.update(mapping_status=status,posting_approved=approved,coding_conflict=coding_conflict,
                                         existing_recorded_match_id=b['id'] if existing else None)
            source_audits.append(source_record)
        frames[name]=pd.DataFrame(values,columns=columns)
    globals()['source_review_audit']=source_audits
    globals()['export_row_audit']=expanded_audits
    return frames,omitted
