"""Transparent capacity-planning model; independent of retained database space."""
def planning_estimate():
    # Budget for two parsed bank entries with statement bytes, a match result,
    # six activity records, one review/note, and an index/growth allowance.
    assumptions={'bank_entries_per_transfer':2,'bytes_per_bank_entry':1536,
                 'match_result_bytes':4096,'activity_records_per_transfer':6,
                 'bytes_per_activity_record':1024,'review_and_note_bytes':1024,
                 'allocation_multiplier':1.5}
    a=assumptions
    per_transfer=(a['bank_entries_per_transfer']*a['bytes_per_bank_entry']+a['match_result_bytes']+
                  a['activity_records_per_transfer']*a['bytes_per_activity_record']+a['review_and_note_bytes'])*a['allocation_multiplier']
    return {'estimated_mb_per_1000':round(per_transfer*1000/1048576,2),'estimate_source':'planning',
            'estimate_assumptions':assumptions,
            'basis':'Planning budget: two bank entries, one matching result, six activity records and one review/note per transfer, with a 50% allowance for indexes and growth. Larger descriptions, extra notes, repeated runs and retained files can increase usage. Backups are excluded.'}
