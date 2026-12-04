from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Sex = Literal["male", "female"]
Goal = Literal["fat_loss", "muscle_gain", "maintain"]
Activity = Literal["sedentary", "light", "moderate", "active", "very_active"]
Confidence = Literal["verified", "estimated"]


class HealthRead(BaseModel):
    service: str
    database: str


class BodyInput(BaseModel):
    sex: Sex
    age: int = Field(ge=18, le=100)
    height_cm: Decimal = Field(gt=0, le=300)
    current_weight_kg: Decimal = Field(gt=0, le=500)
    body_fat_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    goal: Goal
    activity_level: Activity


class UserCreate(BodyInput):
    pass


class UserRead(BodyInput):
    id: int
    model_config = ConfigDict(from_attributes=True)


class TargetInput(BodyInput):
    n_train: int = Field(ge=0, le=7, strict=True)


class TargetRead(BaseModel):
    base_target: float
    training_day_target: float
    rest_day_target: float
    protein_g: float
    fat_g: float
    carbs_g: dict[Literal["training_day", "rest_day"], float]
    n_train: int
    calculation_version: str


class NutrientInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    energy_kcal: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    protein_g: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    carbohydrate_g: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    fat_g: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    fiber_g: Decimal | None = Field(default=None, ge=0, decimal_places=2)
    sodium_mg: Decimal | None = Field(default=None, ge=0, decimal_places=2)


class NutrientRead(BaseModel):
    energy_kcal: float | None = None
    protein_g: float | None = None
    carbohydrate_g: float | None = None
    fat_g: float | None = None
    fiber_g: float | None = None
    sodium_mg: float | None = None


class NutrientProvenance(BaseModel):
    source: str = Field(min_length=1, max_length=120, pattern=r"\S")
    confidence: Confidence
    is_estimated: bool = Field(default=False, exclude_if=lambda value: value is False)


class PortionInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    gram_weight: Decimal = Field(gt=0, le=10000, decimal_places=2)
    is_estimated: bool
    source: str = Field(min_length=1, max_length=120)


class PortionRead(PortionInput):
    id: int


class FoodCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    canonical_name: str = Field(min_length=1, max_length=120)
    barcode: str | None = Field(default=None, min_length=8, max_length=14, pattern=r"^\d+$")
    source: str = Field(min_length=1, max_length=120, pattern=r"\S")
    source_license: str | None = Field(default=None, max_length=80)
    source_reference: str | None = Field(default=None, max_length=255)
    data_confidence: Confidence
    nutrients_per_100g: NutrientInput
    nutrient_provenance: dict[str, NutrientProvenance] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list, max_length=30)
    portions: list[PortionInput] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def complete_provenance(self):
        if any(not alias.strip() or len(alias) > 120 for alias in self.aliases):
            raise ValueError("aliases must contain 1 to 120 non-whitespace characters")
        present = {name for name, value in self.nutrients_per_100g.model_dump().items() if value is not None}
        if set(self.nutrient_provenance) - present:
            raise ValueError("provenance must refer only to known nutrient values")
        for name in present - set(self.nutrient_provenance):
            self.nutrient_provenance[name] = NutrientProvenance(
                source=self.source, confidence=self.data_confidence,
                is_estimated=self.data_confidence == "estimated")
        return self


class FoodRead(BaseModel):
    id: int
    name: str
    canonical_name: str
    barcode: str | None
    source: str
    source_license: str | None
    source_reference: str | None
    data_confidence: Confidence
    nutrients_per_100g: NutrientRead
    nutrient_provenance: dict[str, NutrientProvenance]
    aliases: list[str]
    portions: list[PortionRead]


class ResolveInput(BaseModel):
    text: str = Field(min_length=1, max_length=120)


class ResolveRead(BaseModel):
    original_text: str
    food_id: int | None
    food_name: str | None
    quantity: float | None
    unit: str | None
    grams: float | None
    is_estimated: bool
    confirmation_required: bool
    message: str


class PriceCreate(BaseModel):
    user_id: int = Field(gt=0)
    price_cny: Decimal = Field(ge=0, decimal_places=2)
    package_weight: Decimal = Field(ge=Decimal("0.01"), decimal_places=2)
    unit: Literal["g", "kg"]
    purchase_date: date
    is_free: bool

    @model_validator(mode="after")
    def explicit_free(self):
        if (self.price_cny == 0) != self.is_free:
            raise ValueError("zero price requires is_free=true; paid prices require is_free=false")
        return self


class PriceRead(PriceCreate):
    id: int
    food_id: int
    price_per_100g: float


class PackagePurchase(BaseModel):
    price_cny: Decimal = Field(ge=0, decimal_places=2)
    purchase_date: date
    is_free: bool

    @model_validator(mode="after")
    def explicit_free(self):
        if (self.price_cny == 0) != self.is_free:
            raise ValueError("zero price requires is_free=true; paid prices require is_free=false")
        return self


class PackagePurchaseRead(BaseModel):
    price_cny: float
    purchase_date: date
    is_free: bool


class OtherNutrient(BaseModel):
    value: Decimal = Field(ge=0, le=1000000, decimal_places=2)
    unit: Literal["g", "mg", "μg"]


class UserFoodInput(BaseModel):
    ingredients: str | None = Field(default=None, max_length=6000)
    label_text: str | None = Field(default=None, max_length=12000)
    other_nutrients: dict[str, OtherNutrient] = Field(default_factory=dict, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    brand: str | None = Field(default=None, max_length=120)
    barcode: str | None = Field(default=None, min_length=8, max_length=14, pattern=r"^\d+$")
    net_content: Decimal = Field(gt=0, le=100000, decimal_places=2)
    net_content_unit: Literal["g", "kg", "ml", "l"]
    label_basis: Literal["per_100g", "per_100ml", "per_serving"]
    serving_size: Decimal | None = Field(default=None, gt=0, le=100000, decimal_places=2)
    serving_unit: Literal["g", "ml"] | None = None
    label_source: str = Field(min_length=1, max_length=120)
    data_confidence: Confidence
    nutrients: NutrientInput
    nutrient_provenance: dict[str, NutrientProvenance] = Field(default_factory=dict)
    purchase: PackagePurchase | None = None

    @model_validator(mode="after")
    def validate_label(self):
        if self.label_basis == "per_serving" and (self.serving_size is None or self.serving_unit is None):
            raise ValueError("per_serving labels require serving_size and serving_unit")
        expected = "g" if self.label_basis == "per_100g" else "ml" if self.label_basis == "per_100ml" else self.serving_unit
        package_unit = "g" if self.net_content_unit in ("g", "kg") else "ml"
        if expected != package_unit:
            raise ValueError("label basis unit must match net content unit")
        present = {name for name, value in self.nutrients.model_dump().items() if value is not None}
        if set(self.nutrient_provenance) - present:
            raise ValueError("provenance must refer only to known nutrient values")
        for name in present - set(self.nutrient_provenance):
            self.nutrient_provenance[name] = NutrientProvenance(
                source=self.label_source, confidence=self.data_confidence,
                is_estimated=self.data_confidence == "estimated")
        return self


class FoodQuantity(BaseModel):
    amount: float = Field(gt=0)
    unit: Literal['g', 'ml']


class PortionPreferenceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    amount: Decimal = Field(ge=Decimal('0.01'), le=10000, decimal_places=2)
    unit: Literal['g', 'ml']


class FoodQuickPortions(BaseModel):
    preferred: FoodQuantity | None = None
    last_used: FoodQuantity | None = None
    last_meal_id: int | None = None
    package: FoodQuantity | None = None
    primary: FoodQuantity | None = None
    source: Literal['preferred', 'last_used', 'package', 'default', 'manual']


class UserFoodRead(BaseModel):
    quick_portions: FoodQuickPortions | None = None
    ingredients: str | None = None
    label_text: str | None = None
    other_nutrients: dict[str, OtherNutrient] = Field(default_factory=dict)
    id: int
    user_id: int
    name: str
    brand: str | None
    barcode: str | None
    net_content: float
    net_content_unit: Literal["g", "ml"]
    normalized_unit: Literal["g", "ml"]
    label_basis: Literal["per_100g", "per_100ml", "per_serving"]
    serving_size: float | None
    label_source: str
    data_confidence: Confidence
    nutrients_per_100: NutrientRead
    nutrient_provenance: dict[str, NutrientProvenance]
    latest_purchase: PackagePurchaseRead | None


class UserFoodMealCreate(BaseModel):
    user_id: int = Field(gt=0)
    user_food_id: int = Field(gt=0)
    amount: Decimal = Field(gt=0, le=10000, decimal_places=2)
    unit: Literal["g", "ml"]
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] = "snack"


class MealCreate(BaseModel):
    user_id: int = Field(gt=0)
    food_id: int = Field(gt=0)
    grams: Decimal = Field(ge=Decimal("0.01"), le=10000, decimal_places=2)
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] = "snack"


class MealUpdate(BaseModel):
    user_id: int = Field(gt=0)
    grams: Decimal | None = Field(default=None, ge=Decimal("0.01"), le=10000, decimal_places=2)
    amount: Decimal | None = Field(default=None, ge=Decimal("0.01"), le=10000, decimal_places=2)
    unit: Literal["g", "ml"] | None = None
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"] | None = None

    @model_validator(mode="after")
    def one_amount(self):
        if (self.grams is None) == (self.amount is None):
            raise ValueError("provide exactly one of grams or amount")
        if self.amount is not None and self.unit is None:
            raise ValueError("amount requires unit")
        if self.grams is not None and self.unit not in (None, "g"):
            raise ValueError("grams only supports unit g")
        return self


class MealRead(BaseModel):
    fiber_g: float | None = None
    sodium_mg: float | None = None
    id: int
    user_id: int
    food_id: int | None
    user_food_id: int | None
    food_name: str | None = None
    amount: float
    unit: Literal["g", "ml"]
    consumed_weight_g: float | None
    energy_kcal: float | None
    protein_g: float | None
    carbohydrate_g: float | None
    fat_g: float | None
    cost_cny: float | None
    cost_basis: dict | None = None
    data_source: str
    confidence: Confidence
    nutrient_provenance: dict[str, NutrientProvenance]
    consumed_at: datetime


class SummaryRead(BaseModel):
    sodium_tracking_enabled: bool = False
    sodium_mg: float | None = None
    sodium_target_mg: int | None = None
    user_id: int
    date: date
    energy_kcal: float | None
    protein_g: float | None
    carbohydrate_g: float | None
    fat_g: float | None
    cost_cny: float | None
    purchase_spend_cny: float
    incomplete_fields: list[str]


class MonthlySummaryRead(BaseModel):
    sodium_tracking_enabled: bool = False
    sodium_mg: float | None = None
    user_id: int
    month: str
    days: list[SummaryRead]
    energy_kcal: float | None
    protein_g: float | None
    carbohydrate_g: float | None
    fat_g: float | None
    cost_cny: float | None
    purchase_spend_cny: float
    incomplete_fields: list[str]
