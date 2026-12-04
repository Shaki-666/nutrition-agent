"""Optional sodium snapshots; reuse food sodium and preference JSON."""
from alembic import op
import sqlalchemy as sa

revision = '0009_optional_sodium'
down_revision = '0008_personal_planning'
branch_labels = None
depends_on = None


def upgrade():
    # No backfill: an old meal has no confirmed sodium snapshot.
    op.add_column('meal_logs', sa.Column('sodium_mg', sa.Numeric(12, 2), nullable=True))
    op.create_check_constraint('ck_meal_sodium_nonnegative', 'meal_logs', 'sodium_mg IS NULL OR sodium_mg >= 0')


def downgrade():
    op.drop_constraint('ck_meal_sodium_nonnegative', 'meal_logs', type_='check')
    op.drop_column('meal_logs', 'sodium_mg')
