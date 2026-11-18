import json
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel,ConfigDict,Field,model_validator
from sqlalchemy import select
from .database import companies,customers

DEFAULT_TEAM={'customer_ids':[],'assignment_mode':'all','company_ids':[],'posting_mode':'none','posting_limit_cents':None,'posting_currency':'USD','job_title':''}


class TeamDetails(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    assignment_mode:Literal['all','selected']='all'
    customer_ids:list[str]=Field(default_factory=list,max_length=1000)
    company_ids:list[str]=Field(default_factory=list,max_length=1000)
    posting_mode:Literal['none','unlimited','limited']='none'
    posting_limit_cents:int|None=Field(default=None,ge=1,le=100000000000)
    posting_currency:str=Field(default='USD',pattern=r'^[A-Z]{3}$')
    notes:str=Field(default='',max_length=5000)
    job_title:str=Field(default='',max_length=160)

    @model_validator(mode='after')
    def consistent(self):
        self.customer_ids=list(dict.fromkeys(self.customer_ids))
        self.company_ids=list(dict.fromkeys(self.company_ids)) if self.assignment_mode=='selected' else []
        if self.assignment_mode=='selected' and not self.company_ids:raise ValueError('Choose at least one company')
        if self.posting_mode=='limited' and self.posting_limit_cents is None:raise ValueError('Enter the posting limit amount')
        if self.posting_mode!='limited':self.posting_limit_cents=None
        return self


def validate_team(db,details,role):
    details=TeamDetails.model_validate(details).model_dump()
    known_customers=set(db.sa.execute(select(customers.c.id).where(customers.c.id.in_(details['customer_ids']))).scalars())
    if known_customers!=set(details['customer_ids']):raise HTTPException(422,'A selected customer no longer exists. Reload the list.')
    if role in ('manager','developer'):details['customer_ids']=[]
    if role=='viewer' and details['posting_mode']!='none':raise HTTPException(422,'A Viewer cannot have a posting allowance')
    known=set(db.sa.execute(select(companies.c.id).where(companies.c.id.in_(details['company_ids']))).scalars())
    if known!=set(details['company_ids']):raise HTTPException(422,'A selected company no longer exists. Reload the list.')
    return json.dumps(details)
