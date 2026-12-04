from datetime import datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from test_agent import agent_client, user, personal, ask, confirm, prepare, choose, foods
from app.services.pricing import PriceInput, parse_price
from app.services.nutrition import CHINA


def price(client, uid, preview, **fields):
    data = {"price_cny":5.5,"basis_amount":250,"basis_unit":"ml","is_free":False, **fields}
    r=client.patch(f'/api/v1/agent/actions/{preview["action_id"]}',json={"user_id":uid,
        "revision":preview["revision"],"items":[{"index":0,"price":data}]})
    assert r.status_code==200,r.text
    return r.json()


@pytest.mark.parametrize('text,amount,unit',[("5.5元 / 250ml","250","ml"),("12元 / 500g","500","g"),("这盒牛奶5.5元，250ml。","250","ml")])
def test_literal_price(text,amount,unit):
    p=PriceInput.model_validate(parse_price(text))
    assert p.basis_amount==Decimal(amount) and p.basis_unit==unit
    assert p.kind=='reference'


def test_no_guessed_count_or_density():
    with pytest.raises(ValidationError):
        PriceInput.model_validate(parse_price('鸡蛋一个1.5元'))
    p=PriceInput(price_cny=3,basis_amount=1,basis_unit='个',unit_content=50,content_unit='g')
    assert p.snapshot('g')['amount']=='50'
    with pytest.raises(ValueError):p.snapshot('ml')
    with pytest.raises(ValidationError):PriceInput(price_cny=0,basis_amount=1,basis_unit='g')


def test_reference_purchase_idempotent_and_frozen(foods):
    uid=user(foods); personal(foods,uid,price=None)
    # Select scoped personal milk, with an explicit consumed volume.
    p=ask(foods,uid,'喝了125ml牛奶');food=next(i for i in p['items'][0]['candidates'] if i['kind']=='personal')
    r=foods.patch(f'/api/v1/agent/actions/{p["action_id"]}',json={'user_id':uid,'revision':1,'items':[{'index':0,'food':{'kind':'personal','id':food['id']},'amount':125,'unit':'ml'}]})
    p=r.json();assert p['items'][0]['facts']['cost_cny'] is None
    old=p; p=price(foods,uid,p)
    assert p['items'][0]['facts']['cost_cny']==2.75
    assert foods.get(f'/api/v1/daily-summary/{uid}').json()['purchase_spend_cny']==0
    assert confirm(foods,uid,old).status_code==409
    saved=confirm(foods,uid,p);assert saved.status_code==200,saved.text
    receipt=saved.json();assert receipt['summary']['purchase_spend_cny']==0 and receipt['summary']['cost_cny']==2.75
    assert confirm(foods,uid,p).json()==receipt
    # A real purchase is deliberately different, confirmed, and not duplicated on retry.
    p=ask(foods,uid,'这盒牛奶10元，250ml');p=choose(foods,uid,p,kind='personal');p=price(foods,uid,p,price_cny=10,kind='purchase')
    saved=confirm(foods,uid,p);assert saved.status_code==200,saved.text
    assert saved.json()['summary']['purchase_spend_cny']==10
    assert confirm(foods,uid,p).json()['summary']['purchase_spend_cny']==10
    meals=foods.get('/api/v1/meals',params={'user_id':uid,'date':datetime.now(CHINA).date().isoformat()}).json()
    # Price action may require selecting personal candidate before committing.
    old_meal=next(m for m in meals if m['id']==receipt['items'][0]['meal_id'])
    r=foods.patch(f'/api/v1/meals/{old_meal["id"]}',json={'user_id':uid,'amount':250,'unit':'ml'})
    assert r.status_code==200,r.text
    assert r.json()['cost_cny']==float(Decimal(str(old_meal['cost_cny']))*2)


def test_pending_natural_price_draft_and_cancel(foods):
    uid=user(foods); p=prepare(foods,uid,'吃了两个鸡蛋')
    r=foods.post('/api/v1/agent/messages',json={'user_id':uid,'text':'这个鸡蛋一个1.5元','n_train':3,
        'message_id':'12345678-1234-4234-8234-123456789abc','context_action_id':p['action_id']})
    assert r.status_code==200,r.text
    p=r.json();assert p['items'][0]['price'] is None
    p=price(foods,uid,p,price_cny=1.5,basis_amount=1,basis_unit='个',unit_content=50,content_unit='g')
    assert p['items'][0]['facts']['cost_cny']==3
    assert foods.post(f'/api/v1/agent/actions/{p["action_id"]}/cancel',json={'user_id':uid}).status_code==200
    s=foods.get(f'/api/v1/daily-summary/{uid}').json();assert s['cost_cny']==0 and s['purchase_spend_cny']==0


def test_unknown_free_and_cross_user(foods):
    uid=user(foods);p=prepare(foods,uid,'吃了两个鸡蛋')
    p=price(foods,uid,p,price_cny=0,is_free=True,basis_unit='g',basis_amount=100)
    other=user(foods)
    assert confirm(foods,other,p).status_code==404
    saved=confirm(foods,uid,p);assert saved.status_code==200,saved.text
    assert saved.json()['summary']['cost_cny']==0


@pytest.mark.parametrize("text,unit",[("3元/个","个"),("15元/盒","盒")])
def test_bare_count_price_requires_explicit_content(text,unit):
    draft=parse_price(text)
    assert draft['basis_amount']=='1' and draft['basis_unit']==unit
    with pytest.raises(ValidationError):PriceInput.model_validate(draft)


def test_changed_reference_price_invalidates_pending_snapshot(foods):
    uid=user(foods);p=prepare(foods,uid,'吃了两个鸡蛋');p=price(foods,uid,p,price_cny=3,basis_unit='g',basis_amount=100)
    food_id=p['items'][0]['selected']['id']
    r=foods.post(f'/api/v1/foods/{food_id}/prices',json={'user_id':uid,'food_id':food_id,'price_cny':8,'package_weight':100,'unit':'g','is_free':False,'purchase_date':datetime.now(CHINA).date().isoformat()})
    assert r.status_code==201,r.text
    assert confirm(foods,uid,p).status_code==409
    assert foods.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal']==0


def test_last_agent_meal_prices_are_a_batch(foods):
    uid=user(foods);p=prepare(foods,uid,'两个鸡蛋和一根香蕉');confirm(foods,uid,p).raise_for_status()
    batch=ask(foods,uid,'帮我补充刚才那顿饭的价格')
    assert batch['operation']=='price' and len(batch['items'])==2,batch
    assert {i['food_name'] for i in batch['items']}=={i['food_name'] for i in p['items']}
    assert all(i['price'] is None for i in batch['items'])
    assert confirm(foods,uid,batch).status_code==422



def test_postgres_concurrent_purchase_confirmation():
    import os
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4
    from sqlalchemy import create_engine,select,func,delete
    from sqlalchemy.orm import Session
    from app.models import User,UserFood,FoodPrice,MealLog
    from app.schemas.api import UserCreate,UserFoodInput
    from app.schemas.agent import AgentMessage,ActionEdit,ActionConfirm
    from app.services import nutrition as service
    from app.services.agent import DietAgent
    from app.services.llm import FakeProvider
    url=os.getenv('TEST_DATABASE_URL')
    if not url:pytest.skip('real PostgreSQL required for locking/concurrency')
    engine=create_engine(url);uid=None
    try:
        with Session(engine) as db:
            u=service.create_user(db,UserCreate(sex='male',age=30,height_cm=175,current_weight_kg=70,goal='maintain',activity_level='moderate'));uid=u["id"]
            f=service.create_user_food(db,uid,UserFoodInput(name='并发测试牛奶',net_content=250,net_content_unit='ml',label_basis='per_100ml',label_source='synthetic fixture',data_confidence='verified',nutrients={'energy_kcal':60}))
            agent=DietAgent(db,'synthetic-concurrent-owner',FakeProvider())
            p=agent.message(AgentMessage(user_id=uid,text='喝了125ml并发测试牛奶',n_train=3,message_id=uuid4()))
            p=agent.edit(p.action_id,ActionEdit(user_id=uid,revision=p.revision,items=[{'index':0,'food':{'kind':'personal','id':f['id']},'amount':125,'unit':'ml','price':{'price_cny':5.5,'basis_amount':250,'basis_unit':'ml','kind':'purchase'}}]))
        def confirm_once(_):
            with Session(engine) as db:
                return DietAgent(db,'synthetic-concurrent-owner').confirm(p.action_id,ActionConfirm(user_id=uid,revision=p.revision,accept_estimated=True)).model_dump(mode='json')
        with ThreadPoolExecutor(max_workers=2) as pool:receipts=list(pool.map(confirm_once,range(2)))
        assert receipts[0]==receipts[1] and receipts[0]['summary']['purchase_spend_cny']==5.5
        with Session(engine) as db:
            assert db.scalar(select(func.count()).select_from(FoodPrice).where(FoodPrice.user_id==uid))==1
            assert db.scalar(select(func.count()).select_from(MealLog).where(MealLog.user_id==uid))==1
    finally:
        if uid:
            with Session(engine) as db:db.execute(delete(User).where(User.id==uid));db.commit()
        engine.dispose()


@pytest.mark.parametrize('text,amount,unit', [('3元/2个，每个50g','100','g'),('15元/盒，净含量250ml','250','ml'),('15元/2盒，每盒250ml','500','ml')])
def test_literal_per_unit_content_conversion(text,amount,unit):
    p=PriceInput.model_validate(parse_price(text))
    assert p.snapshot(unit)['amount']==amount


def test_multiple_packages_net_content_without_per_unit_is_ambiguous():
    with pytest.raises(ValidationError):PriceInput.model_validate(parse_price('15元/2盒，净含量250ml'))
