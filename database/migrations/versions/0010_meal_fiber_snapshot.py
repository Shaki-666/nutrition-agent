"""Preserve confirmed dietary fiber without rewriting old meal facts."""
from alembic import op
import sqlalchemy as sa

revision = '0010_meal_fiber_snapshot'
down_revision = '0009_optional_sodium'
branch_labels = None
depends_on = None


def upgrade():
    # Historical values are unknown, not reconstructed from current food data.
    op.add_column('meal_logs', sa.Column('fiber_g', sa.Numeric(10, 2), nullable=True))
    op.create_check_constraint('ck_meal_fiber_nonnegative', 'meal_logs', 'fiber_g IS NULL OR fiber_g >= 0')


def downgrade():
    op.drop_constraint('ck_meal_fiber_nonnegative', 'meal_logs', type_='check')
    op.drop_column('meal_logs', 'fiber_g')
