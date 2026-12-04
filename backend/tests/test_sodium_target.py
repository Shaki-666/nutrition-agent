"""Custom sodium targets reuse confirmed preference actions and real PostgreSQL."""
from uuid import uuid4
import pytest
from test_agent import agent_client, user, confirm, ask
from test_planning import preferences
from test_sodium import food, meal, summary
from app.services.llm import FakeProvider


def prefs(c,uid):return c.get('/api/v1/planning/preferences',params={'user_id':uid}).json()


@pytest.mark.parametrize('text,target',[
    ('帮我把每天钠摄入目标改成1500mg',1500),
    ('我的每天钠控制在1200毫克',1200),
    ('把每日钠目标调整到300mg',300),
    ('帮我把钠目标设为5000毫克',5000),
])
def test_natural_target_preview_cancel_confirm(agent_client,monkeypatch,text,target):
    c=agent_client;uid=user(c)
    def forbidden(*args):raise AssertionError('Target settings cannot depend on model-generated amounts')
    monkeypatch.setattr(FakeProvider,'interpret',forbidden)
    before=prefs(c,uid);assert before['preferences']['sodium_target_mg']==2000 and not before['preferences']['sodium_tracking_enabled']
    preview=ask(c,uid,text)
    assert preview['operation']=='diet_preferences' and preview['state']=='READY_TO_COMMIT'
    assert preview['planning_mutation']['previous_sodium_target_mg']==2000
    assert preview['planning_mutation']['preferences']['sodium_target_mg']==target
    assert prefs(c,uid)==before and summary(c,uid)['energy_kcal']==0
    assert c.post(f'/api/v1/agent/actions/{preview["action_id"]}/cancel',json={'user_id':uid}).status_code==200
    assert prefs(c,uid)==before
    preview=ask(c,uid,text)
    assert confirm(c,uid,preview).status_code==200
    assert confirm(c,uid,preview).status_code==200
    after=prefs(c,uid)
    assert after['preferences']['sodium_target_mg']==target and after['preferences']['sodium_tracking_enabled'] is False
    assert after['revision']==1 and summary(c,uid)['sodium_target_mg'] is None


@pytest.mark.parametrize('text',[
    '把每日钠目标改成299mg','把每日钠目标改成5001mg','把每日钠目标改成-1500mg',
    '把每日钠目标改成1500.5mg','把每日钠目标改成1500','把每日钠目标从2000mg改成1500mg',
])
def test_invalid_or_ambiguous_targets_do_not_save(agent_client,text):
    c=agent_client;uid=user(c);before=prefs(c,uid)
    r=c.post('/api/v1/agent/messages',json={'user_id':uid,'n_train':3,'message_id':str(uuid4()),'text':text})
    assert r.status_code==422 and '钠目标' in r.json()['detail']
    assert prefs(c,uid)==before


def test_confirmed_target_changes_progress_not_nutrition(agent_client):
    c=agent_client;uid=user(c);other=user(c)
    meal(c,uid,food(c,uid),250)
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=True,sodium_target_mg=1500)).status_code==200
    before=summary(c,uid);assert before['sodium_mg']==150 and before['sodium_target_mg']==1500
    reply=ask(c,uid,'今天钠多少？');assert '10%' in reply['reply']
    one=ask(c,uid,'帮我把每日钠目标改成1200mg')
    stale=ask(c,uid,'帮我把每日钠目标改成1000mg')
    assert confirm(c,uid,one).status_code==200
    assert confirm(c,uid,stale).status_code==409
    after=summary(c,uid);assert after['sodium_target_mg']==1200
    assert {k:v for k,v in after.items() if k!='sodium_target_mg'}=={k:v for k,v in before.items() if k!='sodium_target_mg'}
    assert prefs(c,other)['preferences']['sodium_target_mg']==2000
    assert '12.5%' in ask(c,uid,'今天钠摄入多少？')['reply']
    assert confirm(c,uid,preferences(c,uid,sodium_tracking_enabled=False,sodium_target_mg=1200)).status_code==200
    assert summary(c,uid)['sodium_target_mg'] is None and prefs(c,uid)['preferences']['sodium_target_mg']==1200


@pytest.mark.parametrize('value',[None,'1500',1500.5,0,-1,5001])
def test_preference_schema_rejects_invalid_target(agent_client,value):
    c=agent_client;uid=user(c);current=prefs(c,uid);values=current['preferences'];values['sodium_target_mg']=value
    r=c.post('/api/v1/planning/preferences/preview',json={'user_id':uid,'message_id':str(uuid4()),'revision':0,'preferences':values})
    assert r.status_code==422 and prefs(c,uid)['revision']==0
