from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
from uuid import uuid4
import pytest
from sqlalchemy import create_engine,text
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import get_session
from app.models import Base
from app.services.nutrition import CHINA
from test_planning import create_food,plan,preferences,combo
from test_agent import user,confirm


@pytest.fixture
def concurrent_client(monkeypatch):
    url=os.getenv('TEST_DATABASE_URL')
    if not url:pytest.skip('real PostgreSQL required for concurrent transaction test')
    administration=create_engine(url);schema='phase32_test_'+uuid4().hex
    with administration.begin() as connection:connection.execute(text('CREATE SCHEMA '+schema))
    engine=create_engine(url,connect_args={'options':'-csearch_path='+schema})
    assert engine.dialect.name=='postgresql'
    # The migration contract is tested separately. Isolate committed race fixtures from personal data.
    Base.metadata.create_all(engine)
    def session():
        with Session(engine) as s:yield s
    app.dependency_overrides[get_session]=session
    monkeypatch.setenv('NUTRITION_API_TOKEN','synthetic-concurrency-marker')
    try:
        with TestClient(app) as client:
            client.headers['Authorization']='Bearer synthetic-concurrency-marker'
            yield client
    finally:
        app.dependency_overrides.clear();engine.dispose()
        with administration.begin() as connection:connection.execute(text('DROP SCHEMA '+schema+' CASCADE'))
        administration.dispose()


def race(function):
    from threading import Barrier
    gate=Barrier(2)
    def run(_):gate.wait();return function()
    with ThreadPoolExecutor(max_workers=2) as pool:return list(pool.map(run,range(2)))


def test_parallel_confirmation_one_meal_and_receipt(concurrent_client):
    c=concurrent_client;uid=user(c);create_food(c,uid);p=plan(c,uid)
    outcomes=race(lambda:confirm(c,uid,p))
    assert [r.status_code for r in outcomes]==[200,200]
    assert outcomes[0].json()==outcomes[1].json()
    meals=c.get('/api/v1/meals',params=dict(user_id=uid,date=p['date'])).json()
    assert len(meals)==len(p['items'])


def test_parallel_preference_revisions_one_wins(concurrent_client):
    c=concurrent_client;uid=user(c)
    p=preferences(c,uid,allergy_terms=['乳']);q=preferences(c,uid,allergy_terms=['蛋'])
    previews=iter([p,q])
    # Thread-safe iterator gives one distinct draft per invocation.
    outcomes=race(lambda:confirm(c,uid,next(previews)))
    assert sorted(r.status_code for r in outcomes)==[200,409]
    assert c.get('/api/v1/planning/preferences',params=dict(user_id=uid)).json()['revision']==1


def test_parallel_template_receipt_not_two_templates(concurrent_client):
    c=concurrent_client;uid=user(c);food=create_food(c,uid);p=combo(c,uid,food)
    outcomes=race(lambda:confirm(c,uid,p));assert all(r.status_code==200 for r in outcomes)
    assert len(c.get('/api/v1/planning/combinations',params=dict(user_id=uid)).json())==1
    assert c.get(f'/api/v1/daily-summary/{uid}').json()['energy_kcal']==0
