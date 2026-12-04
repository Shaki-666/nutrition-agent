from uuid import uuid4
import pytest
from app.db.session import get_session
from app.main import app
from app.services.barcode import BarcodeService, ExternalProductDraft, aliases
from test_agent import agent_client, user

CODE='5901234123457'


def personal(c,uid,code=CODE):
    r=c.post(f'/api/v1/users/{uid}/foods',json={'name':'合成条码个人食品','barcode':code,
        'net_content':250,'net_content_unit':'ml','label_basis':'per_100ml','label_source':'project-authored fixture',
        'data_confidence':'verified','nutrients':{'energy_kcal':0,'protein_g':None,'sodium_mg':60}})
    assert r.status_code==201,r.text
    return r.json()


def lookup(c,uid,code=CODE):
    r=c.get(f'/api/v1/recognition/barcodes/{code}',params={'user_id':uid})
    assert r.status_code==200,r.text
    return r.json()


def public(c):
    r=c.post('/api/v1/foods',json={'name':'合成公共条码测试'+str(uuid4()),'barcode':CODE,
        'canonical_name':'合成公共测试','source':'project-authored fixture','source_license':'CC0 1.0',
        'data_confidence':'verified','nutrients_per_100g':{'energy_kcal':100,'protein_g':2}})
    assert r.status_code==201,r.text
    return r.json()


def test_priority_scope_deleted_null_and_zero(agent_client):
    c=agent_client;uid=user(c);other=user(c);pub=public(c);own=personal(c,uid)
    a=lookup(c,uid)
    assert a['status']=='matched_personal' and [x['id'] for x in a['candidates']]==[own['id']]
    assert a['checks'][1:]==[{'source':'local_public','status':'not_queried'},{'source':'external','status':'not_queried'}]
    f=a['candidates'][0]
    assert f['nutrients_per_100']['energy_kcal']==0 and f['nutrients_per_100']['protein_g'] is None
    assert f['price_cny'] is None and a['confirmation_required']
    b=lookup(c,other)
    assert b['status']=='matched_public' and b['candidates'][0]['id']==pub['id']
    assert c.delete(f'/api/v1/users/{uid}/foods/{own["id"]}').status_code==204
    assert lookup(c,uid)['status']=='matched_public'


def test_miss_and_equivalent_upca(agent_client):
    c=agent_client;uid=user(c)
    missed=lookup(c,uid,'6973375020369')
    assert missed['status']=='not_found' and missed['candidates']==[] and missed['external_products']==[]
    assert missed['checks'][-1]['status']=='not_configured'
    assert c.get(f'/api/v1/users/{uid}/foods').json()==[]
    own=personal(c,uid,'0042100005264')
    assert lookup(c,uid,'042100005264')['candidates'][0]['id']==own['id']
    assert c.get(f'/api/v1/recognition/barcodes/5901234123458',params={'user_id':uid}).status_code==422
    assert c.get(f'/api/v1/recognition/barcodes/{CODE}',params={'user_id':uid},headers={'Authorization':'Bearer incorrect-test'}).status_code==401


@pytest.mark.parametrize('value',['123','ABC1234567890','１２３４５６７８９０１２３','5901234123458'])
def test_invalid_barcode(value):
    with pytest.raises(ValueError):aliases(value)


def test_external_is_optional_validated_and_never_a_write(agent_client):
    c=agent_client;uid=user(c);session=next(app.dependency_overrides[get_session]())
    class External:
        def lookup(self,barcode):
            return [ExternalProductDraft(barcode=barcode,name='合成外部草稿',source='fake-test-source',
                source_license='test-only',source_reference='https://example.org/product/'+barcode)]
    draft=BarcodeService(session,uid,External()).lookup(CODE)
    assert draft.status=='matched_external' and draft.external_products[0].nutrients_per_100.energy_kcal is None
    assert c.get(f'/api/v1/users/{uid}/foods').json()==[]
    class Incorrect:
        def lookup(self,barcode):return External().lookup('6973375020369')
    bad=BarcodeService(session,uid,Incorrect()).lookup(CODE)
    assert bad.status=='not_found' and bad.external_products==[] and bad.checks[-1].status=='unavailable'
    class Offline:
        def lookup(self,barcode):raise TimeoutError('test-only')
    assert BarcodeService(session,uid,Offline()).lookup(CODE).checks[-1].status=='unavailable'
