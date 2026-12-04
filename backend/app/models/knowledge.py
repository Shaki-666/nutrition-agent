"""Reviewed public knowledge only. No user foreign keys or personal embeddings."""
from datetime import date
from sqlalchemy import Date, ForeignKey, Index, String, Text, UniqueConstraint, CheckConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from app.models.tables import Base


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_key: Mapped[str] = mapped_column(String(80))
    version: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(250))
    institution: Mapped[str] = mapped_column(String(250))
    published: Mapped[str | None] = mapped_column(String(40))
    source_url: Mapped[str | None] = mapped_column(String(500))
    license: Mapped[str] = mapped_column(String(60))
    license_url: Mapped[str | None] = mapped_column(String(500))
    attribution: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    reviewed_on: Mapped[date] = mapped_column(Date)
    review_due: Mapped[date] = mapped_column(Date)
    content_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("document_key", "version"),
        CheckConstraint("status IN ('active','superseded','catalog_only','conflict')"),)


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    evidence_key: Mapped[str] = mapped_column(String(100), unique=True)
    topic: Mapped[str] = mapped_column(String(40), index=True)
    claim_key: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(20))
    location: Mapped[str] = mapped_column(String(250))
    content: Mapped[str] = mapped_column(Text)
    search_terms: Mapped[str] = mapped_column(Text)
    __table_args__ = (CheckConstraint("kind IN ('science','product_rule')"),
        Index("ix_knowledge_chunks_search", text("to_tsvector('simple'::regconfig, search_terms)"),
              postgresql_using="gin").ddl_if(dialect="postgresql"),)
