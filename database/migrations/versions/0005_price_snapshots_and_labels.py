"""Separate reference prices and freeze cost basis; retain editable label text."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_price_snapshots_and_labels"
down_revision = "0004_agent_actions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("food_prices", sa.Column("price_kind", sa.String(20), nullable=False, server_default="purchase"))
    op.create_check_constraint("ck_price_kind", "food_prices", "price_kind IN ('reference','purchase')")
    op.add_column("meal_logs", sa.Column("cost_basis", sa.JSON().with_variant(JSONB, "postgresql")))
    # Freeze legacy costs without changing a cent. Unknown stays unknown; no price lookup guesses.
    op.execute("""UPDATE meal_logs SET cost_basis = jsonb_build_object(
        'price_cny', cost_cny::text, 'amount', amount::text, 'unit', unit,
        'kind', 'legacy_snapshot', 'source', '原饮食成本快照')""")
    op.add_column("user_foods", sa.Column("ingredients", sa.Text()))
    op.add_column("user_foods", sa.Column("label_text", sa.Text()))
    op.add_column("user_foods", sa.Column("other_nutrients", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False, server_default='{}'))


def downgrade():
    op.drop_column("user_foods", "other_nutrients")
    op.drop_column("user_foods", "label_text")
    op.drop_column("user_foods", "ingredients")
    op.drop_column("meal_logs", "cost_basis")
    op.drop_constraint("ck_price_kind", "food_prices", type_="check")
    op.drop_column("food_prices", "price_kind")
