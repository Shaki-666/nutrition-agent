import os

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy import CheckConstraint, UniqueConstraint

from app.models import Base


def test_postgresql_migrated_schema():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set; no PostgreSQL schema was inspected")
    engine = create_engine(url)
    try:
        assert engine.dialect.name == "postgresql"
        inspector = inspect(engine)
        assert set(Base.metadata.tables).issubset(inspector.get_table_names())
        assert len(Base.metadata.tables) == 19
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "0010_meal_fiber_snapshot"
            assert connection.scalar(text("SELECT count(*) FROM foods WHERE source_license='CC0 1.0'")) >= 4
        for name, table in Base.metadata.tables.items():
            actual_indexes = {item["name"] for item in inspector.get_indexes(name)}
            assert {index.name for index in table.indexes}.issubset(actual_indexes), name
            actual_fks = {(tuple(item["constrained_columns"]), item["referred_table"])
                          for item in inspector.get_foreign_keys(name)}
            expected_fks = {(tuple(column.name for column in constraint.columns),
                             constraint.referred_table.name)
                            for constraint in table.foreign_key_constraints}
            assert expected_fks.issubset(actual_fks), name
            actual_uniques = {tuple(item["column_names"]) for item in inspector.get_unique_constraints(name)}
            expected_uniques = {tuple(column.name for column in constraint.columns)
                                for constraint in table.constraints if isinstance(constraint, UniqueConstraint)}
            assert expected_uniques.issubset(actual_uniques), name
            expected_check_count = sum(isinstance(constraint, CheckConstraint) for constraint in table.constraints)
            assert len(inspector.get_check_constraints(name)) >= expected_check_count, name
        checks = {item["sqltext"] for item in inspector.get_check_constraints("food_prices")}
        assert any("is_free" in check and "price_cny" in check for check in checks)
        assert any("user_food_id" in check and "food_id" in check for check in checks)
        profile_checks = {item["sqltext"] for item in inspector.get_check_constraints("user_profiles")}
        assert any("age" in check and "100" in check for check in profile_checks)
        nutrient_columns = {column["name"]: column for column in inspector.get_columns("food_nutrients")}
        assert nutrient_columns["fiber_g"]["nullable"]
        assert not nutrient_columns["nutrient_provenance"]["nullable"]
        meal_columns = {column["name"]: column for column in inspector.get_columns("meal_logs")}
        assert meal_columns["cost_cny"]["nullable"] and meal_columns["consumed_weight_g"]["nullable"]
        assert meal_columns["sodium_mg"]["nullable"]
        assert meal_columns["fiber_g"]["nullable"] and meal_columns["fiber_g"]["default"] is None
        food_columns = {column["name"] for column in inspector.get_columns("foods")}
        assert {"barcode", "source_license", "source_reference"}.issubset(food_columns)
        user_food_columns = {column["name"] for column in inspector.get_columns("user_foods")}
        assert {"brand", "barcode", "net_content", "normalized_unit", "label_basis",
                "nutrient_provenance", "is_deleted", "preferred_amount", "preferred_unit"}.issubset(user_food_columns)
    finally:
        engine.dispose()
