from hashlib import sha256

from app.models import BodyRecord
from app.repositories.store import Repository
from app.schemas.api import UserCreate
from app.schemas.body import BodyRecordRead, BodyRecordReceipt
from app.services import nutrition as service


def record_read(row):
    values = (row.id, row.user_id, row.record_date.isoformat(), f'{row.weight_kg:.2f}',
              None if row.body_fat_percentage is None else f'{row.body_fat_percentage:.2f}')
    return BodyRecordRead(id=row.id, user_id=row.user_id, record_date=row.record_date,
        weight_kg=float(row.weight_kg), body_fat_percentage=None if row.body_fat_percentage is None else float(row.body_fat_percentage),
        version=sha256(repr(values).encode()).hexdigest())


class BodyRecordService:
    def __init__(self, session, user_id):
        self.session, self.user_id = session, user_id
        self.repo = Repository(session)
        service.get_user(session, user_id)

    def list(self, limit=365):
        return [record_read(row) for row in self.repo.body_records(self.user_id, limit)]

    def save(self, data, record_id=None):
        self.repo.lock_user(self.user_id)
        row = self.repo.body_record(record_id, self.user_id) if record_id is not None else None
        if record_id is not None:
            if row is None:
                raise service.NotFound('这条体重记录不存在')
            if record_read(row).version != data.version:
                raise service.Conflict('体重记录已变化，请刷新后重新核对')
        if self.repo.body_record_on_date(self.user_id, data.record_date, record_id):
            raise service.Conflict('这一天已有体重记录，请编辑已有记录')
        if row is None:
            row = BodyRecord(user_id=self.user_id)
            self.session.add(row)
        row.record_date, row.weight_kg, row.body_fat_percentage = data.record_date, data.weight_kg, data.body_fat_percentage
        if data.update_profile:
            profile = service.get_user(self.session, self.user_id)
            profile.pop('id')
            profile['current_weight_kg'] = data.weight_kg
            service.update_user(self.session, self.user_id, UserCreate(**profile), commit=False)
        self.session.flush()
        self.session.refresh(row)
        result = BodyRecordReceipt(record=record_read(row), profile_updated=data.update_profile)
        self.session.commit()
        return result

    def delete(self, record_id, version):
        self.repo.lock_user(self.user_id)
        row = self.repo.body_record(record_id, self.user_id)
        if row is None:
            raise service.NotFound('这条体重记录不存在')
        if record_read(row).version != version:
            raise service.Conflict('体重记录已变化，请重新核对后删除')
        self.session.delete(row)
        self.session.commit()
