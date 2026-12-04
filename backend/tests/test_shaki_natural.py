"""Synthetic nutrient fixtures only; database facts, never model nutrition."""
from datetime import datetime
import pytest
from test_agent import agent_client, foods, user, ask, confirm, choose
from app.services.food_language import explicit_foods, persona_reply
from app.services.nutrition import CHINA


def records(client, uid):
    response = client.get('/api/v1/meals', params={'user_id':uid,'date':datetime.now(CHINA).date().isoformat()})
    assert response.status_code == 200, response.text
    return response.json()


def personal_food(client, uid, name, nutrients, brand=None):
    response = client.post(f'/api/v1/users/{uid}/foods', json={'name':name, 'brand':brand, 'net_content':500,
        'net_content_unit':'g', 'label_basis':'per_100g', 'label_source':'合成验收标签，非真实食品建议',
        'data_confidence':'verified', 'nutrients':nutrients})
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize('text', ['200g牛肉50g圣女果','我今天吃了200g牛肉，50g圣女果','200克牛肉和50克圣女果'])
def test_compact_foods_preview_and_confirm(foods, text):
    uid = user(foods)
    beef = personal_food(foods, uid, '牛肉', {'energy_kcal':200,'protein_g':20,'carbohydrate_g':0,'fat_g':10,'fiber_g':0,'sodium_mg':50})
    tomato = personal_food(foods, uid, '圣女果', {'energy_kcal':30,'protein_g':1,'carbohydrate_g':6,'fat_g':0,'fiber_g':2,'sodium_mg':10})
    preview = ask(foods, uid, text)
    assert preview['state'] == 'READY_TO_COMMIT'
    assert [item['selected']['id'] for item in preview['items']] == [beef['id'],tomato['id']]
    assert [item['amount'] for item in preview['items']] == [200,50]
    assert all(item['selected']['kind'] == 'personal' for item in preview['items'])
    assert all('合成验收标签' in item['facts']['data_source'] for item in preview['items'])
    assert records(foods, uid) == []
    expected = {'energy_kcal':415,'protein_g':40.5,'carbohydrate_g':3,'fat_g':20,'fiber_g':1,'sodium_mg':105}
    for key,value in expected.items():
        assert sum(item['facts'][key] for item in preview['items']) == value
    result = confirm(foods,uid,preview,accept=False).json()
    assert result['state'] == 'COMPLETED' and len(result['meals']) == 2
    assert sum(meal['fiber_g'] for meal in result['meals']) == 1
    assert confirm(foods,uid,preview,accept=False).json() == result
    assert len(records(foods, uid)) == 2


def test_personal_priority_and_ambiguous_personal_names(foods):
    uid = user(foods)
    chosen = personal_food(foods,uid,'牛奶',{'energy_kcal':80,'protein_g':None,'fiber_g':None,'sodium_mg':0})
    p = ask(foods,uid,'喝了100g牛奶')
    assert p['items'][0]['selected'] == {'kind':'personal','id':chosen['id']}
    assert p['items'][0]['candidates'][0]['kind'] == 'personal'
    assert p['items'][0]['facts']['protein_g'] is None and p['items'][0]['facts']['fiber_g'] is None
    assert p['items'][0]['facts']['sodium_mg'] == 0 and p['items'][0]['facts']['cost_cny'] is None
    other = user(foods)
    assert all(item['kind']=='public' for item in ask(foods,other,'吃了100g牛奶')['items'][0]['candidates'])
    personal_food(foods,other,'牛奶A',{'energy_kcal':50})
    personal_food(foods,other,'牛奶B',{'energy_kcal':60})
    ambiguous = ask(foods,other,'喝了100g牛奶')
    assert ambiguous['state']=='NEEDS_FOOD_CONFIRMATION'
    assert ambiguous['items'][0]['selected'] is None
    branded_user=user(foods)
    personal_food(foods,branded_user,'牛奶',{'energy_kcal':50},brand='测试A牌')
    personal_food(foods,branded_user,'牛奶',{'energy_kcal':60},brand='测试B牌')
    branded=ask(foods,branded_user,'喝了100g牛奶')
    assert branded['state']=='NEEDS_FOOD_CONFIRMATION'
    assert {food['brand'] for food in branded['items'][0]['candidates'] if food['kind']=='personal'}=={'测试A牌','测试B牌'}


def test_vague_amount_and_missing_food_do_not_save(foods):
    uid=user(foods)
    personal_food(foods,uid,'牛肉',{'energy_kcal':200})
    vague=ask(foods,uid,'吃了一点牛肉')
    assert vague['items'][0]['selected']['kind']=='personal'
    assert vague['items'][0]['amount'] is None
    assert '多少克' in vague['items'][0]['message']
    assert confirm(foods,uid,vague).status_code==422
    missing=ask(foods,uid,'吃了50g不存在的月亮饼干')
    assert missing['items'][0]['selected'] is None and missing['items'][0]['facts'] is None
    assert confirm(foods,uid,missing).status_code==422
    assert records(foods, uid)==[]


def test_substring_is_not_silently_the_same_food(foods):
    uid=user(foods)
    personal_food(foods,uid,'牛肉酱',{'energy_kcal':300,'sodium_mg':2000})
    p=ask(foods,uid,'吃了200g牛肉')
    assert p['state']=='NEEDS_FOOD_CONFIRMATION'
    assert p['items'][0]['selected'] is None and p['items'][0]['facts'] is None
    assert confirm(foods,uid,p).status_code==422


@pytest.mark.parametrize('text,fragment', [('小猪你怎么头顶尖尖的','专属的小造型'),('为什么粉色','奶油粉'),('你是不是猪','虚拟小猪')])
def test_fixed_personality_does_not_call_model_or_write(foods,monkeypatch,text,fragment):
    uid=user(foods)
    import app.api.agent as routes
    monkeypatch.setattr(routes,'get_llm_provider',lambda: (_ for _ in ()).throw(AssertionError('No provider needed for fixed persona')))
    result=ask(foods,uid,text)
    assert result['state']=='COMPLETED' and fragment in result['reply']
    assert '我是AI模型' not in result['reply'] and result['action_id'] is None
    assert records(foods, uid)==[]


def test_splitter_and_personality_keep_ambiguous_operations_out():
    assert explicit_foods('还能吃200g牛肉吗') is None
    assert explicit_foods('200g牛肉50g') is None
    assert explicit_foods('昨天吃了200g牛肉') is None
    assert explicit_foods('200g牛肉和圣女果') is None
    assert persona_reply('小猪你是不是猪，今天钠摄入多少') is None
    assert persona_reply('小猪头为什么尖，我吃了200g米饭') is None
    assert persona_reply('为什么我的奶茶是粉色') is None
    assert persona_reply('我的皮肤为什么粉色') is None
    assert [food.query for food in explicit_foods('125ml牛奶1份鸡胸肉')] == ['牛奶','鸡胸肉']


def test_serving_uses_confirmed_label_and_stale_portion_is_rejected(foods):
    uid=user(foods)
    payload={'name':'测试蛋白粉','net_content':500,'net_content_unit':'g','label_basis':'per_serving',
        'serving_size':30,'serving_unit':'g','label_source':'合成验收标签','data_confidence':'verified',
        'nutrients':{'energy_kcal':120,'protein_g':24,'fiber_g':0,'sodium_mg':60}}
    response=foods.post(f'/api/v1/users/{uid}/foods',json=payload)
    assert response.status_code==201,response.text
    p=ask(foods,uid,'吃了1份测试蛋白粉')
    item=p['items'][0]
    assert item['amount']==30 and item['portion_basis']=='serving'
    assert item['facts']['energy_kcal']==120 and item['facts']['sodium_mg']==60
    assert confirm(foods,uid,p,accept=False).status_code==422
    # Same normalized nutrition, different serving specification: must not reuse old portion.
    payload['serving_size']=60
    payload['nutrients']={'energy_kcal':240,'protein_g':48,'fiber_g':0,'sodium_mg':120}
    assert foods.put(f'/api/v1/users/{uid}/foods/{response.json()["id"]}',json=payload).status_code==200
    assert confirm(foods,uid,p).status_code==409
    assert records(foods,uid)==[]


def test_model_cannot_reuse_one_weight_for_two_foods(foods,monkeypatch):
    from app.services.llm import FakeProvider
    from app.schemas.agent import IntentPlan
    import app.api.agent as routes
    class ReusedWeight(FakeProvider):
        def interpret(self,text):
            return IntentPlan(intent='create',foods=[{'query':'米饭','text':'200g米饭'},{'query':'鸡蛋','text':'200g鸡蛋'}])
    monkeypatch.setattr(routes,'get_llm_provider',lambda:ReusedWeight())
    uid=user(foods)
    p=ask(foods,uid,'吃了200g米饭和鸡蛋')
    assert all(item['amount'] is None for item in p['items'])
    assert confirm(foods,uid,p).status_code==422 and records(foods,uid)==[]
