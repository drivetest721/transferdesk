from datetime import date
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FileMetadata(BaseModel):
    model_config = ConfigDict(extra='forbid')
    company: str = Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9][A-Za-z0-9 ._-]*$')
    role: Literal['raw'] = 'raw'
    bank_account_id: str | None = Field(default=None,min_length=32,max_length=32)
    account: str | None = Field(default=None,pattern=r'^\d{4}$')
    account_type: Literal['Bank','Card','Unknown'] = 'Bank'
    currency: str = Field(default='',pattern=r'^(?:[A-Z]{3})?$')
    ownership_verified: bool = False

    @model_validator(mode='after')
    def verified_account_is_explicit(self):
        if self.ownership_verified and not self.account:
            raise ValueError('Enter the four-digit account before confirming its ownership')
        return self


class ImportManifest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    focus_company: str = Field(min_length=1,max_length=80)
    files: list[FileMetadata] = Field(min_length=1,max_length=200)

    @model_validator(mode='after')
    def companies_have_raw(self):
        seen=set()
        for item in self.files:
            key=('id',item.bank_account_id) if item.bank_account_id else ('account',item.company,item.account) if item.account else None
            if key and key in seen:raise ValueError('Only one file per bank account is allowed in a check. Combine the required months into one file first.')
            if key:seen.add(key)
        raw={f.company for f in self.files if f.role=='raw'}
        if self.focus_company not in raw:
            raise ValueError('The focus company needs at least one raw transaction file')
        if {f.company for f in self.files}-raw:
            raise ValueError('Every selected company needs raw transactions in this batch')
        return self


class RunRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    import_id: str
    date_from: date | None = None
    date_to: date | None = None
    supplement_categorized: bool = True

    @model_validator(mode='after')
    def date_order(self):
        if self.date_from and self.date_to and self.date_from>self.date_to:
            raise ValueError('Start date must be before end date')
        return self


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    transaction_id: str
    candidate_id: str
    decision: Literal['Reviewed','Held for review','Manual Processing','Candidate rejected','Not a transfer','Check again later']
    note: str = Field(default='',max_length=4000)
    expected_version: int = Field(default=0,ge=0)
    entry_descriptions: dict[str,Annotated[str,Field(max_length=1000)]] | None = Field(default=None,max_length=4)
