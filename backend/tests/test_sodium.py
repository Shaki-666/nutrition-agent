"""Optional sodium: actual PostgreSQL is selected through TEST_DATABASE_URL."""
from decimal import Decimal
from datetime import datetime
from uuid import uuid4
import pytest
from sqlalchemy import text
from app.services.ocr import parse_label
from app.services.planning import PlanningService
from app.schemas.agent import AgentMessage, IntentPlan
from test_agent import agent_client, user, confirm, ask
from test_planning import preferences, plan


def food(c,uid,name='钠合成测试牛奶',sodium=60,protein=3):
    r=c.post(f'/api/v1/users/{uid}/foods',json=dict(name=name,net_content=250,net_content_unit='ml',
        label_basis='per_100ml',label_source='Synthetic sodium fixture',data_confidence='verified',
        nutrients=dict(energy_kcal=60,protein_g=protein,carbohydrate_g=5,fat_g=3,sodium_mg=sodium)))
    assert r.status_code==201,r.text
    return r.json()


def meal(c,uid,f,amount=250):
    r=c.post('/api/v1/meals/user-foods',json=dict(user_id=uid,user_food_id=f['id'],amount=amount,unit='ml',meal_type='breakfast'))
    assert r.status_code==201,r.text
    return r.json()


def summary(c,uid):return c.get(f'/api/v1/daily-summary/{uid}').json()


@pytest.mark.parametrize('sodium,expected',[(None,None),(0,0),(60,150)])
def test_snapshots_toggle_query_and_null(agent_client,sodium,expected):
    c=agent_client;uid=user(c);f=food(c,uid,sodium=sodium);m=meal(c,uid,f)
    assert m['sodium_mg']==expected
    off=summary(c,uid);assert off['sodium_tracking_enabled'] is False and off['sodium_mg'] is None
    assert 'sodium_mg' not in off['incomplete_fields'] and '没有开启' in ask(c,uid,'今天钠多少？')['reply']
    draft=preferences(c,uid,sodium_tracking_enabled=True)
    assert summary(c,uid)==off  # Preview/cancel cannot enable tracking.
    assert confirm(c,uid,draft).status_code==200
    assert confirm(c,uid,draft).status_code==200  # Receipt is idempotent.
    current=summary(c,uid);assert current['sodium_target_mg']==2000 and current['sodium_mg']==expected
    assert ('sodium_mg' in current['incomplete_fields'])==(expected is None)
    answer=ask(c,uid,'今天钠摄入多少？');assert answer['state']=='COMPLETED' and answer['summary']['sodium_mg']==expected
    assert ('未知' in answer['reply']) if expected is None else (f'{expected:g}mg' in answer['reply'])
    assert 'explain' not in [t['name'] for t in answer['tools']]
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=False)).status_code==200
    assert summary(c,uid)==off


def test_daily_sum_update_delete_unknown_and_snapshot(agent_client):
    c=agent_client;uid=user(c);f=food(c,uid);a=meal(c,uid,f,125);meal(c,uid,f,250)
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True)).status_code==200
    assert summary(c,uid)['sodium_mg']==225
    assert c.patch(f'/api/v1/meals/{a["id"]}',json=dict(user_id=uid,amount=250,unit='ml')).status_code==200
    assert summary(c,uid)['sodium_mg']==300
    unknown=meal(c,uid,food(c,uid,'缺失钠合成标签',None),100)
    assert summary(c,uid)['sodium_mg'] is None
    assert c.delete(f'/api/v1/meals/{unknown["id"]}',params=dict(user_id=uid)).status_code==204
    assert summary(c,uid)['sodium_mg']==300
    payload=dict(name=f['name'],net_content=250,net_content_unit='ml',label_basis='per_100ml',
        label_source=f['label_source'],data_confidence='verified',nutrients={**f['nutrients_per_100'],'sodium_mg':1000})
    assert c.put(f'/api/v1/users/{uid}/foods/{f["id"]}',json=payload).status_code==200
    assert summary(c,uid)['sodium_mg']==300  # Editing a label never rewrites saved meal snapshots.


@pytest.mark.parametrize('line,value',[('钠60mg',60),('Sodium 60mg',60),('Na 60mg',60),('钠0mg',0),('钠60',None),('钠3%',None),('盐1g',None)])
def test_ocr_names_unit_and_no_salt_conversion(line,value):
    draft=parse_label([('每100ml',.99),(line,.99)],'nutrition')
    assert draft.nutrients.sodium_mg==value and line in draft.text
    assert draft.confirmation_required


def test_sodium_settings_scope_cancel_and_invalid(agent_client):
    c=agent_client;a=user(c);b=user(c);draft=preferences(c,a,sodium_tracking_enabled=True)
    assert c.post(f'/api/v1/agent/actions/{draft["action_id"]}/cancel',json=dict(user_id=a)).status_code==200
    assert summary(c,a)['sodium_tracking_enabled'] is False
    assert confirm(c,a,preferences(c,a,sodium_tracking_enabled=True)).status_code==200
    assert summary(c,b)['sodium_tracking_enabled'] is False
    p=c.get('/api/v1/planning/preferences',params=dict(user_id=a)).json()
    p['preferences']['sodium_tracking_enabled']='true'
    assert c.post('/api/v1/planning/preferences/preview',json=dict(user_id=a,message_id=str(uuid4()),revision=p['revision'],preferences=p['preferences'])).status_code==422


def test_legacy_meal_remains_unknown(agent_client):
    from app.db.session import get_session
    from app.main import app
    c=agent_client;uid=user(c);m=meal(c,uid,food(c,uid))
    session=next(app.dependency_overrides[get_session]())
    session.execute(text('UPDATE meal_logs SET sodium_mg=NULL WHERE id=:id'),dict(id=m['id']))
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True)).status_code==200
    assert summary(c,uid)['sodium_mg'] is None


def test_explicit_constraints_parsed_from_user_only():
    d=AgentMessage(user_id=1,message_id=uuid4(),n_train=4,text='晚餐40g蛋白质、500kcal、20元以内')
    p=PlanningService.parse_options(d,IntentPlan(intent='planning'))
    assert p.protein_min_g==40 and p.calorie_cap==500 and p.budget_cny==20
    p=PlanningService.parse_options(d.model_copy(update={'text':'晚餐蛋白质35-40g、450-500kcal、20元以内'}),IntentPlan(intent='planning'))
    assert p.protein_min_g==35 and p.protein_max_g==40 and p.calorie_min==450 and p.calorie_cap==500


def test_two_choices_off_invariant_constraints_and_revision(agent_client):
    c=agent_client;uid=user(c)
    profile=c.get(f'/api/v1/users/{uid}').json();profile.pop('id');profile['current_weight_kg']=90
    assert c.put(f'/api/v1/users/{uid}',json=profile).status_code==200
    for name,protein,sodium in [('原推荐合成标签',40,2000),('钠较少合成标签',38,800)]:
        r=c.post(f'/api/v1/users/{uid}/foods',json=dict(name=name,net_content=100,net_content_unit='g',label_basis='per_100g',
            label_source='Synthetic sodium comparison',data_confidence='verified',nutrients=dict(energy_kcal=300,protein_g=protein,carbohydrate_g=20,fat_g=5,sodium_mg=sodium),
            purchase=dict(price_cny=5,is_free=False,purchase_date=datetime.now().date().isoformat())))
        assert r.status_code==201
    original=plan(c,uid,calorie_cap=300,protein_min_g=38,budget_cny=5)
    assert not original['planning']['sodium_alternatives']
    assert original['planning']['totals']['sodium_mg'] is None
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True)).status_code==200
    preview=plan(c,uid,calorie_cap=300,protein_min_g=38,budget_cny=5)
    assert [(i['selected'],i['amount']) for i in preview['items']]==[(i['selected'],i['amount']) for i in original['items']]
    alternatives=preview['planning']['sodium_alternatives'];assert len(alternatives)==1
    assert alternatives[0]['totals']['sodium_mg']<preview['planning']['totals']['sodium_mg']
    assert alternatives[0]['totals']['protein_g']>=38 and alternatives[0]['totals']['cost_cny']<=5
    options=preview['planning']['options'];options['sodium_choices']={'dinner':'lower_sodium'}
    selected=c.post(f'/api/v1/planning/suggestions/{preview["action_id"]}/regenerate',json=dict(user_id=uid,revision=preview['revision'],options=options))
    assert selected.status_code==200,selected.text
    selected=selected.json();assert selected['revision']==2 and selected['planning']['totals']['sodium_mg']==alternatives[0]['totals']['sodium_mg']
    assert confirm(c,uid,preview).status_code==409 and summary(c,uid)['energy_kcal']==0
    assert confirm(c,uid,selected).status_code==200
    assert summary(c,uid)['sodium_mg']==selected['planning']['totals']['sodium_mg']
    strict=plan(c,uid,calorie_cap=300,protein_min_g=40,budget_cny=5)
    assert strict['planning']['totals']['protein_g']>=40 and not strict['planning']['sodium_alternatives']
    impossible=plan(c,uid,calorie_cap=300,protein_min_g=100,budget_cny=5)
    assert not impossible['items'] and impossible['planning']['status']=='needs_data'


def test_no_low_sodium_claim_for_unknown_prices_or_sodium(agent_client):
    c=agent_client;uid=user(c);food(c,uid,sodium=None);food(c,uid,'已知钠未知价格',0)
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True)).status_code==200
    p=plan(c,uid)
    assert not p['planning']['sodium_alternatives']
    assert p['planning']['totals']['cost_cny'] is None


def test_setting_change_invalidates_pending_meal_and_off_plan(agent_client):
    c=agent_client;uid=user(c);food(c,uid)
    draft=plan(c,uid)
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True)).status_code==200
    assert confirm(c,uid,draft).status_code==409
    assert summary(c,uid)['energy_kcal']==0
    on=plan(c,uid)
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=False)).status_code==200
    assert confirm(c,uid,on).status_code==409
    off=plan(c,uid,sodium_choices={'dinner':'lower_sodium'})
    original=plan(c,uid)
    assert [(i['selected'],i['amount']) for i in off['items']]==[(i['selected'],i['amount']) for i in original['items']]
    assert not off['planning']['sodium_alternatives'] and off['planning']['totals']['sodium_mg'] is None


def test_unknown_sodium_does_not_make_core_targets_unknown(agent_client):
    c=agent_client;uid=user(c);f=food(c,uid,sodium=None)
    assert c.post(f'/api/v1/users/{uid}/foods/{f["id"]}/purchases',json=dict(price_cny=0,is_free=True,purchase_date=datetime.now().date().isoformat())).status_code==201
    meal(c,uid,f)
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True)).status_code==200
    assert summary(c,uid)['incomplete_fields']==['sodium_mg']
    p=plan(c,uid)
    assert p['planning']['remaining']['choices'][0]['daily_status']!='unknown'
    assert not any('不能可靠判断全天剩余额度' in n for n in p['planning']['notices'])
