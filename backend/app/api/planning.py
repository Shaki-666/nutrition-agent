from datetime import date
from uuid import UUID
from fastapi import APIRouter,Depends,Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.auth import require_agent_owner
from app.db.session import get_session
from app.api.agent import execute
from app.schemas.agent import AgentRead
from app.schemas.planning import (PlanningInput, RegenerateInput, RemainingRead, PreferencesRead,
    PreferencePreview, CombinationRead, CombinationPreview)
from app.services.agent import DietAgent
from app.services.planning import PlanningService

router=APIRouter(prefix='/api/v1/planning',tags=['planning'])


@router.get('/remaining',response_model=RemainingRead)
def remaining(user_id:int=Query(gt=0),n_train:int=Query(ge=0,le=7),day_type:str|None=None,day_date:date|None=None,
              session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    if day_type not in (None,'training','rest') or (day_type is None)!=(day_date is None):
        from fastapi import HTTPException
        raise HTTPException(422,'当天类型和日期必须合法且成对提供')
    return execute(session,lambda:PlanningService(session,user_id).remaining(n_train,day_type,day_date))


@router.get('/preferences',response_model=PreferencesRead)
def preferences(user_id:int=Query(gt=0),session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return execute(session,lambda:PlanningService(session,user_id).preferences())


@router.get('/combinations',response_model=list[CombinationRead])
def combinations(user_id:int=Query(gt=0),session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return execute(session,lambda:PlanningService(session,user_id).combinations())


def preview(session,owner,data,method):
    agent=DietAgent(session,owner)
    try:return execute(session,getattr(agent,method),data,allow_duplicate=True)
    except IntegrityError:
        session.rollback()
        return execute(session,getattr(agent,method),data)


@router.post('/suggestions',response_model=AgentRead)
def suggestion(data:PlanningInput,session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return preview(session,owner,data,'plan')


@router.post('/suggestions/{action_id}/regenerate',response_model=AgentRead)
def regenerate(action_id:UUID,data:RegenerateInput,session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return execute(session,DietAgent(session,owner).regenerate,action_id,data)


@router.post('/preferences/preview',response_model=AgentRead)
def preview_preferences(data:PreferencePreview,session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return preview(session,owner,data,'preview_preferences')


@router.post('/combinations/preview',response_model=AgentRead)
def preview_combination(data:CombinationPreview,session:Session=Depends(get_session),owner:str=Depends(require_agent_owner)):
    return preview(session,owner,data,'preview_combination')
