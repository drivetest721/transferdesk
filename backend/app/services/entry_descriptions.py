"""Only accounting-preview descriptions are editable; bank observations stay intact."""
import re


def prepared_descriptions(row, provided=None, previous=None):
    if row.get('groupReconciliation') or not row.get('counterpartId'):
        if provided:raise ValueError('Individual accounting descriptions require an actual counterpart pair')
        return {}
    source=row.get('description') or ''
    other=row.get('otherDescription') or ''
    defaults=[source,other] if row['company']==row['otherCompany'] else [source,source,other,other]
    supplied=previous if provided is None else provided
    supplied=supplied or {}
    allowed={str(index) for index in range(len(defaults))}
    if set(supplied)-allowed:raise ValueError('Only description fields on the proposed accounting lines can be edited')
    output={}
    for index,description in enumerate(defaults):
        text=str(supplied.get(str(index),description)).strip()
        text=re.sub(r'^(?:AV_\s*)+','',text,flags=re.I).strip()
        if not text or len(text)>997:raise ValueError('Accounting descriptions need text after AV_ and must be at most 1,000 characters')
        output[str(index)]='AV_'+text
    return output
