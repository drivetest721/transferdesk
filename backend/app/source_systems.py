"""Where transactions, transfers and matching runs came from.

Stored in the source_system column of runs, transaction_observations and
match_candidates so the origin can be filtered and reported in the database.
"""
AV_EXTENSION='AV_EXTENSION'          # Passive QBO capture by the AccuVelocity Chrome extension.
QBO_JSON_IMPORT='QBO_JSON_IMPORT'    # A QBO pending-transactions JSON file supplied by a user.
MOCK_BROWSER='MOCK_BROWSER'          # Local mock Banking page (testing only).
FILE_UPLOAD='FILE_UPLOAD'            # Bank statement files uploaded on Import bank files.
MIXED='MIXED'                        # A run combining more than one of the above.

BY_CAPTURE_METHOD={'PASSIVE_QBO_BROWSER':AV_EXTENSION,'USER_SUPPLIED_QBO_JSON':QBO_JSON_IMPORT,'MOCK_BROWSER':MOCK_BROWSER}


def for_pending_row(row):
    return BY_CAPTURE_METHOD.get((row or {}).get('capture_method'),QBO_JSON_IMPORT)


def for_transaction(transaction):
    pending=transaction.get('pending_observation')
    return for_pending_row(pending) if pending else FILE_UPLOAD


def combined(values):
    values={v for v in values if v}
    if not values:return FILE_UPLOAD
    return values.pop() if len(values)==1 else MIXED
