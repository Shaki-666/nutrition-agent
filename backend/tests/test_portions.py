from uuid import uuid4
import pytest
from test_agent import agent_client, foods, user, personal, ask, choose, confirm


def quick(c,uid,food,amount=250,message_id=None):
    r=c.post('/api/v1/agent/quick-record',json={'user_id':uid,'user_food_id':food['id'],
        'amount':amount,'unit':'ml','meal_type':'breakfast','message_id':str(message_id or uuid4())})
    assert r.status_code==200,r.text
    return r.json()


def info(c,uid,fid):
    return c.get(f'/api/v1/users/{uid}/foods/{fid}').json()['quick_portions']


def test_portion_priority_last_edits_deleted_and_previews(agent_client):
    c=agent_client;uid=user(c);f=personal(c,uid,price=5.5)
    assert f['quick_portions']['source']=='package' and f['quick_portions']['primary']['amount']==250
    p=quick(c,uid,f,125)
    assert info(c,uid,f['id'])['last_used'] is None
    saved=confirm(c,uid,p);assert saved.status_code==200,saved.text
    meal=saved.json()['items'][0]['meal_id']
    assert info(c,uid,f['id'])['primary']=={'amount':125,'unit':'ml'}
    assert c.patch(f'/api/v1/meals/{meal}',json={'user_id':uid,'amount':100,'unit':'ml'}).json()['cost_cny']==2.2
    assert info(c,uid,f['id'])['primary']['amount']==100
    route=f'/api/v1/users/{uid}/foods/{f["id"]}/preferred-portion'
    assert c.put(route,json={'amount':200,'unit':'ml'}).json()['quick_portions']['primary']['amount']==200
    confirm(c,uid,quick(c,uid,f,250)).raise_for_status()
    q=info(c,uid,f['id']);assert q['primary']['amount']==200 and q['last_used']['amount']==250 and q['package']['amount']==250
    assert c.delete(route).json()['quick_portions']['source']=='last_used'
    for m in c.get(f'/api/v1/meals',params={'user_id':uid,'date':saved.json()['date']}).json():
        assert c.delete(f'/api/v1/meals/{m["id"]}',params={'user_id':uid}).status_code==204
    assert info(c,uid,f['id'])['source']=='package'


def test_preferences_scope_units_and_unknown(agent_client):
    c=agent_client;uid=user(c);other=user(c);a=personal(c,uid,protein=None,price=None);b=personal(c,uid,'另一品牌牛奶',price=None)
    route=f'/api/v1/users/{uid}/foods/{a["id"]}/preferred-portion'
    assert c.put(route,json={'amount':200,'unit':'g'}).status_code==422
    assert c.put(route,json={'amount':0,'unit':'ml'}).status_code==422
    assert c.put(route,json={'amount':200,'unit':'ml'}).status_code==200
    assert c.put(route.replace(f'/users/{uid}/',f'/users/{other}/'),json={'amount':125,'unit':'ml'}).status_code==404
    assert info(c,uid,b['id'])['preferred'] is None
    p=quick(c,uid,a,200);s=confirm(c,uid,p).json()['summary']
    assert s['protein_g'] is None and s['cost_cny'] is None and s['purchase_spend_cny']==0


def test_agent_preference_package_and_last(foods):
    c=foods;uid=user(c);a=personal(c,uid);b=personal(c,uid,'其他牛奶')
    p=ask(c,uid,'以后这款牛奶默认记录200ml')
    assert p['operation']=='preference' and p['state']=='NEEDS_FOOD_CONFIRMATION'
    assert all(f['kind']=='personal' for f in p['items'][0]['candidates'])
    p=choose(c,uid,p,kind='personal',food_id=a['id']);assert p['items'][0]['amount']==200
    assert info(c,uid,a['id'])['preferred'] is None
    result=confirm(c,uid,p);assert result.status_code==200,result.text
    assert result.json()['summary'] is None and info(c,uid,a['id'])['primary']['amount']==200
    assert confirm(c,uid,p).json()==result.json()
    assert info(c,uid,b['id'])['preferred'] is None
    p=choose(c,uid,ask(c,uid,'记录一瓶牛奶'),kind='personal',food_id=a['id'])
    assert p['items'][0]['amount']==250 and p['items'][0]['portion_basis']=='package'
    assert confirm(c,uid,p,accept=False).status_code==422
    confirm(c,uid,p).raise_for_status()
    p=choose(c,uid,ask(c,uid,'按上次的量再记录一杯牛奶'),kind='personal',food_id=a['id'])
    assert p['items'][0]['amount']==250 and p['items'][0]['portion_basis']=='last_used'
    confirm(c,uid,p).raise_for_status()
    p=choose(c,uid,ask(c,uid,'把我的常用牛奶份量改成125ml'),kind='personal',food_id=a['id'])
    c.post(f'/api/v1/agent/actions/{p["action_id"]}/cancel',json={'user_id':uid}).raise_for_status()
    assert info(c,uid,a['id'])['preferred']['amount']==200


def test_preferred_source_and_stale_preference(foods):
    c=foods;uid=user(c);f=personal(c,uid)
    route=f'/api/v1/users/{uid}/foods/{f["id"]}/preferred-portion'
    c.put(route,json={'amount':200,'unit':'ml'}).raise_for_status()
    p=ask(c,uid,'按常用量记录牛奶')
    assert p['items'][0]['amount']==200 and p['items'][0]['portion_basis']=='preferred'
    c.put(route,json={'amount':125,'unit':'ml'}).raise_for_status()
    assert confirm(c,uid,p).status_code==409
    p=ask(c,uid,'按常用量记录牛奶')
    assert confirm(c,uid,p).json()['meals'][0]['amount']==125


def test_last_without_food_name_uses_real_candidates(foods):
    c=foods;uid=user(c);a=personal(c,uid,'合成牛奶');b=personal(c,uid,'合成饮品')
    assert not ask(c,uid,'按上次的量记录')['items'][0]['candidates']
    confirm(c,uid,quick(c,uid,a,125)).raise_for_status()
    p=ask(c,uid,'按上次的量记录')
    assert p['items'][0]['food_name']=='合成牛奶' and p['items'][0]['amount']==125
    confirm(c,uid,quick(c,uid,b,200)).raise_for_status()
    p=ask(c,uid,'按上次的量记录')
    assert p['state']=='NEEDS_FOOD_CONFIRMATION' and len(p['items'][0]['candidates'])==2


def test_postgres_concurrent_quick_confirmation():
    import os
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy import create_engine,select,func,delete
    from sqlalchemy.orm import Session
    from app.models import User,MealLog,FoodPrice
    from app.schemas.api import UserCreate,UserFoodInput
    from app.schemas.agent import QuickRecordInput,ActionConfirm
    from app.services import nutrition
    from app.services.agent import DietAgent
    from app.api.agent import quick_record
    url=os.getenv('TEST_DATABASE_URL')
    if not url:pytest.skip('real PostgreSQL required for concurrency')
    engine=create_engine(url);uid=None
    try:
        with Session(engine) as db:
            uid=nutrition.create_user(db,UserCreate(sex='male',age=30,height_cm=175,current_weight_kg=70,goal='maintain',activity_level='moderate'))['id']
            food=nutrition.create_user_food(db,uid,UserFoodInput(name='合成并发份量牛奶',net_content=250,net_content_unit='ml',label_basis='per_100ml',label_source='synthetic fixture',data_confidence='verified',nutrients={'energy_kcal':60}))
            data=QuickRecordInput(user_id=uid,user_food_id=food['id'],amount=125,unit='ml',meal_type='breakfast',message_id=uuid4())
        def prepare_once(_):
            with Session(engine) as db:
                return quick_record(data,db,'synthetic-portion-owner')
        with ThreadPoolExecutor(max_workers=2) as pool:previews=list(pool.map(prepare_once,range(2)))
        assert previews[0].model_dump()==previews[1].model_dump()
        preview=previews[0]
        def confirm_once(_):
            with Session(engine) as db:
                return DietAgent(db,'synthetic-portion-owner').confirm(preview.action_id,ActionConfirm(user_id=uid,revision=preview.revision,accept_estimated=False)).model_dump(mode='json')
        with ThreadPoolExecutor(max_workers=2) as pool:receipts=list(pool.map(confirm_once,range(2)))
        assert receipts[0]==receipts[1] and receipts[0]['meals'][0]['amount']==125
        with Session(engine) as db:
            assert db.scalar(select(func.count()).select_from(MealLog).where(MealLog.user_id==uid))==1
            assert db.scalar(select(func.count()).select_from(FoodPrice).where(FoodPrice.user_id==uid))==0
    finally:
        if uid:
            with Session(engine) as db:db.execute(delete(User).where(User.id==uid));db.commit()
        engine.dispose()


def test_last_source_changed_and_missing_require_confirmation(foods):
    c=foods;uid=user(c);f=personal(c,uid)
    p=ask(c,uid,'按上次的量记录牛奶')
    assert p['items'][0]['amount'] is None and p['state']=='NEEDS_PORTION_CONFIRMATION'
    assert confirm(c,uid,p).status_code==422
    saved=confirm(c,uid,quick(c,uid,f,125)).json()
    p=ask(c,uid,'按上次的量记录牛奶');assert p['items'][0]['amount']==125
    c.patch(f'/api/v1/meals/{saved["items"][0]["meal_id"]}',json={'user_id':uid,'amount':250,'unit':'ml'}).raise_for_status()
    assert confirm(c,uid,p).status_code==409


def test_quick_confirm_retry_identity_and_permission(agent_client):
    c=agent_client;uid=user(c);f=personal(c,uid);mid=uuid4()
    p=quick(c,uid,f,125,mid);result=confirm(c,uid,p)
    assert result.status_code==200,result.text
    assert quick(c,uid,f,125,mid)==result.json()
    assert confirm(c,uid,p).json()==result.json()
    assert len(result.json()['meals'])==1
    r=c.post('/api/v1/agent/quick-record',json={'user_id':uid,'user_food_id':f['id'],
        'amount':250,'unit':'ml','meal_type':'breakfast','message_id':str(mid)})
    assert r.status_code==409
    other=user(c)
    assert c.post('/api/v1/agent/quick-record',json={'user_id':other,'user_food_id':f['id'],
        'amount':125,'unit':'ml','message_id':str(uuid4())}).status_code==404
    assert c.post('/api/v1/agent/quick-record',json={'user_id':uid,'user_food_id':f['id'],
        'amount':125,'unit':'ml','message_id':str(uuid4())},headers={'Authorization':'Bearer invalid-test-token'}).status_code==401


@pytest.mark.parametrize('goal,delta,protein',[('fat_loss',-300,126),('muscle_gain',300,126),('maintain',0,112)])
def test_profile_goal_targets_history_unchanged(agent_client,goal,delta,protein):
    c=agent_client;body=dict(sex='male',age=30,height_cm=175,current_weight_kg=70,goal=goal,activity_level='moderate')
    u=c.post('/api/v1/users',json=body).json();uid=u['id'];f=personal(c,uid)
    saved=confirm(c,uid,quick(c,uid,f,125)).json()['meals']
    t=c.post('/api/v1/nutrition/targets',json={**body,'n_train':3}).json()
    assert t['base_target']==2555.56+delta and t['protein_g']==protein and t['fat_g']==56 and t['calculation_version']=='v1'
    assert abs(3*t['training_day_target']+4*t['rest_day_target']-7*t['base_target'])<=.03
    body['current_weight_kg']=75
    c.put(f'/api/v1/users/{uid}',json=body).raise_for_status()
    changed=c.post('/api/v1/nutrition/targets',json={**body,'n_train':4}).json()
    assert changed['base_target']!=t['base_target'] and changed['n_train']==4
    assert c.get(f'/api/v1/users/{uid}').json()['goal']==goal
    assert c.get('/api/v1/meals',params={'user_id':uid,'date':saved[0]['consumed_at'][:10]}).json()==saved
