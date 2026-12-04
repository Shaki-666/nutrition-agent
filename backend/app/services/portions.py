"""One source for personal quick portions, shared by cards and Agent tools."""
from app.repositories.store import Repository
from app.schemas.api import FoodQuantity, FoodQuickPortions, PortionPreferenceInput


def options(session, food):
    def quantity(amount, unit):
        return FoodQuantity(amount=float(amount), unit=unit) if amount is not None and unit in ('g', 'ml') else None
    preferred = quantity(food.preferred_amount, food.preferred_unit)
    if preferred and preferred.unit != food.normalized_unit:
        preferred = None
    meal = Repository(session).latest_user_food_meal(food.id, food.user_id)
    last = quantity(meal.amount, meal.unit) if meal and meal.unit == food.normalized_unit else None
    package = quantity(food.net_content, food.net_content_unit) if food.net_content_unit == food.normalized_unit else None
    primary, source = None, 'manual'
    for candidate, label in ((preferred, 'preferred'), (last, 'last_used'), (package, 'package')):
        if candidate and candidate.amount <= 10000:
            primary, source = candidate, label
            break
    if primary is None and food.normalized_unit in ('g', 'ml'):
        primary, source = quantity(100, food.normalized_unit), 'default'
    return FoodQuickPortions(preferred=preferred, last_used=last, last_meal_id=meal.id if meal else None,
        package=package, primary=primary, source=source)


def save(session, user_id, food_id, data: PortionPreferenceInput | None, *, commit=True):
    from app.services.nutrition import NotFound, user_food_read
    food = Repository(session).lock_user_food(food_id, user_id)
    if food is None:
        raise NotFound('user food not found for this user')
    if data and data.unit != food.normalized_unit:
        raise ValueError('常用份量必须使用食品标签单位，不能把 ml 与 g 直接换算')
    food.preferred_amount = data.amount if data else None
    food.preferred_unit = data.unit if data else None
    session.commit() if commit else session.flush()
    return user_food_read(session, food)
