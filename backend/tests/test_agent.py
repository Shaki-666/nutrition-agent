from datetime import datetime, timedelta, timezone
import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

import app.api.agent as routes
from app.db.session import get_session
from app.main import app
from app.models import AgentAction
from app.schemas.agent import IntentPlan
from app.services import nutrition
from app.services.llm import DeepSeekProvider, FakeProvider, ProviderError


@pytest.fixture
def agent_client(client, monkeypatch):
    monkeypatch.setenv("NUTRITION_API_TOKEN", "synthetic-test-token-not-a-personal-secret")
    client.headers["Authorization"] = "Bearer synthetic-test-token-not-a-personal-secret"
    monkeypatch.setattr(routes, "get_llm_provider", lambda: FakeProvider())
    return client


def user(client):
    r = client.post("/api/v1/users", json={"sex": "male", "age": 30, "height_cm": 175,
        "current_weight_kg": 70, "goal": "maintain", "activity_level": "moderate"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def personal(client, uid, name="牛奶", protein=3, price=4):
    payload = {"name": name, "net_content": 250, "net_content_unit": "ml",
        "label_basis": "per_100ml", "label_source": "synthetic fixture label", "data_confidence": "verified",
        "nutrients": {"energy_kcal": 60, "protein_g": protein, "carbohydrate_g": 5, "fat_g": 3}}
    if price is not None:
        payload["purchase"] = {"price_cny": price, "is_free": price == 0,
            "purchase_date": datetime.now(nutrition.CHINA).date().isoformat()}
    r = client.post(f"/api/v1/users/{uid}/foods", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def ask(client, uid, text, message_id=None):
    r = client.post("/api/v1/agent/messages", json={"user_id": uid, "text": text,
        "n_train": 3, "message_id": str(message_id or uuid4())})
    assert r.status_code == 200, r.text
    return r.json()


def confirm(client, uid, preview, accept=True):
    return client.post(f'/api/v1/agent/actions/{preview["action_id"]}/confirm', json={
        "user_id": uid, "revision": preview["revision"], "accept_estimated": accept})


def choose(client, uid, preview, index=0, *, kind="public", food_id=None, amount=None, unit="g"):
    item = preview["items"][index]
    if food_id is None:
        option = next(f for f in item["candidates"] if f["kind"] == kind)
        food_id = option["id"]
    edit = {"index": index, "food": {"kind": kind, "id": food_id}}
    if amount is not None:
        edit.update(amount=amount, unit=unit)
    r = client.patch(f'/api/v1/agent/actions/{preview["action_id"]}', json={
        "user_id": uid, "revision": preview["revision"], "items": [edit]})
    assert r.status_code == 200, r.text
    return r.json()


def prepare(client, uid, text):
    preview = ask(client, uid, text)
    for item in preview["items"]:
        if item["selected"] is None and item["candidates"]:
            preview = choose(client, uid, preview, item["index"])
    return preview


@pytest.fixture
def foods(agent_client):
    # SQLite quick runs have no migration seed; real PostgreSQL retains the existing four foods.
    for name, portion, grams in (("鸡蛋", "个", 50), ("米饭", "碗", 200), ("香蕉", "根", 100), ("牛奶", "盒", 250)):
        found = agent_client.get("/api/v1/foods/search", params={"q": name}).json()
        if not found:
            r = agent_client.post("/api/v1/foods", json={"name": name, "canonical_name": name,
                "source": "synthetic fixture", "source_license": "CC0 1.0", "data_confidence": "verified",
                "nutrients_per_100g": {"energy_kcal": 140, "protein_g": 12, "carbohydrate_g": 2, "fat_g": 10},
                "portions": [{"name": portion, "gram_weight": grams, "is_estimated": True, "source": "fixture portion"}]})
            assert r.status_code == 201, r.text
    return agent_client


def test_single_food_preview_confirmation_idempotency(foods):
    uid = user(foods)
    message_id = uuid4()
    preview = ask(foods, uid, "吃了两个鸡蛋", message_id)
    assert preview["state"] == "NEEDS_PORTION_CONFIRMATION"
    assert preview["items"][0]["amount"] == 100
    assert foods.get(f"/api/v1/daily-summary/{uid}").json()["energy_kcal"] == 0
    assert confirm(foods, uid, preview, accept=False).status_code == 422
    result = confirm(foods, uid, preview).json()
    assert result["state"] == "COMPLETED" and len(result["meals"]) == 1
    assert confirm(foods, uid, preview).json() == result
    assert ask(foods, uid, "吃了两个鸡蛋", message_id) == result


def test_multi_foods_package_volume_update_and_delete(foods):
    uid = user(foods)
    milk = personal(foods, uid)
    preview = prepare(foods, uid, "两个鸡蛋、一盒牛奶和一根香蕉")
    # Public and personal milk both match: no automatic brand/label choice.
    assert len(preview["items"]) == 3
    preview = choose(foods, uid, preview, 1, kind="personal", food_id=milk["id"])
    assert preview["items"][1]["amount"] == 250 and preview["items"][1]["unit"] == "ml"
    result = confirm(foods, uid, preview)
    assert result.status_code == 200, result.text
    assert len(result.json()["meals"]) == 3
    edit = ask(foods, uid, "刚才牛奶改成125ml")
    assert edit["operation"] == "update" and edit["items"][0]["amount"] == 125
    assert edit["items"][0]["facts"]["cost_cny"] == 2
    updated = confirm(foods, uid, edit).json()
    assert next(m for m in updated["meals"] if m["user_food_id"] == milk["id"])["amount"] == 125
    half = ask(foods, uid, "刚才牛奶不是一盒，是半盒")
    assert half["items"][0]["amount"] == 125 and half["items"][0]["confirmation_required"]
    assert confirm(foods, uid, half).status_code == 200
    delete = ask(foods, uid, "删除刚才的香蕉")
    assert delete["operation"] == "delete"
    assert len(confirm(foods, uid, delete).json()["meals"]) == 2


def test_explicit_weight_and_unknown_portion(foods):
    uid = user(foods)
    explicit = prepare(foods, uid, "吃了200g米饭")
    assert explicit["state"] == "READY_TO_COMMIT" and explicit["items"][0]["amount"] == 200
    assert confirm(foods, uid, explicit, accept=False).status_code == 200
    vague = prepare(foods, uid, "吃了一碗米饭")
    assert vague["state"] == "NEEDS_PORTION_CONFIRMATION"
    assert confirm(foods, uid, vague, accept=False).status_code == 422
    edited = choose(foods, uid, vague, amount=180)
    assert edited["state"] == "READY_TO_COMMIT" and not edited["items"][0]["estimated"]
    assert confirm(foods, uid, edited, accept=False).status_code == 200


def test_not_found_and_no_hallucination(foods):
    uid = user(foods)
    p = ask(foods, uid, "吃了两个XX品牌不存在食品")
    assert p["state"] == "NEEDS_FOOD_CONFIRMATION"
    assert p["items"][0]["facts"] is None
    assert p["items"][0]["amount"] is None
    assert confirm(foods, uid, p).status_code == 422
    assert foods.post(f'/api/v1/agent/actions/{p["action_id"]}/cancel', json={"user_id": uid}).json()["state"] == "CANCELLED"
    assert confirm(foods, uid, p).status_code == 409


def test_unknown_and_zero_nutrients_and_price(foods):
    uid = user(foods)
    unknown = personal(foods, uid, name="未知饮料", protein=None, price=None)
    p = ask(foods, uid, "喝了125ml未知饮料")
    assert p["items"][0]["facts"]["protein_g"] is None
    assert p["items"][0]["facts"]["cost_cny"] is None
    assert confirm(foods, uid, p).status_code == 200
    answer = ask(foods, uid, "今天吃了多少蛋白质？")
    assert "蛋白质 未知" in answer["reply"] and "0g" not in answer["reply"]
    assert answer["summary"]["protein_g"] is None
    assert answer["targets"]["training_day_target"] != answer["targets"]["rest_day_target"]
    zero = personal(foods, uid, name="免费零蛋白饮料", protein=0, price=0)
    p = ask(foods, uid, "喝了100ml免费零蛋白饮料")
    assert p["items"][0]["facts"]["protein_g"] == 0 and p["items"][0]["facts"]["cost_cny"] == 0


def test_token_and_cross_user_permissions(foods):
    uid, other = user(foods), user(foods)
    other_food = personal(foods, other)
    p = prepare(foods, uid, "吃了两个鸡蛋")
    r = foods.patch(f'/api/v1/agent/actions/{p["action_id"]}', json={"user_id": uid,
        "revision": p["revision"], "items": [{"index": 0, "food": {"kind": "personal", "id": other_food["id"]}}]})
    assert r.status_code == 404
    assert confirm(foods, other, p).status_code == 404
    foods.headers["Authorization"] = "Bearer wrong"
    assert confirm(foods, uid, p).status_code == 401
    foods.headers.pop("Authorization")
    assert foods.get(f'/api/v1/agent/actions/{p["action_id"]}', params={"user_id": uid}).status_code == 401


def test_no_token_configuration_is_not_an_authorized_agent(agent_client, monkeypatch):
    monkeypatch.delenv("NUTRITION_API_TOKEN")
    assert agent_client.post("/api/v1/agent/messages", json={"user_id": 1,
        "text": "吃了两个鸡蛋", "n_train": 3, "message_id": str(uuid4())}).status_code == 503


def test_stale_revision_record_expiry_and_price(foods):
    uid = user(foods)
    milk = personal(foods, uid)
    p = ask(foods, uid, "喝了125ml牛奶")
    p = choose(foods, uid, p, kind="personal", food_id=milk["id"])
    changed = foods.patch(f'/api/v1/agent/actions/{p["action_id"]}', json={"user_id": uid,
        "revision": p["revision"], "items": [{"index": 0, "amount": 100, "unit": "ml"}]}).json()
    assert confirm(foods, uid, p).status_code == 409
    foods.post(f'/api/v1/users/{uid}/foods/{milk["id"]}/purchases', json={"price_cny": 8,
        "is_free": False, "purchase_date": datetime.now(nutrition.CHINA).date().isoformat()})
    assert confirm(foods, uid, changed).status_code == 409
    p = prepare(foods, uid, "吃了两个鸡蛋")
    session = next(app.dependency_overrides[get_session]())
    action = session.get(AgentAction, p["action_id"])
    action.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.commit()
    assert confirm(foods, uid, p).status_code == 409


def test_batch_failure_rolls_back_and_can_retry(foods, monkeypatch):
    uid = user(foods)
    p = prepare(foods, uid, "两个鸡蛋和一根香蕉")
    original = nutrition.create_meal
    count = 0
    def fail_second(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            raise ValueError("synthetic second tool failure")
        return original(*args, **kwargs)
    monkeypatch.setattr(nutrition, "create_meal", fail_second)
    assert confirm(foods, uid, p).status_code == 422
    assert foods.get(f"/api/v1/daily-summary/{uid}").json()["energy_kcal"] == 0
    monkeypatch.setattr(nutrition, "create_meal", original)
    assert len(confirm(foods, uid, p).json()["meals"]) == 2


def test_update_stale_record_and_ml_is_not_grams(foods):
    uid = user(foods)
    p = prepare(foods, uid, "吃了两个鸡蛋")
    meal = confirm(foods, uid, p).json()["meals"][0]
    change = ask(foods, uid, "刚才鸡蛋不是两个，是三个")
    assert change["items"][0]["amount"] == 150
    foods.patch(f'/api/v1/meals/{meal["id"]}', json={"user_id": uid, "grams": 120})
    assert confirm(foods, uid, change).status_code == 409
    volume = prepare(foods, uid, "喝了125ml牛奶")
    assert volume["items"][0]["amount"] is None
    assert "不能把 ml 当成 g" in volume["items"][0]["message"]
    assert confirm(foods, uid, volume).status_code == 422


def test_delete_keeps_original_snapshot_even_after_food_archived(foods):
    uid = user(foods)
    food = personal(foods, uid)
    p = ask(foods, uid, "喝了125ml牛奶")
    p = choose(foods, uid, p, kind="personal", food_id=food["id"])
    assert confirm(foods, uid, p).status_code == 200
    foods.delete(f'/api/v1/users/{uid}/foods/{food["id"]}')
    delete = ask(foods, uid, "删除刚才的牛奶")
    assert delete["items"][0]["facts"]["cost_cny"] == 2
    assert delete["items"][0]["recorded_at"].endswith("+08:00")
    assert not confirm(foods, uid, delete).json()["meals"]


def test_selection_of_recent_record_checks_changed_candidate(foods):
    uid = user(foods)
    meals = []
    for name in ("牛奶甲", "牛奶乙"):
        food = personal(foods, uid, name=name)
        meals.append(foods.post("/api/v1/meals/user-foods", json={"user_id": uid,
            "user_food_id": food["id"], "amount": 100, "unit": "ml"}).json())
    pending = ask(foods, uid, "刚才牛奶改成125ml")
    assert pending["state"] == "NEEDS_FOOD_CONFIRMATION"
    foods.patch(f'/api/v1/meals/{meals[0]["id"]}', json={"user_id": uid, "amount": 120, "unit": "ml"})
    def select(meal):
        return foods.patch(f'/api/v1/agent/actions/{pending["action_id"]}', json={"user_id": uid,
            "revision": pending["revision"], "items": [{"index": 0, "meal_id": meal["id"]}]})
    assert select(meals[0]).status_code == 409
    selected = select(meals[1])
    assert selected.status_code == 200, selected.text
    assert selected.json()["items"][0]["amount"] == 125


def test_schema_valid_model_cannot_invent_quantity(foods, monkeypatch):
    uid = user(foods)
    class InventedQuantity(FakeProvider):
        def interpret(self, text):
            return IntentPlan(intent="create", foods=[{"query": "米饭", "text": "200g米饭"}])
    monkeypatch.setattr(routes, "get_llm_provider", lambda: InventedQuantity())
    p = ask(foods, uid, "吃了一碗米饭")
    assert p["items"][0]["amount"] is None
    assert confirm(foods, uid, p).status_code == 422


def test_remaining_and_recent_list_are_grounded(foods):
    uid = user(foods)
    p = prepare(foods, uid, "吃了200g米饭")
    confirm(foods, uid, p)
    answer = ask(foods, uid, "今天还差多少蛋白质？")
    assert f'{answer["summary"]["protein_g"]:g}g' in answer["reply"]
    assert "目标" in answer["reply"]
    energy = ask(foods, uid, "今天还差多少热量？")
    assert "按训练日" in energy["reply"] and "按休息日" in energy["reply"]
    recent = ask(foods, uid, "我今天吃了什么？")
    assert "米饭" in recent["reply"] and "200g" in recent["reply"]


def test_llm_schema_failure_and_logs_do_not_leak(foods, monkeypatch, caplog):
    uid = user(foods)
    class BadProvider(FakeProvider):
        def interpret(self, text):
            return {"intent": "create", "foods": [{"query": "鸡蛋", "text": "两个鸡蛋"}], "energy_kcal": 9999}
    monkeypatch.setattr(routes, "get_llm_provider", lambda: BadProvider())
    with caplog.at_level("INFO", logger="nutrition.agent"):
        result = ask(foods, uid, "private-message-marker 吃了两个鸡蛋")
    assert result["state"] == "FAILED" and result["action_id"] is None
    assert "request_id=" in caplog.text and "provider=fake" in caplog.text
    assert "private-message-marker" not in caplog.text and "synthetic-test-token" not in caplog.text
    with pytest.raises(ValidationError):
        IntentPlan.model_validate({"intent": "create", "foods": [], "sql": "DROP TABLE foods"})


def test_deepseek_adapter_validates_json_and_sanitizes_errors(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-deepseek-marker")
    monkeypatch.setenv("DEEPSEEK_MODEL", "configured-test-model")
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
                "intent": "create", "foods": [{"query": "鸡蛋", "text": "两个鸡蛋"}]})}}]}
    def post(url, **kwargs):
        assert url == "https://api.deepseek.com/chat/completions"
        assert kwargs["json"]["model"] == "configured-test-model"
        assert kwargs["json"]["response_format"] == {"type": "json_object"}
        return Response()
    monkeypatch.setattr("app.services.llm.httpx.post", post)
    assert DeepSeekProvider().interpret("吃了两个鸡蛋").foods[0].text == "两个鸡蛋"
    monkeypatch.setattr(Response, "json", lambda self: {"choices": [{"finish_reason": "stop",
        "message": {"content": json.dumps({"intent": "create", "foods": [{"query": "鸡蛋",
        "text": "两个鸡蛋"}], "energy_kcal": 9999})}}]})
    with pytest.raises(ProviderError) as exc:
        DeepSeekProvider().interpret("吃了两个鸡蛋")
    assert "synthetic-deepseek-marker" not in str(exc.value)
    assert "energy_kcal" not in str(exc.value)


def test_live_deepseek_optional():
    import os
    if os.getenv("RUN_DEEPSEEK_TESTS") != "1":
        pytest.skip("real DeepSeek opt-in not enabled; no network call")
    plan = DeepSeekProvider().interpret("我刚刚吃了两个鸡蛋和一盒牛奶。")
    assert plan.intent == "create" and len(plan.foods) == 2
    assert {f.query for f in plan.foods} == {"鸡蛋", "牛奶"}
