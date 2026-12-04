from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import (JSON, Boolean, CheckConstraint, Date, DateTime, ForeignKey,
                        Integer, Numeric, String, Text, Time, UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    profile: Mapped["UserProfile"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class UserProfile(Base):
    __tablename__ = "user_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    sex: Mapped[str] = mapped_column(String(16))
    age: Mapped[int] = mapped_column(Integer)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    current_weight_kg: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    body_fat_percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    goal: Mapped[str] = mapped_column(String(20))
    activity_level: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, onupdate=now_utc)
    user: Mapped[User] = relationship(back_populates="profile")
    __table_args__ = (
        CheckConstraint("age BETWEEN 18 AND 100"),
        CheckConstraint("height_cm > 0 AND current_weight_kg > 0"),
        CheckConstraint("body_fat_percentage IS NULL OR body_fat_percentage BETWEEN 0 AND 100"),
        CheckConstraint("sex IN ('male', 'female')"),
        CheckConstraint("goal IN ('fat_loss', 'muscle_gain', 'maintain')"),
        CheckConstraint("activity_level IN ('sedentary', 'light', 'moderate', 'active', 'very_active')"),
    )


class BodyRecord(Base):
    __tablename__ = "body_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    body_fat_percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    record_date: Mapped[date] = mapped_column(Date)
    __table_args__ = (CheckConstraint("weight_kg > 0"),)


class TrainingPlan(Base):
    __tablename__ = "training_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    training_type: Mapped[str] = mapped_column(String(50))
    start_time: Mapped[time | None] = mapped_column(Time)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    intensity: Mapped[str] = mapped_column(String(20))
    is_rest_day: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (CheckConstraint("weekday BETWEEN 0 AND 6 AND duration_minutes >= 0"),)


class Food(Base):
    __tablename__ = "foods"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True)
    barcode: Mapped[str | None] = mapped_column(String(32), unique=True)
    source: Mapped[str] = mapped_column(String(120))
    source_license: Mapped[str | None] = mapped_column(String(80))
    source_reference: Mapped[str | None] = mapped_column(String(255))
    data_confidence: Mapped[str] = mapped_column(String(20))
    nutrient: Mapped["FoodNutrient"] = relationship(back_populates="food", uselist=False, cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("data_confidence IN ('verified', 'estimated')"),)


class FoodNutrient(Base):
    __tablename__ = "food_nutrients"
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), primary_key=True)
    energy_kcal: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    carbohydrate_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    fiber_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    nutrient_provenance: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"))
    food: Mapped[Food] = relationship(back_populates="nutrient")
    micronutrients: Mapped[list["FoodMicronutrient"]] = relationship(cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("energy_kcal >= 0 AND protein_g >= 0 AND carbohydrate_g >= 0 AND fat_g >= 0 AND fiber_g >= 0 AND sodium_mg >= 0"),)


class FoodMicronutrient(Base):
    __tablename__ = "food_micronutrients"
    food_id: Mapped[int] = mapped_column(ForeignKey("food_nutrients.food_id", ondelete="CASCADE"), primary_key=True)
    nutrient_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    amount_per_100g: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    unit: Mapped[str] = mapped_column(String(20))
    __table_args__ = (CheckConstraint("amount_per_100g >= 0"),)


class FoodAlias(Base):
    __tablename__ = "food_aliases"
    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(120), unique=True)


class FoodPortion(Base):
    __tablename__ = "food_portions"
    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    portion_name: Mapped[str] = mapped_column(String(80))
    gram_weight: Mapped[Decimal] = mapped_column(Numeric(9, 2))
    is_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(120))
    __table_args__ = (UniqueConstraint("food_id", "portion_name"), CheckConstraint("gram_weight > 0"))


class UserFood(Base):
    __tablename__ = "user_foods"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    brand: Mapped[str | None] = mapped_column(String(120))
    barcode: Mapped[str | None] = mapped_column(String(32))
    net_content: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    net_content_unit: Mapped[str | None] = mapped_column(String(10))
    normalized_unit: Mapped[str | None] = mapped_column(String(10))
    label_basis: Mapped[str | None] = mapped_column(String(20))
    serving_size: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    label_source: Mapped[str] = mapped_column(String(120))
    data_confidence: Mapped[str] = mapped_column(String(20), default="estimated")
    nutrient_provenance: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict)
    energy_kcal: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    carbohydrate_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    fiber_g: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    ingredients: Mapped[str | None] = mapped_column(Text)
    label_text: Mapped[str | None] = mapped_column(Text)
    other_nutrients: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict)
    preferred_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    preferred_unit: Mapped[str | None] = mapped_column(String(10))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (
        UniqueConstraint("user_id", "barcode"),
        CheckConstraint("energy_kcal >= 0 AND protein_g >= 0 AND carbohydrate_g >= 0 AND fat_g >= 0 AND fiber_g >= 0 AND sodium_mg >= 0"),
        CheckConstraint("net_content IS NULL OR net_content > 0"),
        CheckConstraint("net_content_unit IS NULL OR net_content_unit IN ('g', 'ml')"),
        CheckConstraint("normalized_unit IS NULL OR normalized_unit IN ('g', 'ml')"),
        CheckConstraint("label_basis IS NULL OR label_basis IN ('per_100g', 'per_100ml', 'per_serving')"),
        CheckConstraint("data_confidence IN ('verified', 'estimated')"),
        CheckConstraint("(preferred_amount IS NULL AND preferred_unit IS NULL) OR (preferred_amount IS NOT NULL AND preferred_unit IS NOT NULL AND normalized_unit IS NOT NULL AND preferred_amount > 0 AND preferred_amount <= 10000 AND preferred_unit = normalized_unit)", name="ck_preferred_portion"),
    )


class FoodPrice(Base):
    __tablename__ = "food_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int | None] = mapped_column(ForeignKey("foods.id", ondelete="CASCADE"), index=True)
    user_food_id: Mapped[int | None] = mapped_column(ForeignKey("user_foods.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    price_cny: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    package_weight: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    unit: Mapped[str] = mapped_column(String(20), default="g")
    price_kind: Mapped[str] = mapped_column(String(20), default="purchase", server_default="purchase")
    purchase_date: Mapped[date] = mapped_column(Date)
    is_free: Mapped[bool | None] = mapped_column(Boolean)
    __table_args__ = (CheckConstraint("(food_id IS NOT NULL) <> (user_food_id IS NOT NULL)"),
                      CheckConstraint("price_cny >= 0 AND package_weight > 0"), CheckConstraint("unit IN ('g', 'kg', 'ml', 'l')"),
                      CheckConstraint("is_free IS NULL OR (is_free AND price_cny = 0) OR (NOT is_free AND price_cny > 0)"))


class MealLog(Base):
    __tablename__ = "meal_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    food_id: Mapped[int | None] = mapped_column(ForeignKey("foods.id"))
    user_food_id: Mapped[int | None] = mapped_column(ForeignKey("user_foods.id"))
    meal_type: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    unit: Mapped[str] = mapped_column(String(20), default="g")
    consumed_weight_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    energy_kcal: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    carbohydrate_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    fiber_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    cost_cny: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    cost_basis: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB, "postgresql"))
    nutrient_provenance: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"))
    data_source: Mapped[str] = mapped_column(String(120))
    confidence: Mapped[str] = mapped_column(String(20))
    consumed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    __table_args__ = (CheckConstraint("(food_id IS NOT NULL) <> (user_food_id IS NOT NULL)"),
                      CheckConstraint("sodium_mg IS NULL OR sodium_mg >= 0", name="ck_meal_sodium_nonnegative"),
                      CheckConstraint("fiber_g IS NULL OR fiber_g >= 0", name="ck_meal_fiber_nonnegative"),
                      CheckConstraint("amount > 0 AND (consumed_weight_g IS NULL OR consumed_weight_g > 0) AND (cost_cny IS NULL OR cost_cny >= 0)"),
                      CheckConstraint("unit IN ('g', 'ml')"))


class DailySummary(Base):
    __tablename__ = "daily_summaries"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    summary_date: Mapped[date] = mapped_column(Date)
    energy_kcal: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    protein_g: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    carbohydrate_g: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    fat_g: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    cost_cny: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    __table_args__ = (UniqueConstraint("user_id", "summary_date"),)


class DailyCheckin(Base):
    __tablename__ = "daily_checkins"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    checkin_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20))
    __table_args__ = (UniqueConstraint("user_id", "checkin_date"), CheckConstraint("status IN ('normal', 'compliant', 'failed', 'cheat', 'post_cheat')"))


class AgentAction(Base):
    __tablename__ = "agent_actions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    owner_hash: Mapped[str] = mapped_column(String(64))
    revision: Mapped[int] = mapped_column(Integer, default=1)
    state: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    __table_args__ = (CheckConstraint("revision >= 1"),)
