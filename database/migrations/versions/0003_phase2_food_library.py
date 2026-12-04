"""Phase 2 food discovery, portions and personal food library.

Revision ID: 0003_phase2_food_library
Revises: 0002_unknowns_and_costs
"""
from alembic import op


revision = "0003_phase2_food_library"
down_revision = "0002_unknowns_and_costs"
branch_labels = None
depends_on = None


def upgrade():
    for statement in (
        "ALTER TABLE foods ADD COLUMN barcode VARCHAR(32)",
        "ALTER TABLE foods ADD COLUMN source_license VARCHAR(80)",
        "ALTER TABLE foods ADD COLUMN source_reference VARCHAR(255)",
        "ALTER TABLE foods ADD CONSTRAINT uq_foods_barcode UNIQUE (barcode)",
        "ALTER TABLE user_foods ADD COLUMN brand VARCHAR(120)",
        "ALTER TABLE user_foods ADD COLUMN barcode VARCHAR(32)",
        "ALTER TABLE user_foods ADD COLUMN net_content NUMERIC(10,2)",
        "ALTER TABLE user_foods ADD COLUMN net_content_unit VARCHAR(10)",
        "ALTER TABLE user_foods ADD COLUMN normalized_unit VARCHAR(10)",
        "ALTER TABLE user_foods ADD COLUMN label_basis VARCHAR(20)",
        "ALTER TABLE user_foods ADD COLUMN serving_size NUMERIC(10,2)",
        "ALTER TABLE user_foods ADD COLUMN data_confidence VARCHAR(20) NOT NULL DEFAULT 'estimated'",
        "ALTER TABLE user_foods ADD COLUMN nutrient_provenance JSONB NOT NULL DEFAULT '{}'::jsonb",
        "ALTER TABLE user_foods ADD COLUMN fiber_g NUMERIC(9,2)",
        "ALTER TABLE user_foods ADD COLUMN sodium_mg NUMERIC(9,2)",
        "ALTER TABLE user_foods ADD COLUMN is_deleted BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE user_foods ADD CONSTRAINT uq_user_foods_user_barcode UNIQUE (user_id, barcode)",
        "ALTER TABLE user_foods ADD CONSTRAINT ck_user_foods_net_content CHECK (net_content IS NULL OR net_content > 0)",
        "ALTER TABLE user_foods ADD CONSTRAINT ck_user_foods_net_unit CHECK (net_content_unit IS NULL OR net_content_unit IN ('g','ml'))",
        "ALTER TABLE user_foods ADD CONSTRAINT ck_user_foods_normalized_unit CHECK (normalized_unit IS NULL OR normalized_unit IN ('g','ml'))",
        "ALTER TABLE user_foods ADD CONSTRAINT ck_user_foods_label_basis CHECK (label_basis IS NULL OR label_basis IN ('per_100g','per_100ml','per_serving'))",
        "ALTER TABLE user_foods ADD CONSTRAINT ck_user_foods_confidence CHECK (data_confidence IN ('verified','estimated'))",
        "ALTER TABLE food_prices ALTER COLUMN food_id DROP NOT NULL",
        "ALTER TABLE food_prices ADD COLUMN user_food_id INTEGER REFERENCES user_foods(id) ON DELETE CASCADE",
        "CREATE INDEX ix_food_prices_user_food_id ON food_prices(user_food_id)",
        "ALTER TABLE food_prices DROP CONSTRAINT food_prices_unit_check",
        "ALTER TABLE food_prices ADD CONSTRAINT ck_food_prices_unit CHECK (unit IN ('g','kg','ml','l'))",
        "ALTER TABLE food_prices ADD CONSTRAINT ck_food_prices_one_food CHECK ((food_id IS NOT NULL) <> (user_food_id IS NOT NULL))",
        "ALTER TABLE meal_logs ALTER COLUMN consumed_weight_g DROP NOT NULL",
        "ALTER TABLE meal_logs DROP CONSTRAINT meal_logs_unit_check",
        "ALTER TABLE meal_logs ADD CONSTRAINT ck_meal_logs_unit CHECK (unit IN ('g','ml'))",
        "ALTER TABLE meal_logs DROP CONSTRAINT meal_logs_check1",
        "ALTER TABLE meal_logs ADD CONSTRAINT ck_meal_logs_amount CHECK (amount > 0 AND (consumed_weight_g IS NULL OR consumed_weight_g > 0) AND (cost_cny IS NULL OR cost_cny >= 0))",
    ):
        op.execute(statement)
    _seed_cc0_foods()


def _seed_cc0_foods():
    foods = (
        ("鸡蛋（水煮）", "usda-fdc-173424", "173424", 155, 12.58, 1.12, 10.61, 0, 124),
        ("米饭（熟）", "usda-fdc-168878", "168878", 130, 2.69, 28.17, 0.28, 0.4, 1),
        ("全脂牛奶", "usda-fdc-746782", "746782", 60, 3.27, 4.63, 3.2, None, 38),
        ("香蕉", "usda-fdc-173944", "173944", 89, 1.09, 22.84, 0.33, 2.6, 1),
    )
    fields = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg")
    for name, canonical, fdc_id, *values in foods:
        reference = f"https://fdc.nal.usda.gov/fdc-app.html#/food-details/{fdc_id}/nutrients"
        op.execute(f"""INSERT INTO foods(name, canonical_name, source, source_license, source_reference, data_confidence)
            VALUES ('{name}', '{canonical}', 'USDA FoodData Central', 'CC0 1.0', '{reference}', 'verified')
            ON CONFLICT (canonical_name) DO NOTHING""")
        columns = ", ".join(fields)
        sql_values = ", ".join("NULL" if value is None else str(value) for value in values)
        provenance = "{" + ",".join(
            f'"{field}":{{"source":"USDA FoodData Central FDC {fdc_id}","confidence":"verified","is_estimated":false}}'
            for field, value in zip(fields, values) if value is not None) + "}"
        op.get_bind().exec_driver_sql(f"""INSERT INTO food_nutrients(food_id, {columns}, nutrient_provenance)
            SELECT id, {sql_values}, '{provenance}'::jsonb FROM foods WHERE canonical_name = '{canonical}'
            ON CONFLICT (food_id) DO NOTHING""")
    aliases = (("usda-fdc-173424", "鸡蛋"), ("usda-fdc-173424", "水煮蛋"),
               ("usda-fdc-168878", "米饭"), ("usda-fdc-168878", "白米饭"),
               ("usda-fdc-746782", "牛奶"), ("usda-fdc-746782", "全脂奶"))
    for canonical, alias in aliases:
        op.execute(f"""INSERT INTO food_aliases(food_id, alias)
            SELECT id, '{alias}' FROM foods WHERE canonical_name = '{canonical}'
            ON CONFLICT (alias) DO NOTHING""")
    portions = (("usda-fdc-173424", "个", 50, True, "USDA FDC 173424 large egg"),
                ("usda-fdc-173424", "枚", 50, True, "USDA FDC 173424 large egg"),
                ("usda-fdc-746782", "盒", 250, True, "常见零售包装估算"),
                ("usda-fdc-173944", "根", 118, True, "USDA FDC 173944 medium banana"))
    for canonical, portion, grams, estimated, source in portions:
        op.execute(f"""INSERT INTO food_portions(food_id, portion_name, gram_weight, is_estimated, source)
            SELECT id, '{portion}', {grams}, {str(estimated).upper()}, '{source}' FROM foods WHERE canonical_name = '{canonical}'
            ON CONFLICT (food_id, portion_name) DO NOTHING""")


def downgrade():
    for statement in (
        "ALTER TABLE meal_logs DROP CONSTRAINT ck_meal_logs_amount",
        "ALTER TABLE meal_logs ADD CONSTRAINT meal_logs_check1 CHECK (amount > 0 AND consumed_weight_g > 0 AND cost_cny >= 0)",
        "ALTER TABLE meal_logs DROP CONSTRAINT ck_meal_logs_unit",
        "ALTER TABLE meal_logs ADD CONSTRAINT meal_logs_unit_check CHECK (unit = 'g')",
        "ALTER TABLE meal_logs ALTER COLUMN consumed_weight_g SET NOT NULL",
        "ALTER TABLE food_prices DROP CONSTRAINT ck_food_prices_one_food",
        "ALTER TABLE food_prices DROP CONSTRAINT ck_food_prices_unit",
        "ALTER TABLE food_prices ADD CONSTRAINT food_prices_unit_check CHECK (unit IN ('g','kg'))",
        "DROP INDEX ix_food_prices_user_food_id",
        "ALTER TABLE food_prices DROP COLUMN user_food_id",
        "ALTER TABLE food_prices ALTER COLUMN food_id SET NOT NULL",
        "ALTER TABLE user_foods DROP CONSTRAINT ck_user_foods_confidence",
        "ALTER TABLE user_foods DROP CONSTRAINT ck_user_foods_label_basis",
        "ALTER TABLE user_foods DROP CONSTRAINT ck_user_foods_normalized_unit",
        "ALTER TABLE user_foods DROP CONSTRAINT ck_user_foods_net_unit",
        "ALTER TABLE user_foods DROP CONSTRAINT ck_user_foods_net_content",
        "ALTER TABLE user_foods DROP CONSTRAINT uq_user_foods_user_barcode",
        "ALTER TABLE user_foods DROP COLUMN is_deleted, DROP COLUMN sodium_mg, DROP COLUMN fiber_g, DROP COLUMN nutrient_provenance, DROP COLUMN data_confidence, DROP COLUMN serving_size, DROP COLUMN label_basis, DROP COLUMN normalized_unit, DROP COLUMN net_content_unit, DROP COLUMN net_content, DROP COLUMN barcode, DROP COLUMN brand",
        "ALTER TABLE foods DROP CONSTRAINT uq_foods_barcode",
        "ALTER TABLE foods DROP COLUMN source_reference, DROP COLUMN source_license, DROP COLUMN barcode",
    ):
        op.execute(statement)
