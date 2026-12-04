"""Personal preferences and meal templates; neither is an actual meal."""
from datetime import datetime
from sqlalchemy import CheckConstraint, ForeignKey, String, JSON, Integer, Boolean, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.models.tables import Base, now_utc


class UserDietPreference(Base):
    __tablename__='user_diet_preferences'
    user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),primary_key=True)
    revision:Mapped[int]=mapped_column(Integer,default=1)
    data:Mapped[dict]=mapped_column(JSON().with_variant(JSONB,'postgresql'))
    __table_args__=(CheckConstraint('revision >= 1'),)


class MealCombination(Base):
    __tablename__='meal_combinations'
    id:Mapped[str]=mapped_column(String(36),primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey('users.id',ondelete='CASCADE'),index=True)
    name:Mapped[str]=mapped_column(String(80))
    meal_type:Mapped[str]=mapped_column(String(20))
    revision:Mapped[int]=mapped_column(Integer,default=1)
    items:Mapped[list]=mapped_column(JSON().with_variant(JSONB,'postgresql'))
    is_deleted:Mapped[bool]=mapped_column(Boolean,default=False)
    last_used_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now_utc)
    __table_args__=(CheckConstraint('revision >= 1'),CheckConstraint("meal_type IN ('breakfast','lunch','dinner','snack')"))
