"""LLM plans contain language only; all food facts come from the services."""
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.api import MealRead, NutrientRead, SummaryRead, TargetRead, FoodQuickPortions, FoodQuantity
from app.services.pricing import PriceInput
from app.schemas.knowledge import KnowledgeAnswer
from app.schemas.planning import RemainingRead, PlanningRead, PlanningMutation, CombinationRead
from app.schemas.carbohydrate import CarbohydrateCard, PersonalTargetRead


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FoodMention(StrictModel):
    quantity_source: Literal['explicit', 'preferred', 'last'] = 'explicit'
    query: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=120)


class NavigationIntent(StrictModel):
    capture: Literal["all", "barcode", "nutrition", "ingredients"] | None = None
    target: Literal["pantry_new", "pantry_edit", "pantry", "profile", "settings", "stats", "food_search", "meals", "choose", "planning_settings"]
    food_name: str | None = Field(default=None, min_length=1, max_length=120)
    price_cny: Decimal | None = Field(default=None, ge=0, le=1000000, decimal_places=2)
    height_cm: Decimal | None = Field(default=None, ge=100, le=250, decimal_places=2)
    weight_kg: Decimal | None = Field(default=None, ge=30, le=300, decimal_places=2)
    n_train: int | None = Field(default=None, ge=0, le=7, strict=True)

    @model_validator(mode="after")
    def allowed_fields(self):
        allowed = {"pantry_new": {"food_name", "capture"}, "pantry_edit": {"food_name", "price_cny"},
            "pantry": {"food_name"}, "food_search": {"food_name"},
            "profile": {"height_cm", "weight_kg"}, "settings": {"n_train"}}
        supplied = {key for key in type(self).model_fields if key != "target" and getattr(self, key) is not None}
        if supplied - allowed.get(self.target, set()):
            raise ValueError("navigation fields do not match the allowed target")
        return self


class IntentPlan(StrictModel):
    intent: Literal["create", "update", "delete", "summary", "list", "navigate", "targets", "trend", "price", "preference", "knowledge", "unsupported", "planning", "remaining", "combination_save", "combination_use"]
    foods: list[FoodMention] = Field(default_factory=list, max_length=10)
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] = "snack"
    focus: Literal["all", "protein", "energy", "cost", "sodium", "remaining", "remaining_protein", "remaining_energy"] = "all"
    navigation: NavigationIntent | None = None

    @model_validator(mode="after")
    def validate_operation(self):
        if self.intent in ("create", "update", "delete", "preference") and not self.foods:
            raise ValueError("food operations require at least one food")
        if self.intent in ("update", "delete", "preference") and len(self.foods) != 1:
            raise ValueError("change one recent record at a time")
        if self.intent not in ("create", "update", "delete", "price", "preference") and self.foods:
            raise ValueError("read operations must not contain food changes")
        if (self.intent == "navigate") != (self.navigation is not None):
            raise ValueError("only navigation intent requires navigation parameters")
        return self


class ReplyPlan(StrictModel):
    # The provider selects wording, never writes numeric claims. The server fills facts.
    tone: Literal["warm", "plain"]


class AgentState(str, Enum):
    NEEDS_CARBOHYDRATE_DETAILS = 'NEEDS_CARBOHYDRATE_DETAILS'
    IDLE = "IDLE"
    PARSING = "PARSING"
    SEARCHING_FOOD = "SEARCHING_FOOD"
    RETRIEVING_KNOWLEDGE = "RETRIEVING_KNOWLEDGE"
    NEEDS_FOOD_CONFIRMATION = "NEEDS_FOOD_CONFIRMATION"
    NEEDS_PORTION_CONFIRMATION = "NEEDS_PORTION_CONFIRMATION"
    READY_TO_COMMIT = "READY_TO_COMMIT"
    READY_TO_NAVIGATE = "READY_TO_NAVIGATE"
    COMMITTING = "COMMITTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class AgentMessage(StrictModel):
    day_type: Literal['training','rest'] | None = None
    day_date: date | None = None
    context_action_id: UUID | None = None
    user_id: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=500)
    n_train: int = Field(ge=0, le=7, strict=True)
    message_id: UUID

    @model_validator(mode='after')
    def paired_day(self):
        if (self.day_type is None) != (self.day_date is None):
            raise ValueError('day_type and day_date must be supplied together')
        return self


class FoodRef(StrictModel):
    kind: Literal["public", "personal"]
    id: int = Field(gt=0)


class FoodOption(FoodRef):
    brand: str | None = None
    quick_portions: FoodQuickPortions | None = None
    barcode: str | None = None
    price_kind: Literal["reference", "purchase"] | None = None
    name: str
    unit: Literal["g", "ml"]
    source: str
    confidence: Literal["verified", "estimated"]
    nutrients_per_100: NutrientRead
    price_cny: float | None
    package_amount: float | None
    portions: list[str]
    nutrient_provenance: dict
    source_license: str | None = None
    source_reference: str | None = None


class MealFacts(BaseModel):
    fiber_g: float | None = None
    sodium_mg: float | None = None
    energy_kcal: float | None
    protein_g: float | None
    carbohydrate_g: float | None
    fat_g: float | None
    cost_cny: float | None
    cost_basis: dict | None = None
    data_source: str
    confidence: Literal["verified", "estimated"]
    nutrient_provenance: dict


class AgentItem(BaseModel):
    quantity_source: Literal['explicit', 'preferred', 'last'] = 'explicit'
    portion_basis: Literal['explicit', 'preferred', 'last_used', 'package', 'serving'] = 'explicit'
    portion_snapshot: dict | None = None
    preferred_before: FoodQuantity | None = None
    price_draft: dict | None = None
    price: PriceInput | None = None
    price_baseline: dict | None = None
    index: int
    query: str
    original_text: str
    candidates: list[FoodOption]
    selected: FoodRef | None
    food_name: str | None
    quantity: float | None
    portion_unit: str | None
    amount: float | None
    unit: Literal["g", "ml"] | None
    estimated: bool
    confirmation_required: bool
    message: str
    facts: MealFacts | None
    meal_id: int | None = None
    recorded_at: datetime | None = None
    before: MealRead | None = None
    recent_candidates: list[MealRead] = Field(default_factory=list)


class ItemEdit(StrictModel):
    price: PriceInput | None = None
    index: int = Field(ge=0, le=9)
    food: FoodRef | None = None
    meal_id: int | None = Field(default=None, gt=0)
    amount: Decimal | None = Field(default=None, ge=Decimal("0.01"), le=10000, decimal_places=2)
    unit: Literal["g", "ml"] | None = None

    @model_validator(mode="after")
    def paired_unit(self):
        if (self.amount is None) != (self.unit is None):
            raise ValueError("amount and unit must be supplied together")
        return self


class ActionEdit(StrictModel):
    user_id: int = Field(gt=0)
    revision: int = Field(ge=1)
    items: list[ItemEdit] = Field(min_length=1, max_length=10)


class ActionConfirm(StrictModel):
    user_id: int = Field(gt=0)
    revision: int = Field(ge=1)
    accept_estimated: bool = False


class ActionCancel(StrictModel):
    user_id: int = Field(gt=0)


class ToolEvent(BaseModel):
    name: str
    success: bool
    latency_ms: int


class NavigationCard(BaseModel):
    capture: Literal["all", "barcode", "nutrition", "ingredients"] | None = None
    target: Literal["pantry_new", "pantry_edit", "pantry", "profile", "settings", "stats", "food_search", "meals", "planning_settings"]
    title: str
    description: str
    button: str
    food_id: int | None = None
    food_name: str | None = None
    price_cny: float | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    n_train: int | None = None


class AgentRead(BaseModel):
    carbohydrate: CarbohydrateCard | None = None
    knowledge: KnowledgeAnswer | None = None
    request_id: UUID
    provider: str
    state: AgentState
    states: list[AgentState]
    reply: str
    action_id: UUID | None = None
    revision: int | None = None
    operation: Literal["create", "update", "delete", "navigate", "price", "preference", "diet_preferences", "combination_mutation"] | None = None
    expires_at: datetime | None = None
    items: list[AgentItem] = Field(default_factory=list)
    tools: list[ToolEvent] = Field(default_factory=list)
    summary: SummaryRead | None = None
    targets: PersonalTargetRead | None = None
    meals: list[MealRead] = Field(default_factory=list)
    navigation: list[NavigationCard] = Field(default_factory=list)
    trend: list[SummaryRead] = Field(default_factory=list)
    error_code: str | None = None
    date: date

    remaining: RemainingRead | None = None
    planning: PlanningRead | None = None
    planning_mutation: PlanningMutation | None = None
    combinations: list[CombinationRead] = Field(default_factory=list)


class QuickRecordInput(StrictModel):
    user_id: int = Field(gt=0)
    user_food_id: int = Field(gt=0)
    amount: Decimal = Field(ge=Decimal('0.01'), le=10000, decimal_places=2)
    unit: Literal['g', 'ml']
    meal_type: Literal['breakfast', 'lunch', 'dinner', 'snack'] = 'snack'
    message_id: UUID
