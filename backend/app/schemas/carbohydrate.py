from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.schemas.api import TargetRead


class PersonalTargetRead(TargetRead):
    base_targets: TargetRead | None = None
    extra_carbohydrate_g: float = 0
    extra_energy_kcal: float = 0
    target_source: Literal['nutrition_engine_v1', 'v1_with_confirmed_adjustment'] = 'nutrition_engine_v1'


class CarbohydrateCard(BaseModel):
    scope: Literal['choose', 'daily', 'meal'] = 'choose'
    quantity_g: float | None = None
    accept_extra_calories: bool = False
    current_extra_g: float = 0
    n_train: int
    day_type: Literal['training', 'rest'] | None = None
    day_date: date | None = None
    meal_type: Literal['breakfast', 'lunch', 'dinner', 'snack'] = 'dinner'
    before: PersonalTargetRead | None = None
    after: PersonalTargetRead | None = None


class CarbohydrateConfigure(BaseModel):
    model_config = ConfigDict(extra='forbid')
    user_id: int = Field(gt=0)
    message_id: UUID
    revision: int = Field(ge=1)
    scope: Literal['daily', 'meal']
    quantity_g: Decimal | None = Field(default=None, ge=0, le=500, decimal_places=2)
    accept_extra_calories: bool = Field(default=False, strict=True)
    meal_type: Literal['breakfast', 'lunch', 'dinner', 'snack'] = 'dinner'

    @model_validator(mode='after')
    def valid_quantity(self):
        if self.scope == 'meal' and self.quantity_g is not None and self.quantity_g <= 0:
            raise ValueError('单餐碳水下限需大于0g')
        return self
