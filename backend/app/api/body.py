from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.agent import execute
from app.core.auth import require_agent_owner
from app.db.session import get_session
from app.schemas.body import BodyRecordInput, BodyRecordRead, BodyRecordReceipt, BodyRecordUpdate
from app.services.body import BodyRecordService

router = APIRouter(prefix='/api/v1/users/{user_id}/body-records', tags=['body-records'],
                   dependencies=[Depends(require_agent_owner)])


@router.get('', response_model=list[BodyRecordRead])
def list_records(user_id: int, limit: int = Query(default=365, ge=1, le=1000), session: Session = Depends(get_session)):
    return execute(session, lambda: BodyRecordService(session, user_id).list(limit))


@router.post('', response_model=BodyRecordReceipt, status_code=201)
def create_record(user_id: int, data: BodyRecordInput, session: Session = Depends(get_session)):
    return execute(session, lambda: BodyRecordService(session, user_id).save(data))


@router.put('/{record_id}', response_model=BodyRecordReceipt)
def update_record(user_id: int, record_id: int, data: BodyRecordUpdate, session: Session = Depends(get_session)):
    return execute(session, lambda: BodyRecordService(session, user_id).save(data, record_id))


@router.delete('/{record_id}', status_code=204)
def delete_record(user_id: int, record_id: int, version: str = Query(pattern=r'^[a-f0-9]{64}$'), session: Session = Depends(get_session)):
    execute(session, lambda: BodyRecordService(session, user_id).delete(record_id, version))
    return Response(status_code=204)
