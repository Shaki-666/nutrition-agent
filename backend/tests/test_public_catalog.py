"""Real-source catalog integration; no LLM-generated nutrient fixtures."""
from copy import deepcopy
from decimal import Decimal
from uuid import uuid4
import pytest
from sqlalchemy import select, func

from app.main import app
from app.db.session import get_session
from app.models import Food
from app.services.public_foods import load_catalog, import_catalog
from test_agent import agent_client, foods, user, ask, choose, confirm


@pytest.fixture
def catalog(foods):
    session = next(app.dependency_overrides[get_session]())
    import_catalog(session, load_catalog())
    return foods, session


def test_catalog_import_coverage_provenance_and_idempotency(catalog):
    client, session = catalog
    groups = ('牛肉', '鸡胸肉', '猪肉', '鱼肉', '虾', '鸡蛋', '米饭', '面条', '馒头',
        '红薯', '玉米', '圣女果', '西红柿', '苹果', '香蕉', '生菜', '牛奶', '酸奶')
    for name in groups:
        assert client.get('/api/v1/foods/search', params={'q': name}).json(), name
    before = session.scalar(select(func.count(Food.id)))
    assert import_catalog(session, load_catalog()) == {'created': 0, 'skipped': 18}
    assert session.scalar(select(func.count(Food.id))) == before
    tomato = client.get('/api/v1/foods/search', params={'q': '圣女果'}).json()[0]
    assert tomato['canonical_name'] == 'usda-fdc-321360' and '葡萄番茄' in tomato['name']
    assert tomato['source_license'] == 'CC0 1.0' and '321360' in tomato['source_reference']
    assert tomato['data_confidence'] == 'estimated'
    assert tomato['nutrients_per_100g']['energy_kcal'] == 27
    shrimp = client.get('/api/v1/foods/search', params={'q': '虾'}).json()[0]
    assert shrimp['nutrients_per_100g']['fiber_g'] is None
    assert shrimp['nutrients_per_100g']['carbohydrate_g'] == 0
    mantou = client.get('/api/v1/foods/search', params={'q': '馒头'}).json()[0]
    assert all(value is None for value in mantou['nutrients_per_100g'].values())
    assert mantou['source_license'] is None and '待补充' in mantou['source']


def test_public_multi_food_preview_confirmation_and_snapshot(catalog):
    client, _ = catalog
    uid = user(client)
    preview = ask(client, uid, '200g鸡胸肉50g圣女果')
    assert preview['state'] == 'NEEDS_FOOD_CONFIRMATION'
    assert preview['items'][0]['selected'] is None
    assert preview['items'][1]['selected']['kind'] == 'public'
    assert all(candidate['kind'] == 'public' for candidate in preview['items'][0]['candidates'])
    assert client.get('/api/v1/meals', params={'user_id':uid,'date':preview['date']}).json() == []
    raw = next(food for food in preview['items'][0]['candidates'] if '去皮，生' in food['name'])
    preview = choose(client,uid,preview,food_id=raw['id'])
    assert preview['state'] == 'READY_TO_COMMIT'
    assert preview['items'][0]['message'].startswith('已选择参考：')
    assert '默认参考' in preview['items'][1]['message']
    expected = {'energy_kcal':253.5, 'protein_g':45.42, 'carbohydrate_g':2.76,
        'fat_g':5.56, 'fiber_g':1.05, 'sodium_mg':93}
    for key, value in expected.items():
        assert sum(Decimal(str(item['facts'][key])) for item in preview['items']) == Decimal(str(value)), key
    completed = confirm(client,uid,preview,accept=False).json()
    assert completed['state'] == 'COMPLETED' and len(completed['meals']) == 2
    assert all('USDA' in meal['data_source'] for meal in completed['meals'])
    assert confirm(client,uid,preview,accept=False).json() == completed


def test_generic_beef_and_resolver_never_choose_first_cut(catalog):
    client, _ = catalog
    uid = user(client)
    preview = ask(client,uid,'我今天吃了200g牛肉')
    assert preview['state'] == 'NEEDS_FOOD_CONFIRMATION'
    assert len(preview['items'][0]['candidates']) == 2
    assert preview['items'][0]['facts'] is None
    resolved = client.post('/api/v1/foods/resolve',json={'text':'200g牛肉'})
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()['food_id'] is None and '多个' in resolved.json()['message']
    vague = ask(client,uid,'吃了一点牛肉')
    assert '多少克' in vague['reply'] and all(item['amount'] is None for item in vague['items'])
    assert confirm(client,uid,vague).status_code == 422


def test_breakfast_compact_count_and_unknown_cup(catalog):
    client, _ = catalog
    uid = user(client)
    preview = ask(client,uid,'早餐两个鸡蛋一杯牛奶')
    assert [item['query'] for item in preview['items']] == ['鸡蛋','牛奶']
    assert preview['items'][0]['amount'] == 100 and preview['items'][0]['confirmation_required']
    assert preview['items'][1]['amount'] is None
    assert confirm(client,uid,preview).status_code == 422
    client.post(f'/api/v1/users/{uid}/foods',json={'name':'牛奶','net_content':250,'net_content_unit':'ml',
        'label_basis':'per_100ml','label_source':'用户已核对测试标签','data_confidence':'verified',
        'nutrients':{'energy_kcal':60}})
    personal = ask(client,uid,'喝了125ml牛奶')
    assert personal['items'][0]['selected']['kind'] == 'personal'
    assert personal['items'][0]['facts']['energy_kcal'] == 75


def test_unknown_food_and_unknown_nutrients_remain_unknown(catalog):
    client, _ = catalog
    uid = user(client)
    missing = ask(client,uid,'吃了50g不存在的火星食品')
    assert missing['items'][0]['selected'] is None and missing['items'][0]['facts'] is None
    mantou = ask(client,uid,'吃了100g馒头')
    assert mantou['state'] == 'READY_TO_COMMIT'
    assert all(mantou['items'][0]['facts'][key] is None for key in
        ('energy_kcal','protein_g','carbohydrate_g','fat_g','fiber_g','sodium_mg','cost_cny'))
    result = confirm(client,uid,mantou,accept=False).json()
    assert result['state'] == 'COMPLETED' and result['meals'][0]['energy_kcal'] is None


def test_failed_catalog_import_rolls_back_every_new_food(catalog):
    _, session = catalog
    first = deepcopy(load_catalog()[0])
    first.name = '回滚测试'; first.canonical_name = 'rollback-' + str(uuid4()); first.aliases = []
    second = first.model_copy(deep=True)
    second.canonical_name += '-second'; second.aliases = ['鸡蛋']
    with pytest.raises(Exception):
        import_catalog(session,[first,second])
    assert session.scalar(select(Food).where(Food.canonical_name == first.canonical_name)) is None
