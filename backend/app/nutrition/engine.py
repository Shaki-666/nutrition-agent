from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


class NutritionEngine:
    VERSION = "v1"
    ACTIVITY = {
        "sedentary": Decimal("1.2"), "light": Decimal("1.375"),
        "moderate": Decimal("1.55"), "active": Decimal("1.725"),
        "very_active": Decimal("1.9"),
    }
    GOALS = {"fat_loss": Decimal("-300"), "muscle_gain": Decimal("300"), "maintain": Decimal("0")}

    @staticmethod
    def _d(value):
        try:
            number = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("invalid numeric value") from exc
        if not number.is_finite():
            raise ValueError("numeric value must be finite")
        return number

    @staticmethod
    def _round(value):
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @classmethod
    def calculate_bmr(cls, sex, age, height_cm, weight_kg):
        if sex not in ("male", "female") or type(age) is not int or not 18 <= age <= 100 or cls._d(height_cm) <= 0 or cls._d(weight_kg) <= 0:
            raise ValueError("sex, age (18-100), height and weight must be valid")
        offset = 5 if sex == "male" else -161
        return cls._round(10 * cls._d(weight_kg) + Decimal("6.25") * cls._d(height_cm) - 5 * age + offset)

    @classmethod
    def calculate_tdee(cls, bmr, activity_level):
        if cls._d(bmr) <= 0 or activity_level not in cls.ACTIVITY:
            raise ValueError("invalid BMR or activity level")
        return cls._round(cls._d(bmr) * cls.ACTIVITY[activity_level])

    @classmethod
    def calculate_calorie_target(cls, tdee, goal):
        if goal not in cls.GOALS or cls._d(tdee) <= 0:
            raise ValueError("invalid goal or TDEE")
        target = cls._round(cls._d(tdee) + cls.GOALS[goal])
        if target <= 0:
            raise ValueError("calorie target must be positive")
        return target

    @classmethod
    def calculate_macro_targets(cls, target_calories, weight_kg, goal):
        if goal not in cls.GOALS or cls._d(weight_kg) <= 0:
            raise ValueError("invalid goal or weight")
        protein = cls._round(cls._d(weight_kg) * (Decimal("1.6") if goal == "maintain" else Decimal("1.8")))
        fat = cls._round(cls._d(weight_kg) * Decimal("0.8"))
        remaining = cls._d(target_calories) - 4 * protein - 9 * fat
        if remaining < 0:
            raise ValueError("target calories cannot cover protein and fat targets")
        carbohydrate = cls._round(remaining / 4)
        return {"protein_g": protein, "fat_g": fat, "carbohydrate_g": carbohydrate}

    @classmethod
    def calculate_day_targets(cls, base_target, weight_kg, goal, n_train):
        if type(n_train) is not int or not 0 <= n_train <= 7:
            raise ValueError("n_train must be an integer from 0 to 7")
        base_target = cls._round(cls._d(base_target))
        if base_target <= 0:
            raise ValueError("base target must be positive")
        n_rest = 7 - n_train
        bonus = min(base_target * Decimal("0.05"), Decimal("150")) if 0 < n_train < 7 else Decimal("0")
        training_kcal = cls._round(base_target + bonus)
        rest_kcal = cls._round(base_target - bonus * n_train / n_rest) if n_rest else cls._round(base_target)
        return {
            "training_day": {"target_calories": training_kcal,
                             **cls.calculate_macro_targets(training_kcal, weight_kg, goal)},
            "rest_day": {"target_calories": rest_kcal,
                         **cls.calculate_macro_targets(rest_kcal, weight_kg, goal)},
        }

    @classmethod
    def calculate_nutrient_gap(cls, actual, target):
        return {key: None if actual.get(key) is None else cls._round(cls._d(actual[key]) - cls._d(value)) for key, value in target.items()}

    @classmethod
    def sum_known(cls, values):
        values = list(values)
        if any(value is None for value in values):
            return None
        return cls._round(sum((cls._d(value) for value in values), Decimal("0")))

    @classmethod
    def calculate_daily_cost(cls, costs):
        values = list(costs)
        if any(cost is not None and cls._d(cost) < 0 for cost in values):
            raise ValueError("cost cannot be negative")
        return cls.sum_known(values)

    @classmethod
    def evaluate_checkin(cls, actual_calories, target_calories, actual_protein, target_protein, *, cheat=False, post_cheat=False):
        if cls._d(actual_calories) < 0 or cls._d(target_calories) <= 0 or cls._d(actual_protein) < 0 or cls._d(target_protein) < 0:
            raise ValueError("invalid check-in values")
        if cheat:
            return "cheat"
        if post_cheat:
            return "post_cheat"
        if cls._d(actual_calories) == 0:
            return "normal"
        within_calories = abs(cls._d(actual_calories) - cls._d(target_calories)) <= cls._d(target_calories) * Decimal("0.10")
        enough_protein = cls._d(actual_protein) >= cls._d(target_protein) * Decimal("0.90")
        return "compliant" if within_calories and enough_protein else "failed"

    @classmethod
    def targets(cls, sex, age, height_cm, weight_kg, goal, activity_level, n_train):
        bmr = cls.calculate_bmr(sex, age, height_cm, weight_kg)
        tdee = cls.calculate_tdee(bmr, activity_level)
        base_target = cls.calculate_calorie_target(tdee, goal)
        days = cls.calculate_day_targets(base_target, weight_kg, goal, n_train)
        training, rest = days["training_day"], days["rest_day"]
        return {"base_target": base_target,
                "training_day_target": training["target_calories"],
                "rest_day_target": rest["target_calories"],
                "protein_g": training["protein_g"], "fat_g": training["fat_g"],
                "carbs_g": {"training_day": training["carbohydrate_g"],
                            "rest_day": rest["carbohydrate_g"]},
                "n_train": n_train, "calculation_version": cls.VERSION}
