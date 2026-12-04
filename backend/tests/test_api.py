import uuid
from datetime import datetime
from zoneinfo import ZoneInfo


USER = {
    "sex": "male", "age": 30, "height_cm": 180, "current_weight_kg": 80,
    "goal": "fat_loss", "activity_level": "moderate",
}
TODAY_CHINA = datetime.now(ZoneInfo("Asia/Shanghai")).date()


def test_health_targets_and_validation(client):
    assert client.get("/health").json() == {"service": "ok", "database": "ok"}
    target = client.post("/api/v1/nutrition/targets", json={**USER, "n_train": 3})
    assert target.status_code == 200
    result = target.json()
    assert set(result) == {"base_target", "training_day_target", "rest_day_target", "protein_g", "fat_g", "carbs_g", "n_train", "calculation_version"}
    assert result["base_target"] == 2459
    assert result["training_day_target"] > result["rest_day_target"]
    assert result["carbs_g"]["training_day"] > result["carbs_g"]["rest_day"]
    assert result["n_train"] == 3
    assert result["calculation_version"] == "v1"
    assert client.post("/api/v1/nutrition/targets", json={**USER, "n_train": 3}).json() == result
    assert client.post("/api/v1/nutrition/targets", json=USER).status_code == 422
    for n_train in (0, 7):
        no_cycle = client.post("/api/v1/nutrition/targets", json={**USER, "n_train": n_train}).json()
        assert no_cycle["training_day_target"] == no_cycle["rest_day_target"] == 2459
        assert no_cycle["carbs_g"]["training_day"] == no_cycle["carbs_g"]["rest_day"]
    for n_train in (-1, 8, 3.5, True, "3"):
        assert client.post("/api/v1/nutrition/targets", json={**USER, "n_train": n_train}).status_code == 422
    too_low = client.post("/api/v1/nutrition/targets", json={**USER, "current_weight_kg": 120, "activity_level": "sedentary", "n_train": 6})
    assert too_low.status_code == 422
    assert "protein and fat" in too_low.json()["detail"]
    assert client.post("/api/v1/nutrition/targets", json={**USER, "n_train": 3, "current_weight_kg": -1}).status_code == 422
    assert client.post("/api/v1/nutrition/targets", json={**USER, "n_train": 3, "goal": "bulk"}).status_code == 422
    assert client.post("/api/v1/nutrition/targets", json={"age": 30}).status_code == 422
    assert client.post("/api/v1/meals", json={"user_id": 1, "food_id": 1, "grams": 0.001}).status_code == 422


def test_user_food_meal_summary(client):
    user = client.post("/api/v1/users", json=USER)
    assert user.status_code == 201
    user_id = user.json()["id"]
    second_user_id = client.post("/api/v1/users", json=USER).json()["id"]
    assert client.get(f"/api/v1/users/{user_id}").json()["goal"] == "fat_loss"
    food = client.post("/api/v1/foods", json={
        "name": "测试米饭", "canonical_name": f"rice-{uuid.uuid4()}",
        "source": "test fixture", "data_confidence": "estimated",
        "nutrients_per_100g": {"energy_kcal": 116, "protein_g": 2.6,
                                "carbohydrate_g": 25.9, "fat_g": 0.3},
    })
    assert food.status_code == 201
    assert food.json()["nutrients_per_100g"]["fiber_g"] is None
    assert "fiber_g" not in food.json()["nutrient_provenance"]
    assert food.json()["nutrient_provenance"]["energy_kcal"]["source"] == "test fixture"
    price = client.post(f"/api/v1/foods/{food.json()['id']}/prices", json={
        "user_id": user_id, "price_cny": 20, "package_weight": 1, "unit": "kg",
        "purchase_date": TODAY_CHINA.isoformat(), "is_free": False,
    })
    assert price.status_code == 201
    assert price.json()["price_per_100g"] == 2
    meal = client.post("/api/v1/meals", json={"user_id": user_id, "food_id": food.json()["id"], "grams": 150})
    assert meal.status_code == 201
    assert meal.json()["energy_kcal"] == 174
    assert meal.json()["protein_g"] == 3.9
    assert meal.json()["cost_cny"] == 3
    meal_id = meal.json()["id"]
    assert client.patch(f"/api/v1/meals/{meal_id}", json={"user_id": second_user_id, "grams": 200}).status_code == 404
    updated = client.patch(f"/api/v1/meals/{meal_id}", json={"user_id": user_id, "grams": 200})
    assert updated.status_code == 200
    assert updated.json()["energy_kcal"] == 232
    assert updated.json()["cost_cny"] == 4
    summary = client.get(f"/api/v1/daily-summary/{user_id}")
    assert summary.status_code == 200
    assert summary.json()["energy_kcal"] == 232
    assert summary.json()["cost_cny"] == 4
    assert summary.json()["purchase_spend_cny"] == 20
    assert summary.json()["incomplete_fields"] == []
    assert "targets" not in summary.json()
    assert "gaps" not in summary.json()
    second_meal = client.post("/api/v1/meals", json={"user_id": second_user_id, "food_id": food.json()["id"], "grams": 100})
    assert second_meal.status_code == 201
    assert second_meal.json()["cost_cny"] is None
    second_summary = client.get(f"/api/v1/daily-summary/{second_user_id}").json()
    assert second_summary["energy_kcal"] == 116
    assert second_summary["cost_cny"] is None
    assert second_summary["purchase_spend_cny"] == 0
    assert second_summary["incomplete_fields"] == ["cost_cny"]
    assert client.post("/api/v1/meals", json={"user_id": user_id, "food_id": 999999, "grams": 100}).status_code == 404
    assert client.get("/api/v1/users/999999").status_code == 404


def test_unknown_nutrients_and_explicit_free(client):
    user_id = client.post("/api/v1/users", json=USER).json()["id"]
    food = client.post("/api/v1/foods", json={
        "name": "部分数据食品", "canonical_name": f"partial-{uuid.uuid4()}",
        "source": "estimated test data", "data_confidence": "estimated",
        "nutrients_per_100g": {"energy_kcal": 100, "fat_g": 0},
        "nutrient_provenance": {"energy_kcal": {"source": "label photo", "confidence": "verified"}},
    })
    assert food.status_code == 201
    food_id = food.json()["id"]
    assert food.json()["nutrients_per_100g"]["protein_g"] is None
    assert "protein_g" not in food.json()["nutrient_provenance"]
    assert food.json()["nutrient_provenance"]["energy_kcal"] == {"source": "label photo", "confidence": "verified"}
    assert food.json()["nutrient_provenance"]["fat_g"]["confidence"] == "estimated"
    assert client.post(f"/api/v1/foods/{food_id}/prices", json={
        "user_id": user_id, "price_cny": 0, "package_weight": 100, "unit": "g",
        "purchase_date": TODAY_CHINA.isoformat(), "is_free": False,
    }).status_code == 422
    assert client.post(f"/api/v1/foods/{food_id}/prices", json={
        "user_id": user_id, "price_cny": 0, "package_weight": 100, "unit": "g",
        "purchase_date": TODAY_CHINA.isoformat(), "is_free": True,
    }).status_code == 201
    meal = client.post("/api/v1/meals", json={"user_id": user_id, "food_id": food_id, "grams": 100})
    assert meal.status_code == 201
    assert meal.json()["protein_g"] is None
    assert meal.json()["fat_g"] == 0
    assert meal.json()["cost_cny"] == 0
    summary = client.get(f"/api/v1/daily-summary/{user_id}").json()
    assert summary["energy_kcal"] == 100
    assert summary["protein_g"] is None
    assert "gaps" not in summary
    assert summary["fat_g"] == 0
    assert summary["incomplete_fields"] == ["protein_g", "carbohydrate_g"]
    assert client.post("/api/v1/foods", json={
        "name": "invalid provenance", "canonical_name": f"invalid-{uuid.uuid4()}",
        "source": "estimate", "data_confidence": "estimated",
        "nutrients_per_100g": {"energy_kcal": 50},
        "nutrient_provenance": {"protein_g": {"source": "fabricated", "confidence": "verified"}},
    }).status_code == 422
