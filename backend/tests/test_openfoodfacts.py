import httpx
import pytest
from app.services.openfoodfacts import OpenFoodFactsProvider
from test_agent import agent_client,user
import app.api.recognition as route

CODE='5901234123457'


def provider(product=None,status=200):
    calls=[]
    def handler(request):
        calls.append(request)
        return httpx.Response(status,json={'status':'success','product':product or {'code':CODE,'product_name':'合成外部商品','product_type':'food'}})
    return OpenFoodFactsProvider(transport=httpx.MockTransport(handler)),calls


def test_identity_package_only_no_nutrition_or_price():
    p,calls=provider({'code':CODE,'product_name_zh':'合成牛奶','brands_hierarchy':['zh:合成品牌'],
        'quantity':'0.25L','last_modified_t':1700000000,'nutriments':{'energy-kcal_100g':123}})
    draft=p.lookup(CODE)[0]
    assert draft.name=='合成牛奶' and draft.brand=='合成品牌'
    assert draft.net_content==250 and draft.net_content_unit=='ml'
    assert all(v is None for v in draft.nutrients_per_100.model_dump().values())
    assert draft.confirmation_required and draft.retrieved_at and draft.source_modified_at
    r=calls[0]
    assert str(r.url).startswith('https://world.openfoodfacts.org/api/v3.6/product/'+CODE)
    assert 'Authorization' not in r.headers and 'NutritionAgent/' in r.headers['User-Agent']
    assert 'user_id' not in r.url.params and 'nutriments' not in r.url.params['fields']


def test_unknown_units_and_raw_brands_are_not_guessed():
    p,_=provider({'code':CODE,'product_name':'合成测试','brands':'unverified raw debug string','quantity':'16 x 50g'})
    draft=p.lookup(CODE)[0]
    assert draft.net_content is None and draft.net_content_unit is None and draft.brand is None
    assert draft.specification=='16 x 50g'
    p,_=provider(status=404)
    assert p.lookup(CODE)==[]


@pytest.mark.parametrize('product',[{'code':'6973375020369'},{'code':CODE,'obsolete':'on'},
    {'code':CODE,'product_type':'beauty'},{'code':'not-a-barcode'}])
def test_invalid_external_product_rejected(product):
    p,_=provider(product)
    with pytest.raises(ValueError):p.lookup(CODE)


def test_timeout_rate_limit_and_user_opt_in(agent_client,monkeypatch):
    c=agent_client;uid=user(c);p,calls=provider()
    monkeypatch.setattr(route,'OpenFoodFactsProvider',lambda:p)
    url=f'/api/v1/recognition/barcodes/{CODE}'
    disabled=c.get(url,params={'user_id':uid}).json()
    assert disabled['status']=='not_found' and calls==[]
    enabled=c.get(url,params={'user_id':uid,'allow_external':True}).json()
    assert enabled['status']=='matched_external' and len(calls)==1
    assert c.get(f'/api/v1/users/{uid}/foods').json()==[]
    limited,_=provider(status=429)
    monkeypatch.setattr(route,'OpenFoodFactsProvider',lambda:limited)
    assert c.get(url,params={'user_id':uid,'allow_external':True}).json()['checks'][-1]['status']=='unavailable'
    def fail(request):raise httpx.ReadTimeout('Synthetic timeout')
    timeout=OpenFoodFactsProvider(transport=httpx.MockTransport(fail))
    monkeypatch.setattr(route,'OpenFoodFactsProvider',lambda:timeout)
    result=c.get(url,params={'user_id':uid,'allow_external':True}).json()
    assert result['external_products']==[] and result['status']=='not_found'


def test_personal_hit_never_calls_external(agent_client,monkeypatch):
    c=agent_client;uid=user(c);p,calls=provider()
    monkeypatch.setattr(route,'OpenFoodFactsProvider',lambda:p)
    c.post(f'/api/v1/users/{uid}/foods',json={'name':'合成个人优先','barcode':CODE,'net_content':100,
        'net_content_unit':'g','label_basis':'per_100g','label_source':'synthetic fixture',
        'data_confidence':'verified','nutrients':{}})
    result=c.get(f'/api/v1/recognition/barcodes/{CODE}',params={'user_id':uid,'allow_external':True}).json()
    assert result['status']=='matched_personal' and calls==[]


def test_redirect_and_oversized_response_cannot_be_imported():
    redirect=OpenFoodFactsProvider(transport=httpx.MockTransport(lambda r:httpx.Response(302,headers={'Location':'http://127.0.0.1/private'})))
    with pytest.raises(httpx.HTTPStatusError):redirect.lookup(CODE)
    huge=OpenFoodFactsProvider(transport=httpx.MockTransport(lambda r:httpx.Response(200,content=b'x'*524289)))
    with pytest.raises(ValueError):huge.lookup(CODE)


def test_cached_response_retains_actual_fetch_time(monkeypatch):
    import app.services.openfoodfacts as service
    service._cached_request.cache_clear()
    calls=[]
    def fetch(barcode,environment):
        calls.append(barcode)
        return {'product':{'code':barcode,'product_name':'合成缓存测试'}}
    monkeypatch.setattr(service,'_request',fetch)
    try:
        first=OpenFoodFactsProvider().lookup(CODE)[0]
        second=OpenFoodFactsProvider().lookup(CODE)[0]
        assert calls==[CODE] and first.retrieved_at==second.retrieved_at
    finally:service._cached_request.cache_clear()
