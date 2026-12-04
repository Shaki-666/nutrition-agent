"""Preserve unknown values, nutrient provenance, and user purchases.

Revision ID: 0002_unknowns_and_costs
Revises: 0001_initial
"""
from alembic import op

revision = "0002_unknowns_and_costs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


NUTRIENTS = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg")
MEAL_NUTRIENTS = NUTRIENTS[:4]


def upgrade():
    for column in NUTRIENTS:
        op.execute(f"ALTER TABLE food_nutrients ALTER COLUMN {column} DROP NOT NULL")
    for column in MEAL_NUTRIENTS:
        op.execute(f"ALTER TABLE user_foods ALTER COLUMN {column} DROP NOT NULL")
    for column in (*MEAL_NUTRIENTS, "cost_cny"):
        op.execute(f"ALTER TABLE meal_logs ALTER COLUMN {column} DROP NOT NULL")
        op.execute(f"ALTER TABLE daily_summaries ALTER COLUMN {column} DROP NOT NULL")

    op.execute("ALTER TABLE food_nutrients ADD COLUMN nutrient_provenance JSONB")
    op.execute("ALTER TABLE meal_logs ADD COLUMN nutrient_provenance JSONB")
    food_fields = ", ".join(
        f"'{column}', CASE WHEN n.{column} IS NOT NULL THEN jsonb_build_object('source', f.source, 'confidence', f.data_confidence) END"
        for column in NUTRIENTS
    )
    meal_fields = ", ".join(
        f"'{column}', CASE WHEN {column} IS NOT NULL THEN jsonb_build_object('source', data_source, 'confidence', confidence) END"
        for column in MEAL_NUTRIENTS
    )
    op.execute(f"UPDATE food_nutrients n SET nutrient_provenance = jsonb_strip_nulls(jsonb_build_object({food_fields})) FROM foods f WHERE f.id = n.food_id")
    op.execute(f"UPDATE meal_logs SET nutrient_provenance = jsonb_strip_nulls(jsonb_build_object({meal_fields}))")
    op.execute("ALTER TABLE food_nutrients ALTER COLUMN nutrient_provenance SET NOT NULL")
    op.execute("ALTER TABLE meal_logs ALTER COLUMN nutrient_provenance SET NOT NULL")

    op.execute("ALTER TABLE food_prices ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE")
    op.execute("CREATE INDEX ix_food_prices_user_id ON food_prices(user_id)")
    op.execute("ALTER TABLE food_prices ADD COLUMN is_free BOOLEAN")
    op.execute("ALTER TABLE food_prices ADD CONSTRAINT ck_food_prices_explicit_free CHECK (is_free IS NULL OR (is_free AND price_cny = 0) OR (NOT is_free AND price_cny > 0))")


def downgrade():
    op.execute("ALTER TABLE food_prices DROP CONSTRAINT ck_food_prices_explicit_free")
    op.execute("ALTER TABLE food_prices DROP COLUMN is_free")
    op.execute("DROP INDEX ix_food_prices_user_id")
    op.execute("ALTER TABLE food_prices DROP COLUMN user_id")
    op.execute("ALTER TABLE meal_logs DROP COLUMN nutrient_provenance")
    op.execute("ALTER TABLE food_nutrients DROP COLUMN nutrient_provenance")
    # SET NOT NULL intentionally rejects downgrades containing unknown values.
    for column in NUTRIENTS:
        op.execute(f"ALTER TABLE food_nutrients ALTER COLUMN {column} SET NOT NULL")
    for column in MEAL_NUTRIENTS:
        op.execute(f"ALTER TABLE user_foods ALTER COLUMN {column} SET NOT NULL")
    for column in (*MEAL_NUTRIENTS, "cost_cny"):
        op.execute(f"ALTER TABLE meal_logs ALTER COLUMN {column} SET NOT NULL")
        op.execute(f"ALTER TABLE daily_summaries ALTER COLUMN {column} SET NOT NULL")
