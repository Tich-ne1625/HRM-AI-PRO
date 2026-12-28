"""Add digital intelligence (ML risk + pgvector RAG) and ingestion event tables."""

from __future__ import annotations

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261229_0018"
down_revision = "20261209_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "ingestion_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "records_processed",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "anomalies_detected",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_type IN ('github_webhook','csv_batch','demo_sim')",
            name="ck_ingestion_events_source_type",
        ),
        sa.CheckConstraint(
            "records_processed >= 0",
            name="ck_ingestion_events_records_processed",
        ),
        sa.CheckConstraint(
            "anomalies_detected >= 0",
            name="ck_ingestion_events_anomalies_detected",
        ),
        sa.CheckConstraint(
            "status IN ('PROCESSED','PARTIAL','REJECTED')",
            name="ck_ingestion_events_status",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_ingestion_events_idempotency_key"),
    )
    op.create_index("ix_ingestion_events_created_at", "ingestion_events", ["created_at"])

    op.create_table(
        "kpi_risk_predictions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cycle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("risk_score", sa.Numeric(precision=5, scale=4), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column("top_factors_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column(
            "predicted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "risk_score >= 0 AND risk_score <= 1",
            name="ck_kpi_risk_predictions_score",
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW','MEDIUM','HIGH')",
            name="ck_kpi_risk_predictions_level",
        ),
        sa.ForeignKeyConstraint(["cycle_id"], ["review_cycles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["work_plan_id"], ["work_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_kpi_risk_predictions_cycle_plan",
        "kpi_risk_predictions",
        ["cycle_id", "work_plan_id"],
    )

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cycle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("owner_employee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("manager_employee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("visibility_scope", sa.String(length=16), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_type IN ('work_plan','work_submission','checkin','feedback_summary')",
            name="ck_knowledge_chunks_source_type",
        ),
        sa.CheckConstraint(
            "visibility_scope IN ('SELF','TEAM','HR_ALL')",
            name="ck_knowledge_chunks_visibility_scope",
        ),
        sa.ForeignKeyConstraint(["cycle_id"], ["review_cycles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["manager_employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_type", "source_id", name="uq_knowledge_chunks_source"),
    )
    op.create_index(
        "ix_knowledge_chunks_rbac",
        "knowledge_chunks",
        ["cycle_id", "owner_employee_id", "manager_employee_id"],
    )
    op.execute(
        "CREATE INDEX ix_knowledge_chunks_embedding_hnsw "
        "ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_knowledge_chunks_embedding_hnsw")
    op.drop_index("ix_knowledge_chunks_rbac", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index("ix_kpi_risk_predictions_cycle_plan", table_name="kpi_risk_predictions")
    op.drop_table("kpi_risk_predictions")
    op.drop_index("ix_ingestion_events_created_at", table_name="ingestion_events")
    op.drop_table("ingestion_events")
