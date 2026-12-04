"""Personal diet preferences and reusable combinations, separate from meal facts."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision='0008_personal_planning'
down_revision='0007_knowledge'
branch_labels=depends_on=None


def upgrade():
    op.create_table('user_diet_preferences',sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),primary_key=True),sa.Column('revision',sa.Integer(),nullable=False),sa.Column('data',JSONB(),nullable=False),sa.CheckConstraint('revision >= 1'))
    op.create_table('meal_combinations',sa.Column('id',sa.String(36),primary_key=True),sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('name',sa.String(80),nullable=False),sa.Column('meal_type',sa.String(20),nullable=False),sa.Column('revision',sa.Integer(),nullable=False),sa.Column('items',JSONB(),nullable=False),sa.Column('is_deleted',sa.Boolean(),nullable=False),sa.Column('last_used_at',sa.DateTime(timezone=True)),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),sa.CheckConstraint('revision >= 1'),sa.CheckConstraint("meal_type IN ('breakfast','lunch','dinner','snack')"))
    op.create_index('ix_meal_combinations_user_id','meal_combinations',['user_id'])


def downgrade():
    op.drop_table('meal_combinations')
    op.drop_table('user_diet_preferences')
