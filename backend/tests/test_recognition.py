from io import BytesIO
from pathlib import Path
import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services.ocr import parse_label, recognize, MAX_BYTES
from test_agent import agent_client, user


@pytest.mark.parametrize('basis,expected',[('每100g','per_100g'),('每100ml','per_100ml'),('每份30g','per_serving')])
def test_label_units_nrv_and_unknown(basis,expected):
    d=parse_label([(basis,.99),('净含量500g',.99),('能量1000kJ 12%',.99),('蛋白质3.5g 6%',.7),('钠25%',.99),('钙100mg 13%',.99)],'nutrition')
    assert d.label_basis==expected and d.nutrients.energy_kcal==239.01
    assert d.nutrients.protein_g==3.5 and d.nutrients.sodium_mg is None and d.nutrients.fat_g is None
    assert d.other_nutrients['钙'].value==100
    assert d.confidence['protein_g']==.7 and d.confirmation_required
    if expected=='per_serving':assert d.serving_size==30 and d.serving_unit=='g'


def test_ambiguous_label_keeps_null():
    d=parse_label([('每100g 每份30g',.99),('蛋白质3g',.99)],'nutrition')
    assert d.label_basis is None and d.nutrients.protein_g is None
    d=parse_label([('每份',.99),('能量100kcal',.99)],'nutrition')
    assert d.serving_size is None and d.warnings
    d=parse_label([('配料：水、牛奶、白砂糖、大豆',.99)],'ingredients')
    assert d.ingredients=='水、牛奶、白砂糖、大豆' and d.nutrients.energy_kcal is None


def image_bytes(lines):
    im=Image.new('RGB',(1050,len(lines)*90+70),'white');draw=ImageDraw.Draw(im)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',42)
    for i,line in enumerate(lines):draw.text((40,30+i*90),line,fill='black',font=font)
    out=BytesIO();im.save(out,format='PNG');return out.getvalue()


def test_actual_local_ocr():
    data=image_bytes(['食品名称：合成测试牛奶','营养成分表 每100ml','净含量250ml','能量250kJ 3%','蛋白质3.0g 5%','脂肪3.0g 5%','碳水化合物5.0g 2%','钠60mg 3%'])
    d=recognize(data,'image/png','nutrition')
    assert d.provider=='rapidocr-local' and d.label_basis=='per_100ml',d.model_dump()
    assert d.nutrients.energy_kcal==59.75 and d.nutrients.protein_g==3 and d.net_content==250,d.model_dump()
    assert d.nutrients.sodium_mg==60 and d.confirmation_required


def test_actual_barcode_decode():
    import zxingcpp
    out=BytesIO();Image.fromarray(zxingcpp.write_barcode(zxingcpp.BarcodeFormat.EAN13,'5901234123457',width=800,height=300)).save(out,format='PNG')
    d=recognize(out.getvalue(),'image/png','barcode')
    assert d.barcode=='5901234123457' and d.nutrients.energy_kcal is None


def test_upload_security_and_no_write(agent_client):
    c=agent_client;uid=user(c)
    route='/api/v1/recognition/images'
    data=image_bytes(['配料：水、牛奶、白砂糖'])
    r=c.post(route,data={'kind':'ingredients'},files={'file':('../escape.png',data,'image/png')});assert r.status_code==200,r.text
    assert '牛奶' in r.json()['ingredients']
    assert c.get(f'/api/v1/users/{uid}/foods').json()==[]
    for content,mime in [(b'<svg>bad</svg>','image/svg+xml'),(b'not a picture','image/png')]:
        assert c.post(route,data={'kind':'nutrition'},files={'file':('x.png',content,mime)}).status_code==422
    assert c.post(route,data={'kind':'nutrition'},files={'file':('x.png',b'x'*(MAX_BYTES+70000),'image/png')}).status_code==413
    assert c.post(route,data={'kind':'nutrition'},files={'file':('x.png',data,'image/png')},headers={'Authorization':'Bearer wrong-test-value'}).status_code==401
    huge=Image.new('1',(4000,4000));out=BytesIO();huge.save(out,format='PNG')
    assert c.post(route,data={'kind':'nutrition'},files={'file':('x.png',out.getvalue(),'image/png')}).status_code==422
    assert c.post(route,data={'kind':'other'},files={'file':('x.png',data,'image/png')}).status_code==422


def test_scoped_barcode_and_saved_label(agent_client):
    c=agent_client;uid=user(c);other=user(c)
    body={'name':'合成条码食品','barcode':'5901234123457','net_content':30,'net_content_unit':'g','label_basis':'per_serving',
        'serving_size':30,'serving_unit':'g','label_source':'合成标签，用户核对','data_confidence':'estimated',
        'nutrients':{'protein_g':3,'energy_kcal':0},'ingredients':'水、牛奶、白砂糖',
        'label_text':'每份30g 蛋白质3g','other_nutrients':{'钙':{'value':30,'unit':'mg'}}}
    r=c.post(f'/api/v1/users/{uid}/foods',json=body);assert r.status_code==201,r.text
    f=r.json();assert f['nutrients_per_100']['protein_g']==10 and f['nutrients_per_100']['fat_g'] is None
    assert float(f['other_nutrients']['钙']['value'])==100 and f['ingredients']==body['ingredients']
    own=c.get('/api/v1/agent/foods',params={'user_id':uid,'q':body['barcode']}).json()
    strangers=c.get('/api/v1/agent/foods',params={'user_id':other,'q':body['barcode']}).json()
    assert len(own)==1 and own[0]['id']==f['id'] and strangers==[]


@pytest.mark.parametrize('barcode,format_name',[('5901234123457','EAN13'),('042100005264','UPCA')])
def test_barcode_checksum_and_formats(barcode,format_name):
    import zxingcpp
    image=zxingcpp.write_barcode(getattr(zxingcpp.BarcodeFormat,format_name),barcode,width=800,height=300)
    out=BytesIO();Image.fromarray(image).save(out,format='PNG')
    d=recognize(out.getvalue(),'image/png','barcode')
    # An engine can normalize a UPC-A as EAN-13 with a leading zero.
    assert d.barcode in (barcode,'0'+barcode)


def test_false_label_and_ml_density_are_not_guessed():
    d=parse_label([('配料 牛奶、糖',.99),('蛋白质 6%',.99)],'nutrition')
    assert d.label_basis is None and d.nutrients.protein_g is None and d.net_content is None



def test_fat_subtypes_and_low_confidence_minerals():
    d=parse_label([('每100g',.99),('反式脂肪0g',.99),('饱和脂肪1g',.99),('钙100mg',.5)],'nutrition')
    assert d.nutrients.fat_g is None and d.confidence['钙']==.5
    assert any('钙识别置信度' in w for w in d.warnings)



def test_h5_auth_and_upload_limits_keep_cors_headers(agent_client):
    route='/api/v1/recognition/images';origin={'Origin':'http://127.0.0.1:5173'}
    r=agent_client.post(route,data={'kind':'nutrition'},files={'file':('x.png',b'fake','image/png')},headers={**origin,'Authorization':'Bearer invalid-test-token'})
    assert r.status_code==401 and r.headers.get('access-control-allow-origin')==origin['Origin']
    r=agent_client.post(route,data={'kind':'nutrition'},files={'file':('x.png',b'x'*(MAX_BYTES+70000),'image/png')},headers=origin)
    assert r.status_code==413 and r.headers.get('access-control-allow-origin')==origin['Origin']
