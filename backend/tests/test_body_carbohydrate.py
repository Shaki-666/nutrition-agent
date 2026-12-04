from datetime import datetime, timedelta
from uuid import uuid4

import pytest
import app.api.agent as agent_routes
from app.services.llm import FakeProvider
from app.services.nutrition import CHINA
from test_planning_concurrency import concurrent_client, race


@pytest.fixture
def local_client(client, monkeypatch):
    monkeypatch.setenv('NUTRITION_API_TOKEN', 'synthetic-test-token-not-a-personal-secret')
    client.headers['Authorization'] = 'Bearer synthetic-test-token-not-a-personal-secret'
    monkeypatch.setattr(agent_routes, 'get_llm_provider', lambda: FakeProvider())
    return client


def new_user(client):
    response = client.post('/api/v1/users', json=dict(sex='male', age=30, height_cm=175,
        current_weight_kg=70, goal='fat_loss', activity_level='moderate'))
    assert response.status_code == 201, response.text
    return response.json()['id']


def target(client, uid):
    response = client.get(f'/api/v1/users/{uid}/nutrition-targets', params={'n_train': 3})
    assert response.status_code == 200, response.text
    return response.json()


def ask(client, uid, text, context=None):
    today = datetime.now(CHINA).date().isoformat()
    response = client.post('/api/v1/agent/messages', json=dict(user_id=uid, text=text,
        n_train=3, day_type='training', day_date=today, message_id=str(uuid4()), context_action_id=context))
    assert response.status_code == 200, response.text
    return response.json()


def configure(client, uid, preview, scope='daily', quantity=20, accept=True, **extra):
    return client.post(f'/api/v1/agent/actions/{preview["action_id"]}/carbohydrate', json=dict(
        user_id=uid, revision=preview['revision'], message_id=str(uuid4()), scope=scope,
        quantity_g=quantity, accept_extra_calories=accept, **extra))


def confirm(client, uid, preview):
    return client.post(f'/api/v1/agent/actions/{preview["action_id"]}/confirm', json=dict(
        user_id=uid, revision=preview['revision'], accept_estimated=True))


def test_body_history_versions_scope_and_profile_sync(local_client):
    c = local_client; uid = new_user(c); other = new_user(c)
    base = f'/api/v1/users/{uid}/body-records'; today = datetime.now(CHINA).date()
    original = target(c, uid)
    assert c.get(base).json() == []
    data = dict(record_date=today.isoformat(), weight_kg=71.25)
    r = c.post(base, json=data); assert r.status_code == 201, r.text
    row = r.json()['record']; assert row['body_fat_percentage'] is None
    assert not r.json()['profile_updated'] and target(c, uid) == original
    assert c.post(base, json=data).status_code == 409
    assert c.put(base+'/'+str(row['id']), json={**data, 'weight_kg': 72, 'version': '0'*64}).status_code == 409
    assert c.delete(f'/api/v1/users/{other}/body-records/{row["id"]}', params={'version': row['version']}).status_code == 404
    r = c.put(base+'/'+str(row['id']), json={**data, 'weight_kg': 72, 'body_fat_percentage': 0,
        'version': row['version'], 'update_profile': True})
    assert r.status_code == 200, r.text
    saved = r.json()['record']; assert saved['body_fat_percentage'] == 0 and saved['version'] != row['version']
    assert c.get(f'/api/v1/users/{uid}').json()['current_weight_kg'] == '72.00'
    assert target(c, uid)['training_day_target'] != original['training_day_target']
    assert c.delete(base+'/'+str(saved['id']), params={'version': row['version']}).status_code == 409
    assert c.delete(base+'/'+str(saved['id']), params={'version': saved['version']}).status_code == 204
    assert c.get(base).json() == []
    assert c.get(f'/api/v1/users/{uid}').json()['current_weight_kg'] == '72.00'
    assert c.post(base, json={**data, 'record_date': (today+timedelta(days=1)).isoformat()}).status_code == 422
    assert c.post(base, json={**data, 'record_date': (today-timedelta(days=1)).isoformat(), 'update_profile': True}).status_code == 422
    for invalid in (0, -1, 501, 'nan'):
        assert c.post(base, json={**data, 'weight_kg': invalid}).status_code == 422
    c.headers.clear(); assert c.get(base).status_code == 401


def test_carbohydrate_asks_then_previews_then_confirms_once(local_client):
    c = local_client; uid = new_user(c); original = target(c, uid)
    p = ask(c, uid, '我最近对碳水的渴望比较大，帮我调整一下拉高一下碳水')
    assert p['state'] == 'NEEDS_CARBOHYDRATE_DETAILS' and p['carbohydrate']['scope'] == 'choose'
    assert confirm(c, uid, p).status_code == 422
    r = configure(c, uid, p, accept=False); assert r.status_code == 200, r.text
    p = r.json(); assert p['state'] == 'NEEDS_CARBOHYDRATE_DETAILS'
    assert target(c, uid) == original and confirm(c, uid, p).status_code == 422
    r = configure(c, uid, p); assert r.status_code == 200, r.text
    p = r.json(); assert p['state'] == 'READY_TO_COMMIT'
    after = p['carbohydrate']['after']; assert after['extra_energy_kcal'] == 80
    assert after['protein_g'] == original['protein_g'] and after['fat_g'] == original['fat_g']
    for kind in ('training_day', 'rest_day'):
        assert after[kind+'_target'] == pytest.approx(original[kind+'_target']+80)
        assert after['carbs_g'][kind] == pytest.approx(original['carbs_g'][kind]+20)
    receipt = confirm(c, uid, p); assert receipt.status_code == 200, receipt.text
    assert confirm(c, uid, p).json() == receipt.json()
    assert target(c, uid)['extra_carbohydrate_g'] == 20
    assert c.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal'] == 0
    reset = ask(c, uid, '恢复默认碳水目标'); assert reset['state'] == 'READY_TO_COMMIT'
    assert confirm(c, uid, reset).status_code == 200
    assert target(c, uid) == original


def test_carbohydrate_cancel_stale_profile_and_cross_scope(local_client):
    c = local_client; uid = new_user(c); other = new_user(c)
    p = ask(c, uid, '调整每日碳水目标')
    assert configure(c, other, p).status_code == 404
    r = configure(c, uid, p); assert r.status_code == 200, r.text
    p = r.json()
    denied = ask(c, uid, '不要增加热量', context=p['action_id'])
    assert denied['state'] == 'NEEDS_CARBOHYDRATE_DETAILS'
    assert not denied['carbohydrate']['accept_extra_calories']
    assert c.post(f'/api/v1/agent/actions/{p["action_id"]}/cancel', json={'user_id':uid}).status_code == 200
    assert target(c, uid)['extra_carbohydrate_g'] == 0
    p = configure(c, uid, ask(c, uid, '调整每日碳水目标')).json()
    body = c.get(f'/api/v1/users/{uid}').json(); body.pop('id'); body['current_weight_kg']=73
    assert c.put(f'/api/v1/users/{uid}', json=body).status_code == 200
    assert confirm(c, uid, p).status_code == 409
    assert target(c, uid)['extra_carbohydrate_g'] == 0


def test_meal_carbohydrate_constraint_uses_real_food_not_daily_override(local_client):
    c = local_client; uid = new_user(c)
    r = c.post(f'/api/v1/users/{uid}/foods', json=dict(name='合成配餐米饭', ingredients='米、水',
        net_content=200, net_content_unit='g', label_basis='per_100g', label_source='synthetic test label',
        data_confidence='verified', nutrients=dict(energy_kcal=130, protein_g=2, carbohydrate_g=28, fat_g=0.3)))
    assert r.status_code == 201, r.text
    original = target(c, uid)
    p = ask(c, uid, '帮我拉高碳水，晚餐600kcal以内')
    r = configure(c, uid, p, scope='meal', quantity=100); assert r.status_code == 200, r.text
    p = r.json(); assert p['planning']['totals']['carbohydrate_g'] >= 100
    assert p['planning']['totals']['energy_kcal'] <= 600
    assert p['planning']['totals']['cost_cny'] is None
    assert target(c, uid) == original
    endpoint=f'/api/v1/agent/actions/{p["action_id"]}'
    low=c.patch(endpoint,json=dict(user_id=uid,revision=p['revision'],items=[dict(index=0,amount=100,unit='g')]))
    assert low.status_code==200,low.text
    p=low.json();assert p['planning']['status']=='limits_exceeded'
    assert confirm(c,uid,p).status_code==422
    restored=c.patch(endpoint,json=dict(user_id=uid,revision=p['revision'],items=[dict(index=0,amount=400,unit='g')]))
    assert restored.status_code==200,restored.text
    p=restored.json()
    r = confirm(c, uid, p); assert r.status_code == 200, r.text
    daily = c.get(f'/api/v1/daily-summary/{uid}').json()
    assert daily['carbohydrate_g'] >= 100 and daily['cost_cny'] is None and daily['purchase_spend_cny'] == 0


def test_food_weight_not_misread_and_configure_replay(local_client):
    c=local_client;uid=new_user(c)
    p=ask(c,uid,'每天增加50g米饭，帮我提高碳水')
    assert p['carbohydrate']['quantity_g'] is None
    p=ask(c,uid,'每天增加20g碳水',context=p['action_id'])
    assert p['carbohydrate']['quantity_g']==20
    data=dict(user_id=uid,revision=p['revision'],message_id=str(uuid4()),scope='daily',quantity_g=25,accept_extra_calories=True)
    endpoint=f'/api/v1/agent/actions/{p["action_id"]}/carbohydrate'
    r=c.post(endpoint,json=data);assert r.status_code==200,r.text
    assert c.post(endpoint,json=data).json()==r.json()
    assert c.post(endpoint,json={**data,'quantity_g':30}).status_code==409
    assert target(c,uid)['extra_carbohydrate_g']==0


def test_parallel_body_date_and_carbohydrate_confirmation(concurrent_client,monkeypatch):
    c=concurrent_client;monkeypatch.setattr(agent_routes,'get_llm_provider',lambda:FakeProvider())
    uid=new_user(c);data=dict(record_date=datetime.now(CHINA).date().isoformat(),weight_kg=71)
    endpoint=f'/api/v1/users/{uid}/body-records'
    responses=race(lambda:c.post(endpoint,json=data))
    assert sorted(r.status_code for r in responses)==[201,409]
    assert len(c.get(endpoint).json())==1
    p=configure(c,uid,ask(c,uid,'帮我调整每日碳水目标')).json()
    responses=race(lambda:confirm(c,uid,p))
    assert [r.status_code for r in responses]==[200,200]
    assert responses[0].json()==responses[1].json()
    assert target(c,uid)['extra_carbohydrate_g']==20
    assert c.get('/api/v1/planning/preferences',params={'user_id':uid}).json()['revision']==1
