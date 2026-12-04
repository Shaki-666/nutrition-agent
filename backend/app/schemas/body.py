from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BodyRecordInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    record_date: date
    weight_kg: Decimal = Field(gt=0, le=500, decimal_places=2)
    body_fat_percentage: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    update_profile: bool = Field(default=False, strict=True)

    @model_validator(mode='after')
    def valid_date(self):
        today = datetime.now(ZoneInfo('Asia/Shanghai')).date()
        if self.record_date > today:
            raise ValueError('测量日期不能晚于今天')
        if self.update_profile and self.record_date != today:
            raise ValueError('补记旧日期仅保存历史测量，不覆盖当前身体档案')
        return self


class BodyRecordUpdate(BodyRecordInput):
    version: str = Field(pattern=r'^[a-f0-9]{64}$')


class BodyRecordRead(BaseModel):
    id: int
    user_id: int
    record_date: date
    weight_kg: float
    body_fat_percentage: float | None
    version: str


class BodyRecordReceipt(BaseModel):
    record: BodyRecordRead
    profile_updated: bool
