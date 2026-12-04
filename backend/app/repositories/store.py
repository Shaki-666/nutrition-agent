from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import AgentAction, BodyRecord, Food, FoodAlias, FoodPortion, FoodPrice, MealLog, User, UserFood, UserDietPreference, MealCombination


class Repository:
    def __init__(self, session: Session):
        self.session = session

    def barcode_foods(self, codes, user_id, *, personal):
        if personal:
            return self.session.scalars(select(UserFood).where(UserFood.user_id==user_id,
                UserFood.is_deleted.is_(False),UserFood.barcode.in_(codes)).order_by(UserFood.id)).all()
        return self.session.scalars(select(Food).where(Food.barcode.in_(codes)).order_by(Food.id)).all()

    def agent_action(self, action_id: str, user_id: int, owner_hash: str, *, lock: bool = False):
        statement = select(AgentAction).where(AgentAction.id == action_id,
            AgentAction.user_id == user_id, AgentAction.owner_hash == owner_hash)
        if lock:
            statement = statement.with_for_update()
        return self.session.scalar(statement.execution_options(populate_existing=True))

    def lock_meal(self, meal_id: int, user_id: int):
        return self.session.scalar(select(MealLog).where(MealLog.id == meal_id,
            MealLog.user_id == user_id).with_for_update().execution_options(populate_existing=True))

    def user(self, user_id: int):
        return self.session.scalar(select(User).options(joinedload(User.profile)).where(User.id == user_id)
            .execution_options(populate_existing=True))

    def lock_user(self, user_id):
        return self.session.scalar(select(User).where(User.id == user_id).with_for_update())

    def body_records(self, user_id, limit=365):
        return self.session.scalars(select(BodyRecord).where(BodyRecord.user_id == user_id)
            .order_by(BodyRecord.record_date.desc(), BodyRecord.id.desc()).limit(limit)).all()

    def body_record(self, record_id, user_id):
        return self.session.scalar(select(BodyRecord).where(BodyRecord.id == record_id,
            BodyRecord.user_id == user_id).with_for_update().execution_options(populate_existing=True))

    def body_record_on_date(self, user_id, record_date, exclude_id=None):
        query = select(BodyRecord).where(BodyRecord.user_id == user_id, BodyRecord.record_date == record_date)
        if exclude_id is not None:
            query = query.where(BodyRecord.id != exclude_id)
        return self.session.scalar(query.order_by(BodyRecord.id.desc()).limit(1))

    def diet_preferences(self, user_id):
        return self.session.get(UserDietPreference, user_id, populate_existing=True)

    def combination(self, combination_id, user_id, *, lock=False):
        statement=select(MealCombination).where(MealCombination.id==str(combination_id), MealCombination.user_id==user_id, MealCombination.is_deleted.is_(False))
        if lock:statement=statement.with_for_update()
        return self.session.scalar(statement.execution_options(populate_existing=True))

    def combinations(self, user_id):
        return self.session.scalars(select(MealCombination).where(MealCombination.user_id==user_id, MealCombination.is_deleted.is_(False)).order_by(MealCombination.created_at.desc())).all()

    def food(self, food_id: int):
        return self.session.scalar(select(Food).options(joinedload(Food.nutrient)).where(Food.id == food_id))

    def recent_food_usage(self, user_id, start, end):
        # Only committed, currently existing logs; food namespaces remain separate.
        return self.session.execute(select(MealLog.user_food_id, MealLog.food_id,
            func.count(MealLog.id), func.max(MealLog.consumed_at)).where(
            MealLog.user_id == user_id, MealLog.consumed_at >= start,
            MealLog.consumed_at < end).group_by(MealLog.user_food_id, MealLog.food_id)).all()

    def search_foods(self, query: str | None = None, barcode: str | None = None):
        statement = select(Food).options(joinedload(Food.nutrient)).outerjoin(FoodAlias)
        if barcode:
            statement = statement.where(Food.barcode == barcode)
        elif query:
            pattern = f"%{query.strip().lower()}%"
            statement = statement.where(or_(func.lower(Food.name).like(pattern),
                                             func.lower(Food.canonical_name).like(pattern),
                                             func.lower(FoodAlias.alias).like(pattern)))
        return self.session.scalars(statement.distinct().order_by(Food.id).limit(50)).unique().all()

    def aliases(self, food_id: int):
        return self.session.scalars(select(FoodAlias).where(FoodAlias.food_id == food_id).order_by(FoodAlias.id)).all()

    def portions(self, food_id: int):
        return self.session.scalars(select(FoodPortion).where(FoodPortion.food_id == food_id).order_by(FoodPortion.id)).all()

    def resolve_food(self, name: str):
        key = name.strip().lower()
        candidates = self.search_foods(name)
        exact = [food for food in candidates if food.name.lower() == key or food.canonical_name.lower() == key]
        if len(exact) == 1:
            return exact[0]
        if len(candidates) != 1:
            return None  # A generic alias must not pick one cut/cooking method silently.
        return self.session.scalar(select(Food).outerjoin(FoodAlias).where(or_(
            func.lower(Food.name) == key, func.lower(Food.canonical_name) == key,
            func.lower(FoodAlias.alias) == key)).order_by(Food.id).limit(1))

    def latest_price(self, food_id: int, user_id: int, on_date: date):
        return self.session.scalar(select(FoodPrice).where(FoodPrice.food_id == food_id,
            FoodPrice.user_id == user_id, FoodPrice.is_free.is_not(None),
            FoodPrice.purchase_date <= on_date).order_by(FoodPrice.purchase_date.desc(), FoodPrice.id.desc()).limit(1))

    def user_food(self, user_food_id: int, user_id: int):
        return self.session.scalar(select(UserFood).where(UserFood.id == user_food_id,
            UserFood.user_id == user_id, UserFood.is_deleted.is_(False)))

    def user_foods(self, user_id: int, query: str | None = None):
        statement = select(UserFood).where(UserFood.user_id == user_id, UserFood.is_deleted.is_(False))
        if query:
            pattern = f"%{query.strip().lower()}%"
            statement = statement.where(or_(func.lower(UserFood.name).like(pattern),
                                             func.lower(UserFood.brand).like(pattern),
                                             UserFood.barcode == query.strip()))
        return self.session.scalars(statement.order_by(UserFood.id)).all()

    def latest_user_food_price(self, user_food_id: int, user_id: int, on_date: date | None = None, *, purchase_only=False):
        statement = select(FoodPrice).where(FoodPrice.user_food_id == user_food_id,
            FoodPrice.user_id == user_id, FoodPrice.is_free.is_not(None))
        if purchase_only:
            statement = statement.where(FoodPrice.price_kind == "purchase")
        if on_date:
            statement = statement.where(FoodPrice.purchase_date <= on_date)
        return self.session.scalar(statement.order_by(FoodPrice.purchase_date.desc(), FoodPrice.id.desc()).limit(1))

    def meal(self, meal_id: int, user_id: int):
        return self.session.scalar(select(MealLog).where(MealLog.id == meal_id, MealLog.user_id == user_id))

    def latest_user_food_meal(self, food_id: int, user_id: int):
        return self.session.scalar(select(MealLog).where(MealLog.user_food_id == food_id,
            MealLog.user_id == user_id).order_by(MealLog.id.desc()).limit(1))

    def lock_user_food(self, food_id: int, user_id: int):
        return self.session.scalar(select(UserFood).where(UserFood.id == food_id,
            UserFood.user_id == user_id, UserFood.is_deleted.is_(False)).with_for_update().execution_options(populate_existing=True))

    def meals(self, user_id: int, start: datetime, end: datetime):
        return self.session.execute(select(MealLog, func.coalesce(Food.name, UserFood.name)).outerjoin(
            Food, MealLog.food_id == Food.id).outerjoin(UserFood, MealLog.user_food_id == UserFood.id).where(
            MealLog.user_id == user_id, MealLog.consumed_at >= start,
            MealLog.consumed_at < end).order_by(MealLog.consumed_at.desc(), MealLog.id.desc())).all()

    def daily_meals(self, user_id: int, start: datetime, end: datetime):
        return self.session.scalars(select(MealLog).where(MealLog.user_id == user_id,
            MealLog.consumed_at >= start, MealLog.consumed_at < end)).all()

    def daily_purchase_spend(self, user_id: int, on_date: date):
        return self.session.scalar(select(func.coalesce(func.sum(FoodPrice.price_cny), 0)).where(
            FoodPrice.user_id == user_id, FoodPrice.price_kind == "purchase", FoodPrice.is_free.is_not(None), FoodPrice.purchase_date == on_date))
