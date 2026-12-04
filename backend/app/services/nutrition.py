from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
import re
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (Food, FoodAlias, FoodNutrient, FoodPortion, FoodPrice,
                        MealLog, User, UserFood, UserProfile)
from app.nutrition.engine import NutritionEngine
from app.repositories.store import Repository
from app.schemas.api import (FoodCreate, MealCreate, MealUpdate, PackagePurchase,
                             PriceCreate, ResolveInput, TargetInput, UserCreate,
                             UserFoodInput, UserFoodMealCreate)


CHINA = ZoneInfo("Asia/Shanghai")


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def _money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def targets(data: TargetInput):
    return NutritionEngine.targets(data.sex, data.age, data.height_cm, data.current_weight_kg,
                                   data.goal, data.activity_level, data.n_train)


def user_targets(session: Session, user_id: int, n_train: int, *, extra_carbohydrate_g=None):
    """User-confirmed additions are separate from the unchanged v1 baseline."""
    from app.schemas.api import TargetRead
    from app.schemas.carbohydrate import PersonalTargetRead
    from app.schemas.planning import DietPreferences
    Repository(session).lock_user(user_id)
    profile = get_user(session, user_id)
    profile.pop('id')
    base = TargetRead.model_validate(targets(TargetInput(**profile, n_train=n_train)))
    row = Repository(session).diet_preferences(user_id)
    prefs = DietPreferences.model_validate(row.data) if row else DietPreferences()
    addition = prefs.extra_carbohydrate_g if extra_carbohydrate_g is None else DietPreferences(extra_carbohydrate_g=extra_carbohydrate_g).extra_carbohydrate_g
    energy = _money(addition * Decimal('4'))
    values = base.model_dump()
    for key in ('base_target', 'training_day_target', 'rest_day_target'):
        values[key] = float(_money(Decimal(str(values[key])) + energy))
    values['carbs_g'] = {key: float(_money(Decimal(str(value)) + addition)) for key, value in values['carbs_g'].items()}
    return PersonalTargetRead(**values, base_targets=base, extra_carbohydrate_g=float(addition), extra_energy_kcal=float(energy),
        target_source='v1_with_confirmed_adjustment' if addition else 'nutrition_engine_v1')


def create_user(session: Session, data: UserCreate):
    user = User(profile=UserProfile(**data.model_dump()))
    session.add(user)
    session.commit()
    session.refresh(user)
    return {"id": user.id, **data.model_dump()}


def get_user(session: Session, user_id: int):
    user = Repository(session).user(user_id)
    if user is None:
        raise NotFound("user not found")
    profile = user.profile
    return {"id": user.id, "sex": profile.sex, "age": profile.age,
            "height_cm": profile.height_cm, "current_weight_kg": profile.current_weight_kg,
            "body_fat_percentage": profile.body_fat_percentage, "goal": profile.goal,
            "activity_level": profile.activity_level}


def update_user(session: Session, user_id: int, data: UserCreate, *, commit=True):
    Repository(session).lock_user(user_id)
    user = Repository(session).user(user_id)
    if user is None:
        raise NotFound("user not found")
    for name, value in data.model_dump().items():
        setattr(user.profile, name, value)
    if commit:
        session.commit()
    else:
        session.flush()
    return get_user(session, user_id)


def create_food(session: Session, data: FoodCreate, *, commit=True):
    food = Food(name=data.name, canonical_name=data.canonical_name, barcode=data.barcode,
                source=data.source, source_license=data.source_license,
                source_reference=data.source_reference,
                data_confidence=data.data_confidence,
                nutrient=FoodNutrient(**data.nutrients_per_100g.model_dump(),
                    nutrient_provenance={name: item.model_dump() for name, item in data.nutrient_provenance.items()}))
    session.add(food)
    try:
        session.flush()
        session.add_all(FoodAlias(food_id=food.id, alias=alias) for alias in data.aliases)
        session.add_all(FoodPortion(food_id=food.id, portion_name=item.name,
            gram_weight=item.gram_weight, is_estimated=item.is_estimated, source=item.source)
            for item in data.portions)
        session.commit() if commit else session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("canonical name, barcode or alias already exists") from exc
    return food_read(session, food)


def food_read(session: Session, food: Food):
    repo = Repository(session)
    nutrient = food.nutrient
    return {"id": food.id, "name": food.name, "canonical_name": food.canonical_name,
            "barcode": food.barcode, "source": food.source,
            "source_license": food.source_license, "source_reference": food.source_reference,
            "data_confidence": food.data_confidence,
            "nutrients_per_100g": {name: getattr(nutrient, name) for name in
                ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg")},
            "nutrient_provenance": nutrient.nutrient_provenance,
            "aliases": [item.alias for item in repo.aliases(food.id)],
            "portions": [{"id": item.id, "name": item.portion_name,
                "gram_weight": item.gram_weight, "is_estimated": item.is_estimated,
                "source": item.source} for item in repo.portions(food.id)]}


def search_foods(session: Session, query: str | None, barcode: str | None):
    return [food_read(session, food) for food in Repository(session).search_foods(query, barcode)]


def get_food(session: Session, food_id: int):
    food = Repository(session).food(food_id)
    if food is None:
        raise NotFound("food not found")
    return food_read(session, food)


_NUMBER = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": Decimal("0.5")}


def _quantity(value: str) -> Decimal:
    if value in _NUMBER:
        return Decimal(str(_NUMBER[value]))
    if value.startswith("十") and len(value) == 2:
        return Decimal(10 + _NUMBER[value[1]])
    if value.endswith("十") and len(value) == 2:
        return Decimal(_NUMBER[value[0]] * 10)
    return Decimal(value)


def resolve_food(session: Session, data: ResolveInput):
    text_value = re.sub(r"\s+", "", data.text)
    direct = re.fullmatch(r"(?P<n>\d+(?:\.\d+)?)(?P<u>g|克|kg|千克)(?P<food>.+)", text_value, re.I)
    portion = re.fullmatch(r"(?P<n>\d+(?:\.\d+)?|[一二两三四五六七八九十半]{1,2})(?P<u>个|只|枚|盒|根|份|碗|袋|瓶|杯)(?P<food>.+)", text_value)
    match = direct or portion
    if match is None:
        return {"original_text": data.text, "food_id": None, "food_name": None,
                "quantity": None, "unit": None, "grams": None, "is_estimated": True,
                "confirmation_required": True, "message": "无法识别数量和单位，请确认标准重量"}
    quantity = _quantity(match["n"])
    unit, food_name = match["u"].lower(), match["food"]
    food = Repository(session).resolve_food(food_name)
    if food is None:
        return {"original_text": data.text, "food_id": None, "food_name": food_name,
                "quantity": float(quantity), "unit": unit, "grams": None, "is_estimated": True,
                "confirmation_required": True, "message": "找到多个食品参考，请先确认具体食品" if len(Repository(session).search_foods(food_name)) > 1 else "未找到食品，请先选择或创建食品"}
    if direct:
        grams = quantity * (1000 if unit in ("kg", "千克") else 1)
        return {"original_text": data.text, "food_id": food.id, "food_name": food.name,
                "quantity": float(quantity), "unit": unit, "grams": grams,
                "is_estimated": False, "confirmation_required": False, "message": "已按明确重量解析"}
    conversion = next((item for item in Repository(session).portions(food.id)
                       if item.portion_name == unit), None)
    if conversion is None:
        return {"original_text": data.text, "food_id": food.id, "food_name": food.name,
                "quantity": float(quantity), "unit": unit, "grams": None, "is_estimated": True,
                "confirmation_required": True, "message": "该份量没有标准重量，请用户确认"}
    grams = _money(quantity * conversion.gram_weight)
    return {"original_text": data.text, "food_id": food.id, "food_name": food.name,
            "quantity": float(quantity), "unit": unit, "grams": grams,
            "is_estimated": conversion.is_estimated,
            "confirmation_required": conversion.is_estimated,
            "message": "份量为估算值，请确认" if conversion.is_estimated else "已按标准份量解析"}


def create_price(session: Session, food_id: int, data: PriceCreate):
    if Repository(session).food(food_id) is None:
        raise NotFound("food not found")
    if Repository(session).user(data.user_id) is None:
        raise NotFound("user not found")
    price = FoodPrice(food_id=food_id, **data.model_dump())
    session.add(price)
    session.commit()
    package_grams = price.package_weight * (Decimal("1000") if price.unit == "kg" else Decimal("1"))
    return {"id": price.id, "food_id": food_id, **data.model_dump(),
            "price_per_100g": _money(price.price_cny * 100 / package_grams)}


def _normalized_user_food(data: UserFoodInput):
    volume = data.net_content_unit in ("ml", "l")
    net_content = data.net_content * (1000 if data.net_content_unit in ("kg", "l") else 1)
    normalized_unit = "ml" if volume else "g"
    factor = Decimal("100") / data.serving_size if data.label_basis == "per_serving" else Decimal("1")
    nutrients = {name: _money(value * factor) if value is not None else None
                 for name, value in data.nutrients.model_dump().items()}
    return {"ingredients": data.ingredients, "label_text": data.label_text,
            "other_nutrients": {key: {"value": str(_money(value.value * factor)), "unit": value.unit} for key,value in data.other_nutrients.items()},
            "name": data.name, "brand": data.brand, "barcode": data.barcode,
            "net_content": net_content, "net_content_unit": normalized_unit,
            "normalized_unit": normalized_unit, "label_basis": data.label_basis,
            "serving_size": data.serving_size, "label_source": data.label_source,
            "data_confidence": data.data_confidence,
            "nutrient_provenance": {name: item.model_dump() for name, item in data.nutrient_provenance.items()},
            **nutrients}


def _add_user_food_purchase(session: Session, food: UserFood, purchase: PackagePurchase | None):
    if purchase is None:
        return
    session.add(FoodPrice(user_food_id=food.id, user_id=food.user_id,
        package_weight=food.net_content, unit=food.normalized_unit, **purchase.model_dump()))


def user_food_read(session: Session, food: UserFood):
    from app.services.portions import options
    purchase = Repository(session).latest_user_food_price(food.id, food.user_id, purchase_only=True)
    return {"quick_portions": options(session, food).model_dump(), "ingredients": food.ingredients, "label_text": food.label_text, "other_nutrients": food.other_nutrients,
            "id": food.id, "user_id": food.user_id, "name": food.name, "brand": food.brand,
            "barcode": food.barcode, "net_content": food.net_content,
            "net_content_unit": food.net_content_unit, "normalized_unit": food.normalized_unit,
            "label_basis": food.label_basis, "serving_size": food.serving_size,
            "label_source": food.label_source, "data_confidence": food.data_confidence,
            "nutrients_per_100": {name: getattr(food, name) for name in
                ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg")},
            "nutrient_provenance": food.nutrient_provenance,
            "latest_purchase": None if purchase is None else {"price_cny": purchase.price_cny,
                "purchase_date": purchase.purchase_date, "is_free": purchase.is_free}}


def create_user_food(session: Session, user_id: int, data: UserFoodInput):
    if Repository(session).user(user_id) is None:
        raise NotFound("user not found")
    food = UserFood(user_id=user_id, **_normalized_user_food(data))
    session.add(food)
    try:
        session.flush()
        _add_user_food_purchase(session, food, data.purchase)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("barcode already exists in this user's food library") from exc
    session.refresh(food)
    return user_food_read(session, food)


def list_user_foods(session: Session, user_id: int, query: str | None):
    get_user(session, user_id)
    return [user_food_read(session, food) for food in Repository(session).user_foods(user_id, query)]


def get_user_food(session: Session, user_id: int, food_id: int):
    food = Repository(session).user_food(food_id, user_id)
    if food is None:
        raise NotFound("user food not found")
    return user_food_read(session, food)


def update_user_food(session: Session, user_id: int, food_id: int, data: UserFoodInput):
    food = Repository(session).user_food(food_id, user_id)
    if food is None:
        raise NotFound("user food not found")
    for name, value in _normalized_user_food(data).items():
        setattr(food, name, value)
    if food.preferred_unit != food.normalized_unit:
        food.preferred_amount = food.preferred_unit = None
    try:
        _add_user_food_purchase(session, food, data.purchase)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("barcode already exists in this user's food library") from exc
    session.refresh(food)
    return user_food_read(session, food)


def delete_user_food(session: Session, user_id: int, food_id: int):
    food = Repository(session).user_food(food_id, user_id)
    if food is None:
        raise NotFound("user food not found")
    food.is_deleted = True
    session.commit()


def add_user_food_purchase(session: Session, user_id: int, food_id: int, data: PackagePurchase):
    food = Repository(session).user_food(food_id, user_id)
    if food is None:
        raise NotFound("user food not found")
    _add_user_food_purchase(session, food, data)
    session.commit()
    return user_food_read(session, food)


def _cost_snapshot(meal, price, amount, package, unit):
    from app.services.pricing import cost
    if meal.cost_basis is None:
        meal.cost_basis = {"price_cny": format(price.price_cny.normalize(), "f") if price else None,
            "amount": format(package.normalize(), "f") if price else str(amount), "unit": unit,
            "kind": price.price_kind if price else "unknown", "source": "用户确认输入"}
    meal.cost_cny = cost(meal.cost_basis, amount)


def _set_meal_values(meal: MealLog, food: Food, grams: Decimal, repo: Repository):
    nutrient = food.nutrient
    factor = grams / Decimal("100")
    consumed_at = meal.consumed_at
    if consumed_at.tzinfo is None:  # SQLite test storage drops the original offset.
        consumed_at = consumed_at.replace(tzinfo=CHINA)
    price = repo.latest_price(food.id, meal.user_id, consumed_at.astimezone(CHINA).date())
    package_grams = price.package_weight * (Decimal("1000") if price.unit == "kg" else Decimal("1")) if price else None
    meal.amount = meal.consumed_weight_g = grams
    meal.unit = "g"
    for name in ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg"):
        value = getattr(nutrient, name)
        setattr(meal, name, _money(value * factor) if value is not None else None)
    _cost_snapshot(meal, price, grams, package_grams, "g")
    meal.data_source = food.source
    meal.confidence = food.data_confidence
    meal.nutrient_provenance = nutrient.nutrient_provenance


def create_meal(session: Session, data: MealCreate, *, commit: bool = True):
    repo = Repository(session)
    if repo.user(data.user_id) is None:
        raise NotFound("user not found")
    food = repo.food(data.food_id)
    if food is None or food.nutrient is None:
        raise NotFound("food or nutrient record not found")
    meal = MealLog(user_id=data.user_id, food_id=data.food_id, meal_type=data.meal_type,
                   consumed_at=datetime.now(CHINA))
    _set_meal_values(meal, food, data.grams, repo)
    session.add(meal)
    session.commit() if commit else session.flush()
    session.refresh(meal)
    return meal


def _set_user_food_meal_values(meal: MealLog, food: UserFood, amount: Decimal,
                               unit: str, repo: Repository):
    if unit != food.normalized_unit:
        raise ValueError(f"this food must be recorded in {food.normalized_unit}")
    factor = amount / Decimal("100")
    consumed_at = meal.consumed_at
    if consumed_at.tzinfo is None:
        consumed_at = consumed_at.replace(tzinfo=CHINA)
    price = repo.latest_user_food_price(food.id, meal.user_id, consumed_at.astimezone(CHINA).date())
    meal.amount, meal.unit = amount, unit
    meal.consumed_weight_g = amount if unit == "g" else None
    for name in ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg"):
        value = getattr(food, name)
        setattr(meal, name, _money(value * factor) if value is not None else None)
    _cost_snapshot(meal, price, amount, price.package_weight if price else None, unit)
    meal.data_source = food.label_source
    meal.confidence = food.data_confidence
    meal.nutrient_provenance = food.nutrient_provenance


def create_user_food_meal(session: Session, data: UserFoodMealCreate, *, commit: bool = True):
    repo = Repository(session)
    if repo.user(data.user_id) is None:
        raise NotFound("user not found")
    food = repo.user_food(data.user_food_id, data.user_id)
    if food is None:
        raise NotFound("user food not found")
    meal = MealLog(user_id=data.user_id, user_food_id=food.id, meal_type=data.meal_type,
                   consumed_at=datetime.now(CHINA))
    _set_user_food_meal_values(meal, food, data.amount, data.unit, repo)
    session.add(meal)
    session.commit() if commit else session.flush()
    session.refresh(meal)
    return meal


def update_meal(session: Session, meal_id: int, data: MealUpdate, *, commit: bool = True):
    repo = Repository(session)
    meal = repo.meal(meal_id, data.user_id)
    if meal is None:
        raise NotFound("meal not found for user")
    if meal.cost_basis is None:
        meal.cost_basis = {"price_cny": str(meal.cost_cny) if meal.cost_cny is not None else None,
            "amount": str(meal.amount), "unit": meal.unit, "kind": "legacy_snapshot", "source": "原饮食成本快照"}
    amount = data.grams if data.grams is not None else data.amount
    unit = "g" if data.grams is not None else data.unit
    if meal.food_id is not None:
        food = repo.food(meal.food_id)
        if food is None or food.nutrient is None:
            raise NotFound("food or nutrient record not found")
        if unit != "g":
            raise ValueError("public foods must be recorded in g")
        _set_meal_values(meal, food, amount, repo)
    else:
        food = repo.user_food(meal.user_food_id, data.user_id)
        if food is None:
            raise NotFound("user food not found")
        _set_user_food_meal_values(meal, food, amount, unit, repo)
    if data.meal_type is not None:
        meal.meal_type = data.meal_type
    session.commit() if commit else session.flush()
    session.refresh(meal)
    return meal


def list_meals(session: Session, user_id: int, on_date: date):
    get_user(session, user_id)
    start = datetime.combine(on_date, time.min, CHINA)
    end = start + timedelta(days=1)
    return [{"id": meal.id, "user_id": meal.user_id, "food_id": meal.food_id,
             "user_food_id": meal.user_food_id, "food_name": name,
             "amount": meal.amount, "unit": meal.unit,
             "consumed_weight_g": meal.consumed_weight_g,
             "energy_kcal": meal.energy_kcal, "protein_g": meal.protein_g,
             "carbohydrate_g": meal.carbohydrate_g, "fat_g": meal.fat_g,
             "fiber_g": meal.fiber_g, "sodium_mg": meal.sodium_mg,
             "cost_cny": meal.cost_cny, "cost_basis": meal.cost_basis, "data_source": meal.data_source,
             "confidence": meal.confidence, "nutrient_provenance": meal.nutrient_provenance,
             "consumed_at": meal.consumed_at} for meal, name in Repository(session).meals(user_id, start, end)]


def delete_meal(session: Session, meal_id: int, user_id: int, *, commit: bool = True):
    meal = Repository(session).meal(meal_id, user_id)
    if meal is None:
        raise NotFound("meal not found for user")
    session.delete(meal)
    session.commit() if commit else session.flush()


def preview_meal(session: Session, user_id: int, food_id: int, personal: bool,
                 amount: Decimal, unit: str, consumed_at: datetime | None = None, cost_basis=None):
    """Use the same snapshot calculators without adding a row to the Session."""
    repo = Repository(session)
    get_user(session, user_id)
    meal = MealLog(user_id=user_id, consumed_at=consumed_at or datetime.now(CHINA), cost_basis=cost_basis)
    food = repo.user_food(food_id, user_id) if personal else repo.food(food_id)
    if food is None:
        raise NotFound("food not found for user")
    if personal:
        _set_user_food_meal_values(meal, food, amount, unit, repo)
    else:
        if unit != "g":
            raise ValueError("public foods must be recorded in g; density is unknown")
        _set_meal_values(meal, food, amount, repo)
    return {name: getattr(meal, name) for name in ("energy_kcal", "protein_g",
        "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg", "cost_cny", "cost_basis", "data_source", "confidence", "nutrient_provenance")}


def sodium_tracking_enabled(session: Session, user_id: int) -> bool:
    row = Repository(session).diet_preferences(user_id)
    return bool(row and row.data.get("sodium_tracking_enabled") is True)


def daily_summary(session: Session, user_id: int, on_date: date | None = None):
    get_user(session, user_id)
    selected = on_date or datetime.now(CHINA).date()
    start = datetime.combine(selected, time.min, CHINA)
    end = start + timedelta(days=1)
    repo = Repository(session)
    meals = repo.daily_meals(user_id, start, end)
    names = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "cost_cny")
    totals = {name: NutritionEngine.calculate_daily_cost(getattr(meal, name) for meal in meals)
              if name == "cost_cny" else NutritionEngine.sum_known(getattr(meal, name) for meal in meals)
              for name in names}
    enabled = sodium_tracking_enabled(session, user_id)
    preferences = repo.diet_preferences(user_id)
    sodium_target = preferences.data.get('sodium_target_mg',2000) if preferences else 2000
    if enabled:
        totals["sodium_mg"] = NutritionEngine.sum_known(meal.sodium_mg for meal in meals)
    return {"user_id": user_id, "date": selected, **totals,
            "sodium_tracking_enabled": enabled, "sodium_target_mg": sodium_target if enabled else None,
            "purchase_spend_cny": repo.daily_purchase_spend(user_id, selected),
            "incomplete_fields": [name for name, value in totals.items() if value is None]}


def monthly_summary(session: Session, user_id: int, month: str):
    try:
        start = date.fromisoformat(f"{month}-01")
    except ValueError as exc:
        raise ValueError("month must use YYYY-MM") from exc
    next_month = date(start.year + 1 if start.month == 12 else start.year,
                      1 if start.month == 12 else start.month + 1, 1)
    days, selected = [], start
    while selected < next_month:
        days.append(daily_summary(session, user_id, selected))
        selected += timedelta(days=1)
    names = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "cost_cny")
    totals = {name: NutritionEngine.sum_known(day[name] for day in days) for name in names}
    enabled = sodium_tracking_enabled(session, user_id)
    if enabled:
        totals["sodium_mg"] = NutritionEngine.sum_known(day["sodium_mg"] for day in days)
    return {"user_id": user_id, "month": month, "days": days, **totals,
            "sodium_tracking_enabled": enabled,
            "purchase_spend_cny": NutritionEngine.sum_known(day["purchase_spend_cny"] for day in days),
            "incomplete_fields": [name for name, value in totals.items() if value is None]}


def apply_meal_cost(session, meal_id, user_id, basis):
    """Only explicit, confirmed price correction updates an existing meal snapshot."""
    from app.services.pricing import cost
    meal = Repository(session).lock_meal(meal_id, user_id)
    if meal is None:
        raise NotFound("meal not found for user")
    meal.cost_basis = basis
    meal.cost_cny = cost(basis, meal.amount)
    session.flush()
    return meal
