from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class IngestionEvent(Base):
    __tablename__ = "ingestion_events"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('github_webhook','csv_batch','demo_sim')",
            name="ck_ingestion_events_source_type",
        ),
        CheckConstraint(
            "records_processed >= 0",
            name="ck_ingestion_events_records_processed",
        ),
        CheckConstraint(
            "anomalies_detected >= 0",
            name="ck_ingestion_events_anomalies_detected",
        ),
        CheckConstraint(
            "status IN ('PROCESSED','PARTIAL','REJECTED')",
            name="ck_ingestion_events_status",
        ),
        Index("ix_ingestion_events_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_type: Mapped[str] = mapped_column(String(32))
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    payload_hash: Mapped[str] = mapped_column(String(64))
    records_processed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    anomalies_detected: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(24))
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
