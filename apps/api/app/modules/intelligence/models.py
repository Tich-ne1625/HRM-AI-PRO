from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class KpiRiskPrediction(Base):
    __tablename__ = "kpi_risk_predictions"
    __table_args__ = (
        CheckConstraint(
            "risk_score >= 0 AND risk_score <= 1",
            name="ck_kpi_risk_predictions_score",
        ),
        CheckConstraint(
            "risk_level IN ('LOW','MEDIUM','HIGH')",
            name="ck_kpi_risk_predictions_level",
        ),
        Index("ix_kpi_risk_predictions_cycle_plan", "cycle_id", "work_plan_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    cycle_id: Mapped[UUID] = mapped_column(
        ForeignKey("review_cycles.id", ondelete="CASCADE"),
        nullable=False,
    )
    work_plan_id: Mapped[UUID] = mapped_column(
        ForeignKey("work_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    employee_id: Mapped[UUID] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    top_factors_json: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('work_plan','work_submission','checkin','feedback_summary')",
            name="ck_knowledge_chunks_source_type",
        ),
        CheckConstraint(
            "visibility_scope IN ('SELF','TEAM','HR_ALL')",
            name="ck_knowledge_chunks_visibility",
        ),
        UniqueConstraint("source_type", "source_id", name="uq_knowledge_chunks_source"),
        Index(
            "ix_knowledge_chunks_rbac",
            "cycle_id",
            "owner_employee_id",
            "manager_employee_id",
        ),
        Index(
            "ix_knowledge_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[UUID] = mapped_column(nullable=False)
    cycle_id: Mapped[UUID] = mapped_column(
        ForeignKey("review_cycles.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_employee_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=True,
    )
    manager_employee_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=True,
    )
    department_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
    )
    visibility_scope: Mapped[str] = mapped_column(String(16), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
