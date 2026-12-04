"""Synthetic API data for a manual Docker restart test; use seed then verify."""
import json
import os
import sys
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, text


API = "http://127.0.0.1:8000"


def post(client, path, payload):
    response = client.post(path, json=payload)
    response.raise_for_status()
    return response.json()


def seed():
    with httpx.Client(base_url=API, timeout=10) as client:
        user = post(client, "/api/v1/users", {"sex": "male", "age": 30, "height_cm": 180,
            "current_weight_kg": 80, "goal": "maintain", "activity_level": "moderate"})
        food = post(client, "/api/v1/foods", {"name": "persistence probe", "canonical_name": f"probe-{uuid4()}",
            "source": "synthetic test", "data_confidence": "estimated",
            "nutrients_per_100g": {"energy_kcal": 100, "protein_g": 10,
                "carbohydrate_g": 10, "fat_g": 2}})
        today = client.get(f"/api/v1/daily-summary/{user['id']}").json()["date"]
        price = post(client, f"/api/v1/foods/{food['id']}/prices", {"user_id": user["id"],
            "price_cny": 12, "package_weight": 600, "unit": "g", "purchase_date": today,
            "is_free": False})
        meal = post(client, "/api/v1/meals", {"user_id": user["id"], "food_id": food["id"], "grams": 100})
        assert meal["cost_cny"] == 2
        print(json.dumps({"user_id": user["id"], "food_id": food["id"],
            "price_id": price["id"], "meal_id": meal["id"], "date": today}))


def verify():
    state = json.load(sys.stdin)
    with httpx.Client(base_url=API, timeout=10) as client:
        response = client.get(f"/api/v1/users/{state['user_id']}")
        response.raise_for_status()
        assert response.json()["id"] == state["user_id"]
        summary = client.get(f"/api/v1/daily-summary/{state['user_id']}")
        summary.raise_for_status()
        if summary.json()["date"] == state["date"]:
            assert summary.json()["energy_kcal"] == 100
            assert summary.json()["cost_cny"] == 2
            assert summary.json()["purchase_spend_cny"] == 12
    engine = create_engine(os.environ["DATABASE_URL"])
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT count(*) FROM meal_logs WHERE id=:meal_id AND user_id=:user_id"), state) == 1
        assert connection.scalar(text("SELECT count(*) FROM food_prices WHERE id=:price_id AND user_id=:user_id"), state) == 1
        connection.execute(text("DELETE FROM users WHERE id=:user_id"), state)
        connection.execute(text("DELETE FROM foods WHERE id=:food_id"), state)
    engine.dispose()
    print("persisted user, food, price and meal verified after restart; synthetic data removed")


if __name__ == "__main__":
    if sys.argv[1:] == ["seed"]:
        seed()
    elif sys.argv[1:] == ["verify"]:
        verify()
    else:
        raise SystemExit("usage: persistence_probe.py seed|verify")
