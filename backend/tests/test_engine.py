from decimal import Decimal

import pytest

from app.nutrition.engine import NutritionEngine as E
from app.schemas.api import BodyInput


def test_bmr_tdee_and_goals():
    assert E.calculate_bmr("male", 30, 180, 80) == Decimal("1780.00")
    assert E.calculate_tdee(1780, "moderate") == Decimal("2759.00")
    assert E.calculate_calorie_target(2759, "fat_loss") == Decimal("2459.00")
    assert E.calculate_calorie_target(2759, "muscle_gain") == Decimal("3059.00")
    assert E.calculate_calorie_target(2759, "maintain") == Decimal("2759.00")


def test_macros_gap_cost_and_checkin():
    macros = E.calculate_macro_targets(2459, 80, "fat_loss")
    assert macros == {"protein_g": Decimal("144.00"), "fat_g": Decimal("64.00"), "carbohydrate_g": Decimal("326.75")}
    assert E.calculate_nutrient_gap({"energy": 2000}, {"energy": 2459}) == {"energy": Decimal("-459.00")}
    assert E.calculate_daily_cost(["12.33", "3.11"]) == Decimal("15.44")
    assert E.evaluate_checkin(2459, 2459, 144, 144) == "compliant"
    assert E.evaluate_checkin(0, 2459, 0, 144) == "normal"
    assert E.evaluate_checkin(3000, 2459, 100, 144) == "failed"
    assert E.evaluate_checkin(3000, 2459, 100, 144, cheat=True) == "cheat"
    assert E.evaluate_checkin(3000, 2459, 100, 144, post_cheat=True) == "post_cheat"


@pytest.mark.parametrize("arguments", [
    ("male", 30, 180, -1), ("male", 30, 0, 80), ("male", 17, 180, 80),
    ("male", 101, 180, 80), ("other", 30, 180, 80),
])
def test_invalid_bmr(arguments):
    with pytest.raises(ValueError):
        E.calculate_bmr(*arguments)


def test_invalid_goal_and_cost():
    with pytest.raises(ValueError):
        E.calculate_calorie_target(2000, "unsupported")
    with pytest.raises(ValueError):
        E.calculate_daily_cost([1, -2])
    with pytest.raises(ValueError):
        E.calculate_macro_targets(200, 100, "fat_loss")
    with pytest.raises(ValueError):
        E.calculate_calorie_target(200, "fat_loss")


def test_rounding_energy_balance_unknowns_and_validation():
    assert E._round(Decimal("1.005")) == Decimal("1.01")
    assert E.calculate_bmr("female", 30, 165, 60) == Decimal("1320.25")
    macros = E.calculate_macro_targets(Decimal("2000"), Decimal("60"), "maintain")
    energy = 4 * macros["protein_g"] + 9 * macros["fat_g"] + 4 * macros["carbohydrate_g"]
    assert abs(energy - Decimal("2000")) <= Decimal("0.02")
    assert E.sum_known([Decimal("1.005"), Decimal("2.005")]) == Decimal("3.01")
    assert E.sum_known([1, None]) is None
    assert E.calculate_daily_cost([Decimal("0"), None]) is None
    assert E.calculate_nutrient_gap({"protein_g": None}, {"protein_g": 100}) == {"protein_g": None}
    for invalid in ("NaN", "Infinity", "abc", None):
        with pytest.raises(ValueError):
            E.calculate_tdee(invalid, "light")
    with pytest.raises(ValueError):
        E.evaluate_checkin(-1, 2000, 100, 100, cheat=True)


def test_required_fields():
    with pytest.raises(Exception):
        BodyInput.model_validate({"sex": "male"})


@pytest.mark.parametrize("n_train", [3, 4, 6])
def test_weekly_calories_and_fixed_macros(n_train):
    base = Decimal("2459.00")
    days = E.calculate_day_targets(base, 80, "fat_loss", n_train)
    training, rest = days["training_day"], days["rest_day"]
    assert abs(training["target_calories"] * n_train + rest["target_calories"] * (7 - n_train) - base * 7) <= Decimal("0.04")
    assert training["protein_g"] == rest["protein_g"]
    assert training["fat_g"] == rest["fat_g"]
    assert training["carbohydrate_g"] > rest["carbohydrate_g"]


def test_seven_training_days_do_not_cycle():
    for n_train in (0, 7):
        days = E.calculate_day_targets(2459, 80, "fat_loss", n_train)
        assert days["training_day"] == days["rest_day"]
        assert days["training_day"]["target_calories"] == Decimal("2459.00")


@pytest.mark.parametrize("n_train", [-1, 8, 3.5, True, "3"])
def test_invalid_training_days(n_train):
    with pytest.raises(ValueError, match="n_train"):
        E.calculate_day_targets(2459, 80, "fat_loss", n_train)


def test_insufficient_calories_rejects_negative_carbs():
    with pytest.raises(ValueError, match="protein and fat"):
        E.calculate_day_targets(1200, 100, "fat_loss", 6)
    with pytest.raises(ValueError, match="protein and fat"):
        E.calculate_day_targets(700, 100, "fat_loss", 6)
    with pytest.raises(ValueError, match="protein and fat"):
        E.calculate_macro_targets(Decimal("1151.99"), 80, "fat_loss")


def test_training_bonus_is_capped_at_150_kcal():
    days = E.calculate_day_targets(4000, 80, "maintain", 4)
    assert days["training_day"]["target_calories"] == Decimal("4150.00")
    assert days["rest_day"]["target_calories"] == Decimal("3800.00")
