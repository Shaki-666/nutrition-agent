from io import BytesIO

from PIL import Image,ImageDraw,ImageFont,ImageFilter
from app.services.ocr import parse_label,recognize
from app.services.label_regions import OCRCell,split_regions,orientation_score


def cell(text,x,y,width=260):
    return OCRCell(text,.99,[[x,y],[x+width,y],[x+width,y+40],[x,y+40]])


def test_ingredients_only_explicit_heading_and_stop_at_metadata():
    for tail in ['生产地址：某市某路','NRV%','执行标准：GB123','此生产线也加工蛋类','储存方式：常温']:
        d=parse_label([('配料：水、',.99),('牛奶、白砂糖',.99),(tail,.99),('不应进入配料',.99)],'ingredients')
        assert d.ingredients=='水、牛奶、白砂糖' and d.confirmation_required
    for lines in [[('营养成分表 每100g',.99),('能量1000kJ NRV12%',.99)],
                  [('牛奶、白砂糖',.99)], [('配料：水、牛奶',.5)], [('配料',.99)], [('配料：水、',.99)]]:
        assert parse_label(lines,'ingredients').ingredients is None
    assert '配料区域' in parse_label([],'ingredients').warnings[0]


def test_geometry_separates_adjacent_columns_without_table_border():
    image=Image.new('RGB',(1200,550),'white')
    cells=[cell('配料：水、',30,30),cell('牛奶、白砂糖',30,85),cell('生产地址：测试路',30,160),
           cell('营养成分表 每100g',520,30,430),cell('蛋白质',520,100,140),cell('3g',700,100,80),
           cell('脂肪',520,160,140),cell('2g',700,160,80),cell('碳水化合物',520,220,170),cell('5g',700,220,80),
           cell('Na',520,280,100),cell('60mg',700,280,100)]
    class NoCrop:
        def recognize(self,image):raise AssertionError('No framed table expected')
    nutrition,ingredients,other,regions,_=split_regions(image,cells,NoCrop())
    d=parse_label(ingredients,'ingredients')
    assert d.ingredients=='水、牛奶、白砂糖'
    assert '生产地址' not in '\n'.join(t for t,_ in nutrition)
    assert parse_label(nutrition,'nutrition').nutrients.sodium_mg==60
    assert {r['kind'] for r in regions}=={'nutrition','ingredients','other'}


def test_orientation_prefers_heading_then_body_not_confidence_difference():
    upright=[cell('配料：水、',30,30,235),cell('牛奶、白砂糖',280,30)]
    reversed_cells=[cell('牛奶、白砂糖',30,30),cell('配料：水、',310,30,235)]
    assert orientation_score(upright)>orientation_score(reversed_cells)


def mixed_label():
    image=Image.new('RGB',(1500,1040),'#e1cc63');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',36)
    lines=['营养成分表','项目      每100g       NRV%', '能量      1148kJ      14%',
           '蛋白质     10.2g      17%','脂肪       1.3g        2%',
           '碳水化合物 50.0g       17%','膳食纤维    9.6g       38%','钠         183mg        9%']
    draw.rectangle((35,30,805,810),outline='black',width=5)
    for i,text in enumerate(lines):draw.text((55,55+i*88),text,fill='black',font=font)
    for i,text in enumerate(['配料：水、牛奶、','白砂糖、食用盐。','生产地址：测试路123号','电话：123456789','储存方式：常温']):
        draw.text((880,55+i*88),text,fill='black',font=font)
    return image


def test_real_local_ocr_rotated_mixed_columns():
    image=mixed_label().rotate(90,expand=True);out=BytesIO();image.save(out,format='PNG')
    d=recognize(out.getvalue(),'image/png','nutrition')
    assert d.label_basis=='per_100g' and d.quality=='complete',d.model_dump()
    assert d.nutrients.energy_kcal==274.38 and d.nutrients.protein_g==10.2
    assert d.nutrients.carbohydrate_g==50 and d.nutrients.fat_g==1.3
    assert d.nutrients.fiber_g==9.6 and d.nutrients.sodium_mg==183
    assert d.ingredients and '牛奶' in d.ingredients and '生产地址' not in d.ingredients and 'NRV' not in d.ingredients
    assert 'table_perspective_correction' in d.preprocessing


def test_real_local_ocr_blurred_label_keeps_unknown_and_requests_review():
    image=mixed_label().filter(ImageFilter.GaussianBlur(16))
    out=BytesIO();image.save(out,format='PNG')
    draft=recognize(out.getvalue(),'image/png','nutrition')
    assert draft.quality=='not_found' and draft.confirmation_required
    assert all(value is None for value in draft.nutrients.model_dump().values())
    assert draft.ingredients is None
    assert any('识别不完整，请手动确认' in warning for warning in draft.warnings)
