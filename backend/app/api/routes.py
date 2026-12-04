from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.schemas.api import (FoodCreate, FoodRead, HealthRead, MealCreate, MealRead, MealUpdate,
                             MonthlySummaryRead, PackagePurchase, PriceCreate, PriceRead, ResolveInput,
                             ResolveRead, SummaryRead, TargetInput, TargetRead,
                             UserCreate, UserFoodInput, UserFoodMealCreate,
                             UserFoodRead, UserRead)
from app.schemas.api import PortionPreferenceInput
from app.schemas.carbohydrate import PersonalTargetRead
from app.services import portions
from app.core.auth import require_agent_owner
from app.services import nutrition as service


router = APIRouter()


@router.get("/health", response_model=HealthRead)
def health(session: Session = Depends(get_session)):
    try:
        session.execute(text("SELECT 1"))
        return {"service": "ok", "database": "ok"}
    except Exception:
        raise HTTPException(503, detail={"service": "ok", "database": "unavailable"})


@router.post("/api/v1/nutrition/targets", response_model=TargetRead)
def nutrition_targets(data: TargetInput):
    try:
        return service.targets(data)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.post("/api/v1/users", response_model=UserRead, status_code=201)
def create_user(data: UserCreate, session: Session = Depends(get_session)):
    return service.create_user(session, data)


@router.get("/api/v1/users/{user_id}", response_model=UserRead)
def get_user(user_id: int, session: Session = Depends(get_session)):
    try:
        return service.get_user(session, user_id)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get('/api/v1/users/{user_id}/nutrition-targets', response_model=PersonalTargetRead)
def user_nutrition_targets(user_id: int, n_train: int = Query(ge=0, le=7),
                           session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    from app.api.agent import execute
    return execute(session, service.user_targets, session, user_id, n_train)


@router.put("/api/v1/users/{user_id}", response_model=UserRead)
def update_user(user_id: int, data: UserCreate, session: Session = Depends(get_session)):
    try:
        return service.update_user(session, user_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.post("/api/v1/foods", response_model=FoodRead, status_code=201)
def create_food(data: FoodCreate, session: Session = Depends(get_session)):
    try:
        return service.create_food(session, data)
    except service.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.get("/api/v1/foods/search", response_model=list[FoodRead])
def search_foods(q: str | None = Query(default=None, min_length=1, max_length=120),
                 barcode: str | None = Query(default=None, min_length=8, max_length=14),
                 session: Session = Depends(get_session)):
    if not q and not barcode:
        raise HTTPException(422, detail="q or barcode is required")
    return service.search_foods(session, q, barcode)


@router.post("/api/v1/foods/resolve", response_model=ResolveRead)
def resolve_food(data: ResolveInput, session: Session = Depends(get_session)):
    return service.resolve_food(session, data)


@router.get("/api/v1/foods/{food_id}", response_model=FoodRead)
def get_food(food_id: int, session: Session = Depends(get_session)):
    try:
        return service.get_food(session, food_id)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.post("/api/v1/users/{user_id}/foods", response_model=UserFoodRead, status_code=201)
def create_user_food(user_id: int, data: UserFoodInput, session: Session = Depends(get_session)):
    try:
        return service.create_user_food(session, user_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except service.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.get("/api/v1/users/{user_id}/foods", response_model=list[UserFoodRead])
def list_user_foods(user_id: int, q: str | None = Query(default=None, max_length=120),
                    session: Session = Depends(get_session)):
    try:
        return service.list_user_foods(session, user_id, q)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/api/v1/users/{user_id}/foods/{food_id}", response_model=UserFoodRead)
def get_user_food(user_id: int, food_id: int, session: Session = Depends(get_session)):
    try:
        return service.get_user_food(session, user_id, food_id)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.put("/api/v1/users/{user_id}/foods/{food_id}", response_model=UserFoodRead)
def update_user_food(user_id: int, food_id: int, data: UserFoodInput,
                     session: Session = Depends(get_session)):
    try:
        return service.update_user_food(session, user_id, food_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except service.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.delete("/api/v1/users/{user_id}/foods/{food_id}", status_code=204)
def delete_user_food(user_id: int, food_id: int, session: Session = Depends(get_session)):
    try:
        service.delete_user_food(session, user_id, food_id)
        return Response(status_code=204)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.post("/api/v1/users/{user_id}/foods/{food_id}/purchases", response_model=UserFoodRead, status_code=201)
def add_user_food_purchase(user_id: int, food_id: int, data: PackagePurchase,
                           session: Session = Depends(get_session)):
    try:
        return service.add_user_food_purchase(session, user_id, food_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.put('/api/v1/users/{user_id}/foods/{food_id}/preferred-portion', response_model=UserFoodRead)
def set_preferred_portion(user_id: int, food_id: int, data: PortionPreferenceInput,
                         session: Session = Depends(get_session), owner: str = Depends(require_agent_owner)):
    try:
        return portions.save(session, user_id, food_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.delete('/api/v1/users/{user_id}/foods/{food_id}/preferred-portion', response_model=UserFoodRead)
def reset_preferred_portion(user_id: int, food_id: int, session: Session = Depends(get_session),
                           owner: str = Depends(require_agent_owner)):
    try:
        return portions.save(session, user_id, food_id, None)
    except service.NotFound as exc:
        raise HTTPException(404, str(exc)) from None


@router.post("/api/v1/meals", response_model=MealRead, status_code=201)
def create_meal(data: MealCreate, session: Session = Depends(get_session)):
    try:
        return service.create_meal(session, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/api/v1/meals", response_model=list[MealRead])
def list_meals(user_id: int = Query(gt=0), on_date: date = Query(alias="date"),
               session: Session = Depends(get_session)):
    try:
        return service.list_meals(session, user_id, on_date)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.post("/api/v1/meals/user-foods", response_model=MealRead, status_code=201)
def create_user_food_meal(data: UserFoodMealCreate, session: Session = Depends(get_session)):
    try:
        return service.create_user_food_meal(session, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.patch("/api/v1/meals/{meal_id}", response_model=MealRead)
def update_meal(meal_id: int, data: MealUpdate, session: Session = Depends(get_session)):
    try:
        return service.update_meal(session, meal_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.delete("/api/v1/meals/{meal_id}", status_code=204)
def delete_meal(meal_id: int, user_id: int = Query(gt=0), session: Session = Depends(get_session)):
    try:
        service.delete_meal(session, meal_id, user_id)
        return Response(status_code=204)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.post("/api/v1/foods/{food_id}/prices", response_model=PriceRead, status_code=201)
def create_price(food_id: int, data: PriceCreate, session: Session = Depends(get_session)):
    try:
        return service.create_price(session, food_id, data)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/api/v1/daily-summary/{user_id}", response_model=SummaryRead)
def daily_summary(user_id: int, on_date: date | None = Query(default=None, alias="date"),
                  session: Session = Depends(get_session)):
    try:
        return service.daily_summary(session, user_id, on_date)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc


@router.get("/api/v1/monthly-summary/{user_id}", response_model=MonthlySummaryRead)
def monthly_summary(user_id: int, month: str = Query(pattern=r"^\d{4}-\d{2}$"),
                    session: Session = Depends(get_session)):
    try:
        return service.monthly_summary(session, user_id, month)
    except service.NotFound as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
