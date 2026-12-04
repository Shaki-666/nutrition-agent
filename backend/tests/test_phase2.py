from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo


USER = {"sex": "female", "age": 28, "height_cm": 165, "current_weight_kg": 58,
        "goal": "maintain", "activity_level": "moderate"}
TODAY = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()


def add_food(client, name, alias, portion=None):
    existing = client.get("/api/v1/foods/search", params={"q": alias}).json()
    if not existing:
        # Reuse migrated references instead of inserting a second identical food name.
        existing = client.get("/api/v1/foods/search", params={"q": name}).json()
    if existing:
        return existing[0]
    payload = {"name": name, "canonical_name": f"test-{uuid4()}",
        "source": "USDA FoodData Central", "source_license": "CC0 1.0",
        "source_reference": "https://fdc.nal.usda.gov/", "data_confidence": "verified",
        "barcode": f"69{uuid4().int % 10**11:011d}",
        "nutrients_per_100g": {"energy_kcal": 100, "protein_g": 5,
            "carbohydrate_g": 10, "fat_g": 2}, "aliases": [alias], "portions": []}
    if portion:
        payload["portions"] = [{"name": portion[0], "gram_weight": portion[1],
            "is_estimated": True, "source": "test portion"}]
    response = client.post("/api/v1/foods", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_food_search_barcode_alias_and_chinese_resolver(client):
    egg = add_food(client, "鸡蛋（水煮）", "鸡蛋", ("个", 50))
    rice = add_food(client, "米饭（熟）", "米饭")
    milk = add_food(client, "全脂牛奶", "牛奶", ("盒", 250))
    banana = add_food(client, "香蕉", "香蕉果", ("根", 118))
    barcode_food = add_food(client, "条码测试食品", f"条码-{uuid4()}")

    assert client.get("/api/v1/foods/search", params={"q": "鸡蛋"}).json()[0]["id"] == egg["id"]
    assert client.get("/api/v1/foods/search", params={"barcode": barcode_food["barcode"]}).json()[0]["id"] == barcode_food["id"]
    assert client.get("/api/v1/foods/search").status_code == 422

    cases = {"两个鸡蛋": (100, True), "200g米饭": (200, False),
             "一盒牛奶": (250, True), "一根香蕉": (118, True)}
    for text, expected in cases.items():
        result = client.post("/api/v1/foods/resolve", json={"text": text})
        assert result.status_code == 200, result.text
        assert result.json()["grams"] == expected[0]
        assert result.json()["confirmation_required"] is expected[1]
    unknown = client.post("/api/v1/foods/resolve", json={"text": "一碗米饭"}).json()
    assert unknown["food_id"] == rice["id"]
    assert unknown["grams"] is None and unknown["confirmation_required"] is True
    assert milk["source_license"] == "CC0 1.0" and banana["portions"][0]["is_estimated"]


def test_personal_food_crud_normalization_cost_and_user_isolation(client):
    user_id = client.post("/api/v1/users", json=USER).json()["id"]
    other_id = client.post("/api/v1/users", json=USER).json()["id"]
    payload = {"name": "盒装纯牛奶", "brand": "测试品牌", "barcode": "6901234567890",
        "net_content": 250, "net_content_unit": "ml", "label_basis": "per_serving",
        "serving_size": 250, "serving_unit": "ml", "label_source": "包装营养标签",
        "data_confidence": "verified", "nutrients": {"energy_kcal": 150,
            "protein_g": 8, "carbohydrate_g": 12, "fat_g": 8},
        "purchase": {"price_cny": 5.5, "purchase_date": TODAY, "is_free": False}}
    created = client.post(f"/api/v1/users/{user_id}/foods", json=payload)
    assert created.status_code == 201, created.text
    food = created.json()
    assert food["nutrients_per_100"]["energy_kcal"] == 60
    assert food["normalized_unit"] == "ml"
    assert food["latest_purchase"]["price_cny"] == 5.5
    assert client.get(f"/api/v1/users/{other_id}/foods/{food['id']}").status_code == 404
    assert client.get(f"/api/v1/users/{user_id}/foods", params={"q": "测试品牌"}).json()[0]["id"] == food["id"]

    meal = client.post("/api/v1/meals/user-foods", json={"user_id": user_id,
        "user_food_id": food["id"], "amount": 100, "unit": "ml"})
    assert meal.status_code == 201, meal.text
    assert meal.json()["energy_kcal"] == 60
    assert meal.json()["cost_cny"] == 2.2
    assert meal.json()["consumed_weight_g"] is None
    updated_meal = client.patch(f"/api/v1/meals/{meal.json()['id']}", json={
        "user_id": user_id, "amount": 125, "unit": "ml"})
    assert updated_meal.status_code == 200 and updated_meal.json()["cost_cny"] == 2.75
    assert client.patch(f"/api/v1/meals/{meal.json()['id']}", json={
        "user_id": other_id, "amount": 125, "unit": "ml"}).status_code == 404

    summary = client.get(f"/api/v1/daily-summary/{user_id}").json()
    assert summary["purchase_spend_cny"] == 5.5 and summary["cost_cny"] == 2.75

    payload.update({"name": "更新后的纯牛奶", "label_basis": "per_100ml",
                    "serving_size": None, "serving_unit": None, "purchase": None,
                    "nutrients": {"energy_kcal": 62, "protein_g": 3.2,
                                  "carbohydrate_g": 4.8, "fat_g": 3.4}})
    changed = client.put(f"/api/v1/users/{user_id}/foods/{food['id']}", json=payload)
    assert changed.status_code == 200 and changed.json()["nutrients_per_100"]["energy_kcal"] == 62
    assert client.delete(f"/api/v1/users/{user_id}/foods/{food['id']}").status_code == 204
    assert client.get(f"/api/v1/users/{user_id}/foods/{food['id']}").status_code == 404


def test_unknown_personal_food_price_remains_null(client):
    user_id = client.post("/api/v1/users", json=USER).json()["id"]
    created = client.post(f"/api/v1/users/{user_id}/foods", json={
        "name": "无价格燕麦", "net_content": 500, "net_content_unit": "g",
        "label_basis": "per_100g", "label_source": "包装营养标签",
        "data_confidence": "verified", "nutrients": {"energy_kcal": 380}}).json()
    meal = client.post("/api/v1/meals/user-foods", json={"user_id": user_id,
        "user_food_id": created["id"], "amount": 50, "unit": "g"})
    assert meal.status_code == 201 and meal.json()["cost_cny"] is None
    summary = client.get(f"/api/v1/daily-summary/{user_id}").json()
    assert summary["cost_cny"] is None and summary["purchase_spend_cny"] == 0


def test_phase25_browser_workflow_monthly_profile_and_meal_delete(client):
    user = client.post("/api/v1/users", json=USER).json()
    changed_profile = {**USER, "current_weight_kg": 57.5, "goal": "fat_loss"}
    updated = client.put(f"/api/v1/users/{user['id']}", json=changed_profile)
    assert updated.status_code == 200 and float(updated.json()["current_weight_kg"]) == 57.5
    food = add_food(client, "联调米饭", f"联调米饭-{uuid4()}")
    price = client.post(f"/api/v1/foods/{food['id']}/prices", json={
        "user_id": user["id"], "price_cny": 20, "package_weight": 1000,
        "unit": "g", "purchase_date": TODAY, "is_free": False})
    assert price.status_code == 201
    meal = client.post("/api/v1/meals", json={"user_id": user["id"],
        "food_id": food["id"], "grams": 100, "meal_type": "lunch"})
    assert meal.status_code == 201 and meal.json()["cost_cny"] == 2
    meals = client.get("/api/v1/meals", params={"user_id": user["id"], "date": TODAY})
    assert meals.status_code == 200 and meals.json()[0]["food_name"] == "联调米饭"
    summary = client.get(f"/api/v1/daily-summary/{user['id']}", params={"date": TODAY}).json()
    assert summary["energy_kcal"] == 100 and summary["cost_cny"] == 2
    changed = client.patch(f"/api/v1/meals/{meal.json()['id']}", json={
        "user_id": user["id"], "grams": 150})
    assert changed.status_code == 200 and changed.json()["cost_cny"] == 3
    summary = client.get(f"/api/v1/daily-summary/{user['id']}", params={"date": TODAY}).json()
    assert summary["energy_kcal"] == 150 and summary["cost_cny"] == 3
    month = TODAY[:7]
    monthly = client.get(f"/api/v1/monthly-summary/{user['id']}", params={"month": month})
    assert monthly.status_code == 200 and monthly.json()["energy_kcal"] == 150
    assert client.delete(f"/api/v1/meals/{meal.json()['id']}", params={"user_id": user["id"]}).status_code == 204
    assert client.get("/api/v1/meals", params={"user_id": user["id"], "date": TODAY}).json() == []


def test_personal_bearer_token(client, monkeypatch):
    monkeypatch.setenv("NUTRITION_API_TOKEN", "test-token")
    assert client.get("/health").status_code == 401
    assert client.get("/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/health", headers={"Authorization": "Bearer test-token"}).status_code == 200
