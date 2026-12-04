from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.auth import require_agent_owner
from app.db.session import get_session
from app.schemas.knowledge import RetrievalRead
from app.services.knowledge import KnowledgeRetrievalService
from app.api.agent import execute

router=APIRouter(prefix='/api/v1/knowledge',tags=['knowledge'],dependencies=[Depends(require_agent_owner)])

@router.get('/search',response_model=RetrievalRead)
def search(q:str=Query(min_length=1,max_length=500),session:Session=Depends(get_session)):
    return execute(session,KnowledgeRetrievalService(session).retrieve,q)
