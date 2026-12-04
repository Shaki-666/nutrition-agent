"""Import reviewed source-backed foods using the existing food service/schema."""
import json
from pathlib import Path

from app.repositories.store import Repository
from app.schemas.api import FoodCreate
from app.services import nutrition

CATALOG = Path(__file__).resolve().parents[3] / 'database/catalogs/common_foods_v1.json'


def load_catalog(path=CATALOG):
    data = json.loads(path.read_text(encoding='utf-8'))
    if data['basis'] != 'per_100g_edible_portion':
        raise ValueError('Public food reference basis must be explicit')
    foods = [FoodCreate.model_validate(row) for row in data['foods']]
    if len({food.canonical_name for food in foods}) != len(foods):
        raise ValueError('Duplicate catalog identity')
    for row, food in zip(data['foods'], foods):
        known = {key: value for key, value in food.nutrients_per_100g.model_dump().items() if value is not None}
        if known:
            upstream = row.get('upstream') or {}
            if food.source_license != 'CC0 1.0' or set(known) != set(upstream.get('nutrients', {})):
                raise ValueError('Known nutrients require complete source evidence')
            for key, value in known.items():
                evidence = upstream['nutrients'][key]
                if str(value) != str(evidence['amount_per_100g']):
                    raise ValueError('Nutrient differs from upstream evidence')
    return foods


def import_catalog(session, foods):
    created, skipped = 0, 0
    try:
        for food in foods:
            if Repository(session).resolve_food(food.canonical_name) is not None:
                skipped += 1
                continue  # Never overwrite existing food data or historical snapshots.
            nutrition.create_food(session, food, commit=False)
            created += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return {'created': created, 'skipped': skipped}
