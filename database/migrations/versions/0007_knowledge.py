"""Public, versioned nutrition knowledge; no changes to personal nutrition tables."""
from alembic import op
import sqlalchemy as sa

revision = "0007_knowledge"
down_revision = "0006_preferred_portions"
branch_labels = depends_on = None


def upgrade():
    op.create_table('knowledge_documents',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('document_key',sa.String(80),nullable=False),
        sa.Column('version',sa.String(80),nullable=False),
        sa.Column('title',sa.String(250),nullable=False),
        sa.Column('institution',sa.String(250),nullable=False),
        sa.Column('published',sa.String(40)),
        sa.Column('source_url',sa.String(500)),
        sa.Column('license',sa.String(60),nullable=False),
        sa.Column('license_url',sa.String(500)),
        sa.Column('attribution',sa.Text(),nullable=False),
        sa.Column('scope',sa.Text(),nullable=False),
        sa.Column('status',sa.String(20),nullable=False),
        sa.Column('reviewed_on',sa.Date(),nullable=False),
        sa.Column('review_due',sa.Date(),nullable=False),
        sa.Column('content_hash',sa.String(64),nullable=False),
        sa.UniqueConstraint('document_key','version'),
        sa.CheckConstraint("status IN ('active','superseded','catalog_only','conflict')"))
    op.create_table('knowledge_chunks',
        sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('document_id',sa.Integer(),sa.ForeignKey('knowledge_documents.id',ondelete='CASCADE'),nullable=False),
        sa.Column('evidence_key',sa.String(100),nullable=False,unique=True),
        sa.Column('topic',sa.String(40),nullable=False),
        sa.Column('claim_key',sa.String(80),nullable=False),
        sa.Column('kind',sa.String(20),nullable=False),
        sa.Column('location',sa.String(250),nullable=False),
        sa.Column('content',sa.Text(),nullable=False),
        sa.Column('search_terms',sa.Text(),nullable=False),
        sa.CheckConstraint("kind IN ('science','product_rule')"))
    op.create_index('ix_knowledge_chunks_document_id','knowledge_chunks',['document_id'])
    op.create_index('ix_knowledge_chunks_topic','knowledge_chunks',['topic'])
    op.create_index('ix_knowledge_chunks_search','knowledge_chunks',[sa.text("to_tsvector('simple'::regconfig, search_terms)")],postgresql_using='gin')


def downgrade():
    op.drop_table('knowledge_chunks')
    op.drop_table('knowledge_documents')
