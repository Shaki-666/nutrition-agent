"""Phase 3.2.1 pantry policy and committed-history integration regression."""
from datetime import datetime, timedelta
from uuid import uuid4

from test_agent import agent_client, foods, user, confirm
from test_planning import create_food, plan, preferences, combo
from app.main import app
from app.db.session import get_session
from app.models import MealLog
from app.repositories.store import Repository
from app.services.nutrition import CHINA


def record(c,uid,food,days_ago=0):
    preview=c.post('/api/v1/agent/quick-record',json=dict(user_id=uid,user_food_id=food['id'],
        amount=100,unit='g',message_id=str(uuid4()))).json()
    receipt=confirm(c,uid,preview);assert receipt.status_code==200,receipt.text
    meal_id=receipt.json()['meals'][0]['id']
    session=next(app.dependency_overrides[get_session]())
    session.get(MealLog,meal_id).consumed_at=datetime.now(CHINA)-timedelta(days=days_ago)
    session.commit()
    return meal_id


def test_pantry_priority_and_no_public_query(foods,monkeypatch):
    c=foods;uid=user(c);other=user(c)
    own=[create_food(c,uid,'鸡蛋',140,12,2,10,price=3,package=100),
        create_food(c,uid,'牛奶',60,3,5,3,price=5.5,unit='ml',package=250),
        create_food(c,uid,'鸡胸肉'),create_food(c,uid,'米饭',116,2.6,25.6,.3,price=2)]
    create_food(c,other,'外人食材',price=0)
    def forbid(*a,**k):raise AssertionError('Default strategy must not query public foods')
    monkeypatch.setattr(Repository,'search_foods',forbid)
    p=plan(c,uid,meal_type='breakfast')
    assert p['planning']['options']['strategy']=='owned' and p['items']
    assert all(i['selected']['kind']=='personal' and i['selected']['id'] in {f['id'] for f in own} for i in p['items'])
    budget=plan(c,uid,strategy='budget',budget_cny=10)
    assert budget['planning']['totals']['cost_cny']<=10
    assert c.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal']==0


def test_insufficient_prompt_and_explicit_public_permission(foods,monkeypatch):
    c=foods;uid=user(c);calls=[]
    original=Repository.search_foods
    def track(self,*a,**k):calls.append(True);return original(self,*a,**k)
    monkeypatch.setattr(Repository,'search_foods',track)
    missing=plan(c,uid)
    assert missing['planning']['status']=='needs_data' and not calls
    assert any('可用食材不足' in n for n in missing['planning']['notices'])
    allowed=plan(c,uid,strategy='allow_new')
    assert calls and allowed['items'] and all(i['selected']['kind']=='public' for i in allowed['items'])
    assert allowed['planning']['totals']['cost_cny'] is None
    assert all(i['facts']['confidence']=='verified' for i in allowed['items'])
    # Public refs must not collide with personal IDs when saving a template.
    r=c.post('/api/v1/planning/combinations/preview',json=dict(user_id=uid,message_id=str(uuid4()),
        source_action_id=allowed['action_id'],source_revision=allowed['revision'],name='不能误存',meal_type='dinner'))
    assert r.status_code==422 and '导入' in r.json()['detail']
    receipt=confirm(c,uid,allowed);assert receipt.status_code==200,receipt.text


def test_history_seven_days_owned_scope_deleted_and_unconfirmed(foods):
    c=foods;uid=user(c);other=user(c)
    older=create_food(c,uid,'更早食品',package=100)
    habit=create_food(c,uid,'习惯食品',package=100)
    outsider=create_food(c,other,'别人的习惯',package=100)
    record(c,uid,older,days_ago=8)
    record(c,other,outsider,days_ago=1)
    recent=record(c,uid,habit,days_ago=2)
    p=plan(c,uid,calorie_cap=165)
    assert {i['selected']['id'] for i in p['items']}=={habit['id']}
    # Pending previews don't add history, and deleting a real log removes its weight.
    record_preview=c.post('/api/v1/agent/quick-record',json=dict(user_id=uid,user_food_id=older['id'],
        amount=100,unit='g',message_id=str(uuid4()))).json()
    assert record_preview['state']!='COMPLETED'
    assert {i['selected']['id'] for i in plan(c,uid,calorie_cap=165)['items']}=={habit['id']}
    assert c.delete(f'/api/v1/meals/{recent}',params={'user_id':uid}).status_code==204
    assert {i['selected']['id'] for i in plan(c,uid,calorie_cap=165)['items']}=={older['id']}


def test_saved_combinations_and_another_keep_pantry(foods):
    c=foods;uid=user(c)
    first=create_food(c,uid,'普通食品',package=100);saved=create_food(c,uid,'早餐常备',package=100)
    template=combo(c,uid,saved);assert confirm(c,uid,template).status_code==200
    p=plan(c,uid,meal_type='breakfast',calorie_cap=165)
    assert {i['selected']['id'] for i in p['items']}=={saved['id']}
    options={**p['planning']['options'],'variant':1}
    r=c.post(f'/api/v1/planning/suggestions/{p["action_id"]}/regenerate',json=dict(user_id=uid,revision=p['revision'],options=options))
    assert r.status_code==200,r.text
    another=r.json()
    assert [(i['selected'],i['amount']) for i in another['items']]!=[(i['selected'],i['amount']) for i in p['items']]
    assert all(i['selected']['kind']=='personal' for i in another['items'])
    assert confirm(c,uid,p).status_code==409
    assert c.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal']==0


def test_public_selection_blocked_without_permission_and_allergy(foods):
    c=foods;uid=user(c);create_food(c,uid)
    p=plan(c,uid)
    public=c.get('/api/v1/foods/search',params={'q':'鸡蛋'}).json()[0]
    result=c.patch(f'/api/v1/agent/actions/{p["action_id"]}',json=dict(user_id=uid,revision=p['revision'],
        items=[dict(index=0,food=dict(kind='public',id=public['id']),amount=100,unit='g')]))
    assert result.status_code==422
    pref=preferences(c,uid,allergy_terms=['乳']);assert confirm(c,uid,pref).status_code==200
    allowed=plan(c,uid,strategy='allow_new')
    assert all(i['selected']['kind']=='personal' for i in allowed['items'])
    assert any('配料不完整' in s for s in allowed['planning']['excluded'])


def test_natural_dinner_question_and_strategy_schema(foods):
    c=foods;uid=user(c);create_food(c,uid)
    base=dict(user_id=uid,message_id=str(uuid4()),n_train=4,day_type='rest',
        day_date=datetime.now(CHINA).date().isoformat())
    r=c.post('/api/v1/agent/messages',json={**base,'text':'今天晚餐吃什么？'})
    assert r.status_code==200 and r.json()['planning']['options']['meal_type']=='dinner'
    r=c.post('/api/v1/agent/messages',json={**base,'message_id':str(uuid4()),'text':'允许推荐新食品，帮我安排早餐'})
    assert r.json()['planning']['options']['strategy']=='allow_new'
    for text in ['不允许推荐新食品，帮我安排早餐','不推荐新食品，帮我安排早餐','别推荐新食材，帮我安排早餐']:
        r=c.post('/api/v1/agent/messages',json={**base,'message_id':str(uuid4()),'text':text})
        assert r.json()['planning']['options']['strategy']=='owned'
    p=plan(c,uid);assert p['planning']['projected_daily_status']=='failed'
    assert c.post('/api/v1/planning/suggestions',json={**p['planning']['options'],'strategy':'arbitrary'}).status_code==422
