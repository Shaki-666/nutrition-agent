import pytest
from pydantic import ValidationError

from app.schemas.agent import IntentPlan, NavigationIntent
from app.services.llm import FakeProvider
from app.services import nutrition
from datetime import datetime
import app.api.agent as routes
from test_agent import agent_client, foods, user, personal, ask, confirm


@pytest.mark.parametrize("text,intent,target",[
    ("今天早餐吃了两个鸡蛋和一盒牛奶。","create",None),
    ("今天午饭吃了200g米饭和两个鸡蛋。","create",None),
    ("刚才那盒牛奶改成125ml。","update",None),
    ("删除刚刚记录的香蕉。","delete",None),
    ("我要添加一款新的蛋白粉。","navigate","pantry_new"),
    ("我要新增一个食品","navigate","pantry_new"),
    ("把我的牛奶价格改成6元。","navigate","pantry_edit"),
    ("我要更新体重。","navigate","profile"),
    ("把我的身高修改成175cm。","navigate","profile"),
    ("我每周训练四天。","navigate","settings"),
    ("查看我的训练日和休息日热量。","targets",None),
    ("今天的饮食花销是多少？","summary",None),
    ("查看最近七天的营养趋势。","trend",None),
    ("我想修改","navigate","choose"),
])
def test_fake_intent_mapping(text,intent,target):
    plan=FakeProvider().interpret(text)
    assert plan.intent==intent
    if target: assert plan.navigation.target==target
    if "午饭" in text: assert plan.meal_type=="lunch" and plan.foods[0].text=="200g米饭"
    if "早餐" in text: assert plan.meal_type=="breakfast" and plan.foods[0].query=="鸡蛋"
    if "香蕉" in text: assert plan.foods[0].query=="香蕉"


def test_navigation_is_scoped_durable_and_does_not_save_business_data(foods):
    uid,other=user(foods),user(foods)
    own=personal(foods,uid);personal(foods,other)
    p=ask(foods,uid,"把我的牛奶价格改成6元")
    assert p["state"]=="READY_TO_NAVIGATE" and p["operation"]=="navigate"
    assert len(p["navigation"])==1 and p["navigation"][0]["food_id"]==own["id"]
    assert p["navigation"][0]["price_cny"]==6
    assert foods.get(f'/api/v1/agent/actions/{p["action_id"]}',params={"user_id":other}).status_code==404
    first=confirm(foods,uid,p);second=confirm(foods,uid,p)
    assert first.status_code==200 and first.json()==second.json()
    assert foods.get(f'/api/v1/daily-summary/{uid}').json()["purchase_spend_cny"]==4
    assert foods.get('/api/v1/meals',params={"user_id":uid,"date":datetime.now(nutrition.CHINA).date().isoformat()}).json()==[]
    new=ask(foods,uid,"我要新增一个食品")
    assert new["navigation"][0]["food_name"] is None
    assert foods.post(f'/api/v1/agent/actions/{new["action_id"]}/cancel',json={"user_id":uid}).json()["state"]=="CANCELLED"
    assert confirm(foods,uid,new).status_code==409


def test_profile_training_navigation_requires_user_save_and_explicit_numbers(foods,monkeypatch):
    uid=user(foods)
    p=ask(foods,uid,"我每周训练四天")
    assert p["navigation"][0]["n_train"]==4
    assert confirm(foods,uid,p).status_code==200
    body=foods.get(f'/api/v1/users/{uid}').json()
    assert "n_train" not in body
    profile=ask(foods,uid,"把我的身高修改成180cm")
    assert profile["navigation"][0]["height_cm"]==180
    assert confirm(foods,uid,profile).status_code==200
    assert float(foods.get(f'/api/v1/users/{uid}').json()["height_cm"])==175
    class InventedPrefill(FakeProvider):
        def interpret(self,text):return IntentPlan(intent="navigate",navigation={"target":"profile","height_cm":199})
    monkeypatch.setattr(routes,"get_llm_provider",lambda:InventedPrefill())
    p=ask(foods,uid,"我要更新身高")
    assert p["navigation"][0]["height_cm"] is None
    ambiguous=FakeProvider().interpret("我想修改")
    assert ambiguous.navigation.target=="choose"


@pytest.mark.parametrize("payload",[
    {"target":"https://example.com"},{"target":"../../database"},
    {"target":"profile","user_id":3},{"target":"pantry_edit","food_id":999},
    {"target":"profile","price_cny":6},{"target":"settings","n_train":8},
    {"target":"profile","height_cm":-1},{"target":"pantry_new","energy_kcal":999},
])
def test_navigation_schema_rejects_arbitrary_routes_and_parameters(payload):
    with pytest.raises(ValidationError):NavigationIntent.model_validate(payload)


def test_comparison_and_seven_day_results_are_real(foods):
    uid=user(foods);milk=personal(foods,uid)
    foods.post('/api/v1/meals/user-foods',json={"user_id":uid,"user_food_id":milk["id"],"amount":250,"unit":"ml"}).raise_for_status()
    p=ask(foods,uid,"刚才牛奶改成125ml")
    item=p["items"][0]
    assert item["before"]["amount"]==250 and item["before"]["cost_cny"]==4
    assert item["amount"]==125 and item["facts"]["cost_cny"]==2
    confirm(foods,uid,p).raise_for_status()
    trend=ask(foods,uid,"查看最近七天的营养趋势")
    assert len(trend["trend"])==7
    assert trend["trend"][-1]["energy_kcal"]==75
    assert trend["trend"][-1]["cost_cny"]==2
    goals=ask(foods,uid,"查看我的训练日和休息日热量")
    assert goals["targets"]["n_train"]==3
    assert goals["targets"]["training_day_target"]!=goals["targets"]["rest_day_target"]


def test_unknown_food_offers_named_form_without_facts(foods):
    uid=user(foods)
    p=ask(foods,uid,"吃了两个XX品牌不存在食品")
    assert p["navigation"][0]["target"]=="pantry_new"
    assert p["navigation"][0]["food_name"]==p["items"][0]["query"]
    assert p["items"][0]["facts"] is None
    assert confirm(foods,uid,p).status_code==422


@pytest.mark.parametrize("text,capture",[("我要添加这个食品","all"),("帮我扫描牛奶条形码","barcode"),("识别这张营养成分表","nutrition"),("保存这个食品的配料表","ingredients")])
def test_capture_menu_is_fixed_navigation(foods,text,capture):
    uid=user(foods);p=ask(foods,uid,text)
    assert p['operation']=='navigate',p
    assert p['navigation'][0]['target']=='pantry_new' and p['navigation'][0]['capture']==capture
    assert foods.get(f'/api/v1/users/{uid}/foods').json()==[]


def test_capture_schema_rejects_remote_or_nonfood_navigation():
    for payload in ({'target':'profile','capture':'nutrition'},{'target':'pantry_new','capture':'https://example.com'}):
        with pytest.raises(ValidationError):NavigationIntent.model_validate(payload)
