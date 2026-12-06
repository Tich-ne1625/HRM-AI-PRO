from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SettlementReview(Base):
    __tablename__ = "settlement_reviews"
    __table_args__ = (
        ForeignKeyConstraint(
            ["plan_id", "participant_id"], ["work_plans.id", "work_plans.participant_id"]
        ),
        UniqueConstraint("participant_id", name="uq_settlement_reviews_participant"),
        UniqueConstraint("id", "plan_id", name="uq_settlement_reviews_plan"),
        CheckConstraint("source_version >= 0", name="ck_settlement_reviews_source_version"),
        CheckConstraint("version >= 1 AND publication >= 0", name="ck_settlement_reviews_version"),
        CheckConstraint(
            "(status='PREPARING' AND publication=0 AND response_due_at IS NULL "
            "AND finalized_at IS NULL) OR (status='PUBLISHED' AND publication>0 "
            "AND response_due_at IS NOT NULL AND finalized_at IS NULL) OR "
            "(status='FINALIZED' AND publication>0 AND response_due_at IS NOT NULL "
            "AND finalized_at IS NOT NULL)",
            name="ck_settlement_reviews_state",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("cycle_participants.id"))
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"), unique=True)
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    publication: Mapped[int] = mapped_column(default=0, server_default="0")
    source_version: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(16), default="PREPARING")
    response_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SettlementPublication(Base):
    __tablename__ = "settlement_publications"
    __table_args__ = (
        *(
            CheckConstraint(
                f"outcome <> 'SCORED' OR COALESCE((result->>'{field}') ~ '^[0-9]+[.][0-9]{{2}}$' "
                f"AND length(result->>'{field}') <= 21, false)",
                name=f"ck_settlement_publications_{field}",
            )
            for field in ("kpi_score", "feedback_score", "final_score")
        ),
        UniqueConstraint("review_id", "number", name="uq_settlement_publications_number"),
        UniqueConstraint("id", "review_id", name="uq_settlement_publications_review"),
        CheckConstraint("number >= 1", name="ck_settlement_publications_number"),
        CheckConstraint(
            "outcome IN ('SCORED','INSUFFICIENT_DATA')", name="ck_settlement_publications_outcome"
        ),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_settlement_publications_hash"),
        CheckConstraint(
            "(outcome='SCORED' AND jsonb_typeof(result)='object') OR "
            "(outcome='INSUFFICIENT_DATA' AND result IS NULL)",
            name="ck_settlement_publications_result",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    review_id: Mapped[UUID] = mapped_column(ForeignKey("settlement_reviews.id"))
    number: Mapped[int]
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    outcome: Mapped[str] = mapped_column(String(24))
    body: Mapped[str] = mapped_column(Text)
    bundle: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    content_hash: Mapped[str] = mapped_column(String(64))
    response_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SettlementSource(Base):
    __tablename__ = "settlement_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["measurement_id", "plan_id"], ["measurements.id", "measurements.plan_id"]
        ),
        ForeignKeyConstraint(
            ["revision_id", "measurement_id"],
            ["measurement_revisions.id", "measurement_revisions.measurement_id"],
        ),
        ForeignKeyConstraint(
            ["publication_id", "review_id"],
            ["settlement_publications.id", "settlement_publications.review_id"],
        ),
        ForeignKeyConstraint(
            ["review_id", "plan_id"], ["settlement_reviews.id", "settlement_reviews.plan_id"]
        ),
        ForeignKeyConstraint(
            ["goal_id", "plan_id", "plan_revision"],
            ["work_goals.id", "work_goals.plan_id", "work_goals.revision"],
        ),
        UniqueConstraint("publication_id", "revision_id", name="uq_settlement_sources_revision"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    publication_id: Mapped[UUID]
    review_id: Mapped[UUID]
    plan_id: Mapped[UUID]
    goal_id: Mapped[UUID]
    plan_revision: Mapped[int]
    measurement_id: Mapped[UUID] = mapped_column(ForeignKey("measurements.id"))
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("measurement_revisions.id"))
    verification_event_id: Mapped[UUID] = mapped_column(
        ForeignKey("progress_events.id", name="fk_settlement_source_verification")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)


class SettlementDiscussion(Base):
    __tablename__ = "settlement_discussions"
    __table_args__ = (
        Index(
            "uq_settlement_acknowledge",
            "publication_id",
            "author_id",
            unique=True,
            postgresql_where=text("kind='ACKNOWLEDGE'"),
        ),
        ForeignKeyConstraint(
            ["publication_id", "review_id"],
            ["settlement_publications.id", "settlement_publications.review_id"],
        ),
        CheckConstraint(
            "kind IN ('ACKNOWLEDGE','QUESTION','DISSENT','REPLY','FINALIZE')",
            name="ck_settlement_discussions_kind",
        ),
        CheckConstraint(
            "(kind='REPLY') = (reply_to_id IS NOT NULL)", name="ck_settlement_discussions_reply"
        ),
        Index("ix_settlement_discussions_review", "review_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    review_id: Mapped[UUID]
    publication_id: Mapped[UUID]
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(16))
    body: Mapped[str] = mapped_column(Text)
    reply_to_id: Mapped[UUID | None] = mapped_column(ForeignKey("settlement_discussions.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReconciliationCase(Base):
    __tablename__ = "reconciliation_cases"
    __table_args__ = (
        Index(
            "uq_reconciliation_cases_open",
            "plan_id",
            unique=True,
            postgresql_where=text("status IN ('REQUESTED','APPROVED')"),
        ),
        UniqueConstraint("id", "plan_id", name="uq_reconciliation_cases_plan"),
        CheckConstraint("version >= 1", name="ck_reconciliation_cases_version"),
        CheckConstraint(
            "status IN ('REQUESTED','APPROVED','REJECTED','CLOSED')",
            name="ck_reconciliation_cases_status",
        ),
        CheckConstraint("input_due_at <= verification_due_at", name="ck_reconciliation_cases_due"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    input_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verification_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="REQUESTED")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReconciliationScope(Base):
    __tablename__ = "reconciliation_scopes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["submitted_revision_id", "measurement_id"],
            ["measurement_revisions.id", "measurement_revisions.measurement_id"],
        ),
        ForeignKeyConstraint(
            ["case_id", "plan_id"], ["reconciliation_cases.id", "reconciliation_cases.plan_id"]
        ),
        ForeignKeyConstraint(
            ["measurement_id", "plan_id"], ["measurements.id", "measurements.plan_id"]
        ),
        UniqueConstraint("case_id", "measurement_id", name="uq_reconciliation_scopes_source"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    case_id: Mapped[UUID]
    plan_id: Mapped[UUID]
    measurement_id: Mapped[UUID]
    submitted_revision_id: Mapped[UUID] = mapped_column(ForeignKey("measurement_revisions.id"))


class SettlementDisposition(Base):
    __tablename__ = "settlement_dispositions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["revision_id", "measurement_id"],
            ["measurement_revisions.id", "measurement_revisions.measurement_id"],
        ),
        ForeignKeyConstraint(
            ["review_id", "plan_id"], ["settlement_reviews.id", "settlement_reviews.plan_id"]
        ),
        ForeignKeyConstraint(
            ["measurement_id", "plan_id"], ["measurements.id", "measurements.plan_id"]
        ),
        UniqueConstraint("review_id", "revision_id", name="uq_settlement_dispositions_revision"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    review_id: Mapped[UUID]
    plan_id: Mapped[UUID]
    measurement_id: Mapped[UUID]
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("measurement_revisions.id"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SettlementCommand(Base):
    __tablename__ = "settlement_commands"
    __table_args__ = (
        UniqueConstraint("actor_id", "client_request_id", name="uq_settlement_commands_request"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    review_id: Mapped[UUID] = mapped_column(ForeignKey("settlement_reviews.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    client_request_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(40))
    publication_id: Mapped[UUID | None] = mapped_column(ForeignKey("settlement_publications.id"))
    case_id: Mapped[UUID | None] = mapped_column(ForeignKey("reconciliation_cases.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
