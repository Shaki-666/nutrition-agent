"""User-owned food portions; no nutrition or historic meal changes."""
from alembic import op
import sqlalchemy as sa

revision = '0006_preferred_portions'
down_revision = '0005_price_snapshots_and_labels'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('user_foods', sa.Column('preferred_amount', sa.Numeric(10, 2)))
    op.add_column('user_foods', sa.Column('preferred_unit', sa.String(10)))
    op.create_check_constraint('ck_preferred_portion', 'user_foods',
        '(preferred_amount IS NULL AND preferred_unit IS NULL) OR '
        '(preferred_amount IS NOT NULL AND preferred_unit IS NOT NULL AND normalized_unit IS NOT NULL '
        'AND preferred_amount > 0 AND preferred_amount <= 10000 AND preferred_unit = normalized_unit)')


def downgrade():
    op.drop_constraint('ck_preferred_portion', 'user_foods', type_='check')
    op.drop_column('user_foods', 'preferred_unit')
    op.drop_column('user_foods', 'preferred_amount')
