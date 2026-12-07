"""Keep reset recovery history out of current operational lists."""
import json
from sqlalchemy import select
from .database import workspace_preferences

RESET_KEY='operational_data_reset'


def reset_cutoff(storage):
    with storage.connection() as db:
        value=db.sa.execute(select(workspace_preferences.c.data).where(workspace_preferences.c.key==RESET_KEY)).scalar_one_or_none()
    return json.loads(value)['reset_at'] if value else ''


def statement_coverage(batches):
    """Newest bank/date coverage wins, without collapsing equal real entries.

    Batches must be ordered newest first, as in the matching source policy.
    Values are the newer date ranges that a file must exclude.
    """
    coverage={};files={}
    for identifier,batch in batches.items():
        for file in batch.get('files',[]):
            if file.get('role','raw')!='raw':continue
            bank=(file['company'],file.get('bank_account_id') or file.get('account'))
            newer=coverage.setdefault(bank,[])
            first,last=file.get('first_date'),file.get('last_date')
            key=(identifier,file.get('path'))
            if newer and (not first or not last or any(not a or not b for a,b in newer)):
                files[key]=None
                continue
            files[key]=list(newer)
            newer.append((first,last))
    return files
