from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.auth import require_agent_owner
from app.db.session import get_session
from app.schemas.agent import ActionCancel, ActionConfirm, ActionEdit, AgentMessage, AgentRead, AgentState, FoodOption
from app.schemas.agent import QuickRecordInput
from app.schemas.carbohydrate import CarbohydrateConfigure
from app.services.agent import AgentTools, DietAgent
from app.services.llm import ProviderError, get_llm_provider
from app.services.food_language import persona_reply
from app.services.nutrition import CHINA, Conflict, NotFound

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


def execute(session, function, *args, allow_duplicate=False):
    try:
        return function(*args)
    except NotFound as exc:
        session.rollback()
        raise HTTPException(404, str(exc)) from None
    except Conflict as exc:
        session.rollback()
        raise HTTPException(409, str(exc)) from None
    except ValueError as exc:
        session.rollback()
        raise HTTPException(422, str(exc)) from None
    except IntegrityError:
        session.rollback()
        if allow_duplicate:
            raise
        raise HTTPException(409, "数据约束冲突，请刷新后重新确认") from None
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "本地数据库暂不可用，请确认 PostgreSQL 已启动后重试") from None


@router.get("/foods", response_model=list[FoodOption])
def search_foods(user_id: int = Query(gt=0), q: str = Query(min_length=1, max_length=120),
                 session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    tools = AgentTools(session, user_id, uuid4(), "database")
    return execute(session, tools.call, "search_food", tools.search_food, q)


@router.post("/messages", response_model=AgentRead)
def message(data: AgentMessage, session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    try:
        provider = None if persona_reply(data.text) else get_llm_provider()
    except ProviderError as exc:
        return AgentRead(request_id=data.message_id, provider="unavailable", state=AgentState.FAILED,
            states=[AgentState.IDLE, AgentState.FAILED], reply=str(exc), error_code="provider_unavailable",
            date=datetime.now(CHINA).date())
    agent = DietAgent(session, owner, provider)
    try:
        return execute(session, agent.message, data, allow_duplicate=True)
    except IntegrityError:
        # Concurrent retries with the same message_id return the already stored scoped action.
        session.rollback()
        return execute(session, agent.get, data.message_id, data.user_id)


@router.post('/quick-record', response_model=AgentRead)
def quick_record(data:QuickRecordInput, session:Session=Depends(get_session), owner:str=Depends(require_agent_owner)):
    agent=DietAgent(session,owner)
    try:
        return execute(session,agent.quick_record,data,allow_duplicate=True)
    except IntegrityError:
        session.rollback()
        return execute(session,agent.quick_record,data)


@router.get("/actions/{action_id}", response_model=AgentRead)
def get_action(action_id: UUID, user_id: int = Query(gt=0), session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    return execute(session, DietAgent(session, owner).get, action_id, user_id)


@router.post('/actions/{action_id}/carbohydrate', response_model=AgentRead)
def configure_carbohydrate(action_id: UUID, data: CarbohydrateConfigure,
                           session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    from app.services.carbohydrate import configure
    return execute(session, configure, DietAgent(session, owner), action_id, data)


@router.patch("/actions/{action_id}", response_model=AgentRead)
def edit_action(action_id: UUID, data: ActionEdit, session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    return execute(session, DietAgent(session, owner).edit, action_id, data)


@router.post("/actions/{action_id}/confirm", response_model=AgentRead)
def confirm_action(action_id: UUID, data: ActionConfirm, session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    return execute(session, DietAgent(session, owner).confirm, action_id, data)


@router.post("/actions/{action_id}/cancel", response_model=AgentRead)
def cancel_action(action_id: UUID, data: ActionCancel, session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    return execute(session, DietAgent(session, owner).cancel, action_id, data.user_id)
