import json
import httpx
import pytest
from app.schemas.agent import IntentPlan
from app.services.llm import DeepSeekProvider, ProviderError

@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv('DEEPSEEK_API_KEY','synthetic-private-provider-value')
    monkeypatch.setenv('DEEPSEEK_MODEL','test-model')
    monkeypatch.setattr('app.services.llm.time.sleep',lambda _:None)
    return DeepSeekProvider()

def response(content='{"intent":"summary"}',status=200,finish='stop'):
    return httpx.Response(status,json={'choices':[{'finish_reason':finish,'message':{'content':content}}]},request=httpx.Request('POST','https://api.deepseek.com/chat/completions'))

@pytest.mark.parametrize('failure,code',[(response(''), 'provider_empty'),(response('{'), 'provider_schema'),(response('{"intent":"create","foods":[]}'),'provider_schema'),(response(status=429),'provider_rate_limit'),(response(status=503),'provider_http'),(response(finish='length'),'provider_incomplete')])
def test_safe_retry_then_success(provider,monkeypatch,failure,code,caplog):
    calls=[]
    def post(*args,**kwargs):
        calls.append(kwargs)
        return failure if len(calls)==1 else response()
    monkeypatch.setattr('app.services.llm.httpx.post',post)
    assert provider.interpret('今天吃了多少蛋白质').intent=='summary'
    assert len(calls)==2 and calls[0]['json']==calls[1]['json']
    assert code in caplog.text
    assert 'synthetic-private-provider-value' not in caplog.text
    assert '今天吃了多少' not in caplog.text

@pytest.mark.parametrize('status',[400,401,403])
def test_configuration_error_does_not_retry(provider,monkeypatch,status):
    calls=[]
    monkeypatch.setattr('app.services.llm.httpx.post',lambda *a,**kw:(calls.append(1) or response(status=status)))
    with pytest.raises(ProviderError):provider.interpret('question')
    assert len(calls)==1

def test_timeout_and_schema_have_bounded_attempts(provider,monkeypatch,caplog):
    calls=[]
    def post(*a,**kw):
        calls.append(1)
        raise httpx.ReadTimeout('sensitive body/key that must never be printed')
    monkeypatch.setattr('app.services.llm.httpx.post',post)
    with pytest.raises(ProviderError) as error:provider.interpret('private question')
    assert error.value.code=='provider_timeout' and len(calls)==2
    assert 'sensitive body' not in caplog.text and 'private question' not in caplog.text

def test_validation_diagnostics_never_include_sensitive_response(provider,monkeypatch,caplog):
    secret='private-health-details'
    monkeypatch.setattr('app.services.llm.httpx.post',lambda *a,**kw:response(json.dumps({'intent':'summary','extra':secret})))
    with pytest.raises(ProviderError) as error:provider.interpret('private user input')
    assert error.value.code=='provider_schema'
    assert 'extra_forbidden' in caplog.text
    assert secret not in caplog.text and 'private user input' not in caplog.text


def test_long_retry_after_waits_for_explicit_user_retry(provider,monkeypatch):
    calls=[]
    limited=response(status=429)
    limited.headers['Retry-After']='60'
    monkeypatch.setattr('app.services.llm.httpx.post',lambda *a,**kw:(calls.append(1) or limited))
    with pytest.raises(ProviderError) as error:provider.interpret('question')
    assert error.value.code=='provider_rate_limit' and len(calls)==1


def test_non_string_provider_content_is_bounded(provider,monkeypatch):
    calls=[]
    monkeypatch.setattr('app.services.llm.httpx.post',lambda *a,**kw:(calls.append(1) or response(content={'unexpected':'shape'})))
    with pytest.raises(ProviderError) as error:provider.interpret('question')
    assert error.value.code=='provider_json' and len(calls)==2
