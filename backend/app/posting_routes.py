"""Posting preflight only. No route in this module changes QuickBooks books."""
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from .services.posting_plans import build_plan,read_plan

router=APIRouter(prefix='/api/qbo/posting-plans')

class PlanRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    run_id:str=Field(min_length=1,max_length=32)
    transaction_id:str=Field(min_length=1,max_length=32)
    candidate_id:str=Field(min_length=1,max_length=32)
    expected_version:int=Field(ge=1)

@router.post('')
def create_plan(body:PlanRequest,request:Request):
    user=getattr(request.state,'user',None)
    if not user or user['role'] not in ('reviewer','manager','developer'):
        raise HTTPException(403,'A Reviewer, Manager or Developer must prepare a posting plan.')
    return build_plan(request.app.state.storage,body,user)

@router.get('/{identifier}')
def get_plan(identifier:str,request:Request):
    return read_plan(request.app.state.storage,identifier)
