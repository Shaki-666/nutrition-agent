"""Rebuild the reviewed local subset from official USDA archives, offline."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ARCHIVES = {
    'sr': ('FoodData_Central_sr_legacy_food_json_2018-04.zip', '2018-04', '0fe8ae486a2c8eb42cb96413f058deb51863a46c8fb8eeb4b1fb45006dd338ef'),
    'survey': ('FoodData_Central_survey_food_json_2024-10-31.zip', '2024-10-31', 'dfb06ae7ddc397ccd570b91c14b75438ab2ba39f64f22d321f61d4a52a77f3eb'),
    'foundation': ('FoodData_Central_foundation_food_json_2026-04-30.zip', '2026-04-30', '186e988ec542e913f51ef62b86a47758e8cdd0d1dc3889e7b055581f3c09c77a'),
}
# Chinese names describe the actual reference, not every recipe in that category.
SELECTION = [
    ('sr', 171077, '鸡胸肉（去皮，生）', ['鸡胸肉', '去皮鸡胸肉'], False),
    ('sr', 171477, '鸡胸肉（去皮，烤熟）', ['烤鸡胸肉', '熟鸡胸肉'], False),
    ('sr', 172173, '牛肉（西冷盖部，去脂瘦肉，生）', ['牛肉', '瘦牛肉'], False),
    ('sr', 174030, '牛肉（绞肉，90%瘦肉，生）', ['牛肉糜', '绞牛肉'], False),
    ('sr', 168249, '猪肉（里脊，去脂瘦肉，生）', ['猪肉', '猪里脊', '瘦猪肉'], False),
    ('sr', 168312, '猪肉（里脊，含脂肪，生）', ['含脂猪里脊'], False),
    ('sr', 175176, '鱼肉（罗非鱼，生）', ['鱼肉', '罗非鱼'], False),
    ('sr', 173686, '鱼肉（野生大西洋鲑鱼，生）', ['鲑鱼', '三文鱼'], False),
    ('sr', 175179, '虾（生，参考可食部分）', ['虾', '虾仁'], False),
    ('survey', 2708352, '面条（熟，FNDDS综合参考）', ['面条', '熟面条'], False),
    ('sr', 168482, '红薯（生）', ['红薯', '番薯', '甘薯'], False),
    ('sr', 169999, '玉米（甜黄玉米，水煮，无加盐）', ['玉米', '甜玉米'], False),
    ('foundation', 321360, '圣女果（小番茄参考：葡萄番茄，生）', ['圣女果', '小番茄', '葡萄番茄'], True),
    ('sr', 170457, '西红柿（红熟番茄，生）', ['西红柿', '番茄'], False),
    ('sr', 171688, '苹果（带皮，生）', ['苹果', '带皮苹果'], False),
    ('sr', 169249, '生菜（绿叶，生）', ['生菜', '绿叶生菜'], False),
    ('sr', 171284, '酸奶（原味，全脂）', ['酸奶', '原味酸奶'], False),
]
NUTRIENTS = {'energy_kcal': (1008, 'kcal'), 'protein_g': (1003, 'g'),
    'carbohydrate_g': (1005, 'g'), 'fat_g': (1004, 'g'), 'fiber_g': (1079, 'g'), 'sodium_mg': (1093, 'mg')}


def extract(archive_dir):
    indexes, sources = {}, []
    for key, (filename, version, expected_hash) in ARCHIVES.items():
        content = (archive_dir / (key + '.zip')).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected_hash:
            raise ValueError('Archive changed: review the source before rebuilding ' + key)
        with zipfile.ZipFile(archive_dir / (key + '.zip')) as archive:
            data = json.loads(archive.read(next(name for name in archive.namelist() if name.endswith('.json'))))
        indexes[key] = {food['fdcId']: food for food in next(v for v in data.values() if isinstance(v, list)) if food}
        sources.append({'key': key, 'url': 'https://fdc.nal.usda.gov/fdc-datasets/' + filename, 'version': version,
            'sha256': expected_hash, 'license': 'CC0 1.0', 'retrieved_on': '2026-10-14'})
    foods = []
    for dataset, fdc_id, name, aliases, approximate_reference in SELECTION:
        raw = indexes[dataset][fdc_id]
        values, evidence = {}, {}
        for field, (nutrient_id, unit) in NUTRIENTS.items():
            rows = [row for row in raw['foodNutrients'] if row['nutrient']['id'] == nutrient_id and row.get('amount') is not None]
            if len(rows) > 1 or (rows and rows[0]['nutrient']['unitName'].lower() != unit):
                raise ValueError('Ambiguous nutrient or unit in FDC ' + str(fdc_id))
            values[field] = rows[0]['amount'] if rows else None
            if rows:
                evidence[field] = {'nutrient_id': nutrient_id, 'unit': unit, 'amount_per_100g': rows[0]['amount']}
        confidence = 'estimated' if approximate_reference else 'verified'
        foods.append({'name': name, 'canonical_name': 'usda-fdc-' + str(fdc_id),
            'source': 'USDA FoodData Central ' + dataset + ' ' + ARCHIVES[dataset][1],
            'source_license': 'CC0 1.0', 'source_reference': f'https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients',
            'data_confidence': confidence, 'nutrients_per_100g': values, 'aliases': aliases, 'portions': [],
            'nutrient_provenance': {field: {'source': f'USDA FDC {fdc_id} ({dataset})', 'confidence': confidence,
                'is_estimated': approximate_reference} for field, value in values.items() if value is not None},
            'upstream': {'fdc_id': fdc_id, 'dataset': dataset, 'description': raw['description'],
                'approximate_food_reference': approximate_reference, 'nutrients': evidence}})
    # Name coverage only: no matching licensed nutrient record was obtained for mantou.
    foods.append({'name': '馒头（营养数据待补充）', 'canonical_name': 'local-unverified-mantou-v1',
        'source': '待补充：未取得匹配的授权营养数据', 'source_license': None, 'source_reference': None,
        'data_confidence': 'estimated', 'nutrients_per_100g': {key: None for key in NUTRIENTS},
        'aliases': ['馒头', '白馒头'], 'portions': [], 'nutrient_provenance': {}, 'upstream': None})
    return {'catalog_version': 'common-foods-v1', 'basis': 'per_100g_edible_portion', 'sources': sources, 'foods': foods}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive_dir', type=Path, help='Directory containing sr.zip, survey.zip, foundation.zip')
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'database/catalogs/common_foods_v1.json')
    args = parser.parse_args()
    data = extract(args.archive_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Extracted {len(data["foods"])} reviewed entries; absent nutrients remain null')
