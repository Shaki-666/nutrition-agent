"""Run against migrated PostgreSQL with TEST_DATABASE_URL for live integration evidence."""
from datetime import datetime
from uuid import uuid4
import pytest
from test_agent import agent_client, user, personal, confirm, ask
from app.services.nutrition import CHINA


def create_food(client,uid,name='测试鸡胸',energy=165,protein=31,carbs=0,fat=3.6,price=6,ingredients='鸡胸肉',confidence='verified',unit='g',package=200):
    data=dict(name=name,net_content=package,net_content_unit=unit,label_basis='per_100g' if unit=='g' else 'per_100ml',
        label_source='Synthetic Phase 3.2 test fixture',data_confidence=confidence,ingredients=ingredients,
        nutrients=dict(energy_kcal=energy,protein_g=protein,carbohydrate_g=carbs,fat_g=fat))
    if price is not None:data['purchase']=dict(price_cny=price,is_free=price==0,purchase_date=datetime.now(CHINA).date().isoformat())
    result=client.post(f'/api/v1/users/{uid}/foods',json=data);assert result.status_code==201,result.text
    return result.json()


def plan(client,uid,**extra):
    data=dict(user_id=uid,message_id=str(uuid4()),n_train=4,day_type='rest',day_date=datetime.now(CHINA).date().isoformat(),meal_type='dinner',calorie_cap=600)
    data.update(extra);response=client.post('/api/v1/planning/suggestions',json=data)
    assert response.status_code==200,response.text
    return response.json()


def preferences(client,uid,**extra):
    current=client.get('/api/v1/planning/preferences',params=dict(user_id=uid)).json()
    values=current['preferences'];values.update(extra)
    response=client.post('/api/v1/planning/preferences/preview',json=dict(user_id=uid,message_id=str(uuid4()),revision=current['revision'],preferences=values))
    assert response.status_code==200,response.text
    return response.json()


def combo(client,uid,food,**extra):
    data=dict(user_id=uid,message_id=str(uuid4()),name='常用早餐',meal_type='breakfast',items=[dict(food_id=food['id'],amount=125,unit=food['normalized_unit'])]);data.update(extra)
    result=client.post('/api/v1/planning/combinations/preview',json=data);assert result.status_code==200,result.text
    return result.json()


def test_remaining_selected_and_dual_targets(agent_client):
    c=agent_client;uid=user(c)
    dual=c.get('/api/v1/planning/remaining',params=dict(user_id=uid,n_train=4)).json()
    assert len(dual['choices'])==2 and dual['day_type'] is None and dual['actual']['energy_kcal']==0
    selected=c.get('/api/v1/planning/remaining',params=dict(user_id=uid,n_train=4,day_type='rest',day_date=dual['date'])).json()
    assert len(selected['choices'])==1 and selected['choices'][0]['daily_status']=='normal'
    assert selected['choices'][0]['remaining']==selected['choices'][0]['target']
    assert '单餐' in selected['notice'] and selected['targets']['calculation_version']=='v1'
    assert c.get('/api/v1/planning/remaining',params=dict(user_id=uid,n_train=4,day_type='wrong',day_date=dual['date'])).status_code==422


def test_remaining_missing_and_excess_never_zero(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid,energy=1500,protein=None)
    q=c.post('/api/v1/agent/quick-record',json=dict(user_id=uid,user_food_id=food['id'],amount=200,unit='g',message_id=str(uuid4()))).json()
    assert confirm(c,uid,q).status_code==200
    answer=ask(c,uid,'今天还差多少蛋白质？')
    assert answer['remaining']['choices'][0]['remaining']['protein_g'] is None
    assert answer['remaining']['choices'][0]['remaining']['energy_kcal']<0
    assert answer['remaining']['choices'][0]['daily_status']=='unknown' and '未知' in answer['reply']


@pytest.mark.parametrize('goal',['fat_loss','muscle_gain','maintain'])
def test_plan_caps_actual_foods_goal_and_cancel(agent_client,goal):
    c=agent_client;uid=user(c)
    profile=c.get(f'/api/v1/users/{uid}').json();profile.pop('id');profile['goal']=goal
    assert c.put(f'/api/v1/users/{uid}',json=profile).status_code==200
    food=create_food(c,uid);create_food(c,uid,'米饭',116,2.6,25.6,.3,2,'大米')
    before=c.get(f'/api/v1/daily-summary/{uid}').json()
    preview=plan(c,uid,budget_cny=10,high_protein=True)
    assert preview['planning']['status']=='ready' and preview['items']
    assert preview['planning']['totals']['energy_kcal']<=600 and preview['planning']['totals']['cost_cny']<=10
    assert all(i['selected']['kind']=='personal' and i['facts']['confidence']=='verified' for i in preview['items'])
    assert c.get(f'/api/v1/daily-summary/{uid}').json()==before
    assert c.post(f'/api/v1/agent/actions/{preview["action_id"]}/cancel',json=dict(user_id=uid)).status_code==200
    assert confirm(c,uid,preview).status_code==409
    assert c.get(f'/api/v1/daily-summary/{uid}').json()==before


def test_plan_requires_day_not_guessed(agent_client):
    c=agent_client;uid=user(c);create_food(c,uid)
    p=plan(c,uid,day_type=None,day_date=None)
    assert p['planning']['status']=='needs_day' and not p['items']
    assert confirm(c,uid,p).status_code==422
    options=p['planning']['options'];options.update(day_type='training',day_date=p['date'])
    result=c.post(f'/api/v1/planning/suggestions/{p["action_id"]}/regenerate',json=dict(user_id=uid,revision=1,options=options))
    assert result.status_code==200 and result.json()['items']


def test_unknown_free_and_incomplete_foods(agent_client):
    c=agent_client;uid=user(c)
    create_food(c,uid,'未知价格',price=None)
    create_food(c,uid,'缺失蛋白质',protein=None,price=0)
    create_food(c,uid,'估算食品',confidence='estimated',price=0)
    unrestricted=plan(c,uid)
    assert unrestricted['planning']['totals']['cost_cny'] is None
    constrained=plan(c,uid,budget_cny=0)
    assert constrained['planning']['status']=='needs_data' and not constrained['items']
    free=create_food(c,uid,'明确免费',price=0)
    p=plan(c,uid,budget_cny=0)
    assert p['planning']['totals']['cost_cny']==0 and all(i['selected']['id']==free['id'] for i in p['items'])
    assert any('缺少' in reason for reason in p['planning']['excluded'])


def test_allergy_unknown_ingredients_and_personal_scope(agent_client):
    c=agent_client;uid=user(c);other=user(c)
    unsafe=create_food(c,uid,'牛奶',ingredients='生牛乳')
    unknown=create_food(c,uid,'配料未知',ingredients=None)
    safe=create_food(c,uid,'安全候选',ingredients='鸡胸肉')
    stranger=create_food(c,other,'其他用户食品',ingredients='鸡胸肉',price=0)
    pref=preferences(c,uid,allergy_terms=['乳']);assert confirm(c,uid,pref).status_code==200
    p=plan(c,uid)
    assert all(i['selected']['id']==safe['id'] for i in p['items'])
    assert any('配料不完整' in s for s in p['planning']['excluded'])
    r=c.patch(f'/api/v1/agent/actions/{p["action_id"]}',json=dict(user_id=uid,revision=1,items=[dict(index=0,food=dict(kind='personal',id=unsafe['id']),amount=100,unit='g')]))
    assert r.status_code==422
    r=c.patch(f'/api/v1/agent/actions/{p["action_id"]}',json=dict(user_id=uid,revision=1,items=[dict(index=0,food=dict(kind='personal',id=stranger['id']),amount=100,unit='g')]))
    assert r.status_code==404
    assert confirm(c,other,p).status_code==404


def test_edit_totals_limit_block_and_atomic_idempotent_save(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid)
    p=plan(c,uid,budget_cny=20);before=c.get(f'/api/v1/daily-summary/{uid}').json()
    edit=dict(user_id=uid,revision=p['revision'],items=[dict(index=0,amount=1000,unit='g')])
    r=c.patch(f'/api/v1/agent/actions/{p["action_id"]}',json=edit);assert r.status_code==200,r.text
    p=r.json();assert p['planning']['status']=='limits_exceeded'
    assert confirm(c,uid,p).status_code==422
    edit.update(revision=p['revision'],items=[dict(index=0,amount=100,unit='g')])
    p=c.patch(f'/api/v1/agent/actions/{p["action_id"]}',json=edit).json()
    assert p['planning']['totals']['energy_kcal']==165 and p['planning']['totals']['cost_cny']==3
    saved=confirm(c,uid,p);assert saved.status_code==200,saved.text
    assert confirm(c,uid,p).json()==saved.json()
    assert saved.json()['summary']['purchase_spend_cny']==before['purchase_spend_cny']
    assert saved.json()['summary']['energy_kcal']==165 and saved.json()['summary']['cost_cny']==3


@pytest.mark.parametrize('change',['goal','preferences','price','intake'])
def test_stale_plan_cannot_commit(agent_client,change):
    c=agent_client;uid=user(c);food=create_food(c,uid);p=plan(c,uid)
    if change=='preferences':assert confirm(c,uid,preferences(c,uid,disliked_names=['测试'])).status_code==200
    elif change=='goal':
        profile=c.get(f'/api/v1/users/{uid}').json();profile.pop('id');profile['current_weight_kg']=80
        assert c.put(f'/api/v1/users/{uid}',json=profile).status_code==200
    elif change=='price':
        r=c.post(f'/api/v1/users/{uid}/foods/{food["id"]}/purchases',json=dict(price_cny=10,is_free=False,purchase_date=p['date']))
        assert r.status_code==201,r.text
    else:
        quick=c.post('/api/v1/agent/quick-record',json=dict(user_id=uid,user_food_id=food['id'],amount=10,unit='g',message_id=str(uuid4()))).json()
        assert confirm(c,uid,quick).status_code==200
    assert confirm(c,uid,p).status_code==409


def test_preferences_confirmation_revision_and_unit_validation(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid)
    p=preferences(c,uid,frequent_food_ids=[food['id']],budget_cny=15,accept_repeated=False)
    assert c.get('/api/v1/planning/preferences',params=dict(user_id=uid)).json()['revision']==0
    assert confirm(c,uid,p).status_code==200
    assert confirm(c,uid,p).status_code==200
    current=c.get('/api/v1/planning/preferences',params=dict(user_id=uid)).json()
    assert current['revision']==1 and current['preferences']['budget_cny']=='15'
    assert current['preferences']['allocation']==dict(breakfast=25,lunch=35,dinner=30,snack=10)
    other=user(c);assert c.get('/api/v1/planning/preferences',params=dict(user_id=other)).json()['revision']==0
    request=dict(user_id=uid,message_id=str(uuid4()),revision=1,preferences={**current['preferences'],'allocation':dict(breakfast=100)})
    assert c.post('/api/v1/planning/preferences/preview',json=request).status_code==422


def test_combination_crud_current_facts_and_restart_read(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid);p=combo(c,uid,food)
    assert c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()==[]
    assert confirm(c,uid,p).status_code==200
    rows=c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json();assert len(rows)==1
    row=rows[0];assert row['last_used_at'] is None and 'energy_kcal' not in row
    p=plan(c,uid,combination_id=row['id'],meal_type='breakfast')
    assert p['items'][0]['amount']==125 and p['items'][0]['facts']['energy_kcal']==206.25
    assert confirm(c,uid,p).status_code==200
    row=c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()[0];assert row['last_used_at']
    changed=combo(c,uid,food,mode='update',combination_id=row['id'],revision=row['revision'],name='更名早餐')
    assert confirm(c,uid,changed).status_code==200
    row=c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()[0];assert row['name']=='更名早餐' and row['revision']==2
    deleted=combo(c,uid,food,mode='delete',combination_id=row['id'],revision=2)
    assert confirm(c,uid,deleted).status_code==200
    assert not c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()
    assert len(c.get('/api/v1/meals',params=dict(user_id=uid,date=p['date'])).json())==1


def test_day_plan_partial_reference_and_template_source(agent_client):
    c=agent_client;uid=user(c);create_food(c,uid)
    pref=preferences(c,uid,accept_repeated=False);assert confirm(c,uid,pref).status_code==200
    p=plan(c,uid,scope='day',calorie_cap=None,budget_cny=20)
    assert p['planning']['status']=='partial' and len(p['items'])==1
    assert len(p['planning']['meals'])==4 and '各餐比例' in ' '.join(p['planning']['notices'])
    mutation=c.post('/api/v1/planning/combinations/preview',json=dict(user_id=uid,message_id=str(uuid4()),name='我的早餐',meal_type='breakfast',source_action_id=p['action_id'],source_revision=p['revision']))
    assert mutation.status_code==200,mutation.text
    assert confirm(c,uid,mutation.json()).status_code==200
    assert c.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal']==0


@pytest.mark.parametrize('text',['用我的食材库安排一顿晚餐。','我现在减脂，帮我搭配一顿高蛋白午餐。','今天还剩600 kcal，晚餐怎么吃？','帮我安排一顿20元以内的晚餐。','帮我安排一日饮食计划。'])
def test_fake_natural_language_router(agent_client,text):
    c=agent_client;uid=user(c);create_food(c,uid)
    response=c.post('/api/v1/agent/messages',json=dict(user_id=uid,message_id=str(uuid4()),n_train=4,text=text,day_type='rest',day_date=datetime.now(CHINA).date().isoformat()))
    assert response.status_code==200,response.text
    p=response.json();assert p['planning'] and p['provider']=='fake'
    assert c.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal']==0


def test_context_budget_replay_and_template_natural_commands(agent_client):
    c=agent_client;uid=user(c);create_food(c,uid);p=plan(c,uid)
    data=dict(user_id=uid,message_id=str(uuid4()),n_train=4,text='这顿饭能不能控制在5元以内？',context_action_id=p['action_id'])
    first=c.post('/api/v1/agent/messages',json=data);assert first.status_code==200,first.text
    updated=first.json();assert updated['planning']['options']['budget_cny']=='5'
    assert updated['planning']['totals']['cost_cny']<=5
    again=c.post('/api/v1/agent/messages',json=data);assert again.json()['revision']==updated['revision']
    data.update(message_id=str(uuid4()),text='保存这顿为我的常用晚餐')
    template=c.post('/api/v1/agent/messages',json=data);assert template.status_code==200,template.text
    assert template.json()['operation']=='combination_mutation' and confirm(c,uid,template.json()).status_code==200
    chosen=ask(c,uid,'下次按上次晚餐搭配记录')
    assert chosen['combinations'] and chosen['items']==[]


def test_template_refresh_price_and_history_unchanged(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid);p=combo(c,uid,food);assert confirm(c,uid,p).status_code==200
    row=c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()[0]
    draft=plan(c,uid,combination_id=row['id'],meal_type='breakfast');receipt=confirm(c,uid,draft).json();old=receipt['meals'][0]['cost_cny']
    assert c.post(f'/api/v1/users/{uid}/foods/{food["id"]}/purchases',json=dict(price_cny=12,is_free=False,purchase_date=draft['date'])).status_code==201
    fresh=plan(c,uid,combination_id=row['id'],meal_type='breakfast')
    assert fresh['items'][0]['facts']['cost_cny']==2*old
    meals=c.get('/api/v1/meals',params=dict(user_id=uid,date=draft['date'])).json();assert meals[0]['cost_cny']==old


def test_template_revision_invalidates_use_and_navigation_whitelist(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid);p=combo(c,uid,food);assert confirm(c,uid,p).status_code==200
    row=c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()[0]
    draft=plan(c,uid,combination_id=row['id'],meal_type='breakfast')
    changed=combo(c,uid,food,mode='update',combination_id=row['id'],revision=1,name='新名称');assert confirm(c,uid,changed).status_code==200
    assert confirm(c,uid,draft).status_code==409
    answer=ask(c,uid,'我要修改饮食偏好');assert answer['navigation'][0]['target']=='planning_settings'


def test_high_protein_preference_and_day_parameter_boundaries(agent_client):
    c=agent_client;uid=user(c)
    create_food(c,uid);create_food(c,uid,'米饭',116,2.6,25.6,.3,2,'大米')
    balanced=plan(c,uid,high_protein=False)
    high=plan(c,uid,high_protein=True)
    assert high['planning']['totals']['protein_g']>balanced['planning']['totals']['protein_g']
    for invalid in ({'scope':'day','calorie_cap':600},{'scope':'day','combination_id':str(uuid4())}):
        options={**balanced['planning']['options'],**invalid}
        assert c.post('/api/v1/planning/suggestions',json=options).status_code==422


def test_meal_reference_is_not_a_completion_gate(agent_client):
    c=agent_client;uid=user(c);create_food(c,uid)
    p=plan(c,uid,calorie_cap=None)
    edit=dict(user_id=uid,revision=p['revision'],items=[dict(index=0,amount=500,unit='g')])
    updated=c.patch(f'/api/v1/agent/actions/{p["action_id"]}',json=edit).json()
    meal=updated['planning']['meals'][0]
    assert meal['totals']['energy_kcal']>meal['reference']['energy_kcal']
    assert meal['calorie_limit'] is None and updated['planning']['status']=='ready'
    assert confirm(c,uid,updated).status_code==200


def test_mutation_request_replays_receipt_after_revision_changes(agent_client):
    c=agent_client;uid=user(c);food=create_food(c,uid)
    data=dict(user_id=uid,message_id=str(uuid4()),revision=0,preferences={'allergy_terms':['乳']})
    p=c.post('/api/v1/planning/preferences/preview',json=data).json()
    receipt=confirm(c,uid,p).json()
    assert c.post('/api/v1/planning/preferences/preview',json=data).json()==receipt
    assert c.post('/api/v1/planning/preferences/preview',json={**data,'preferences':{'allergy_terms':['蛋']}}).status_code==409
    p=combo(c,uid,food);assert confirm(c,uid,p).status_code==200
    row=c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()[0]
    for mode in ('update','delete'):
        data=dict(user_id=uid,message_id=str(uuid4()),mode=mode,combination_id=row['id'],revision=row['revision'],name='更名早餐',meal_type='breakfast',items=row['items'])
        p=c.post('/api/v1/planning/combinations/preview',json=data).json();receipt=confirm(c,uid,p).json()
        assert c.post('/api/v1/planning/combinations/preview',json=data).json()==receipt
        row['revision']+=1
    assert c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json()==[]
