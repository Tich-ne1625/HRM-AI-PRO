"""Append-only plan/evidence revisions and explicitly versioned work aggregates."""

from datetime import datetime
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


class WorkPlan(Base):
    __tablename__ = "work_plans"
    __table_args__ = (
        UniqueConstraint("participant_id", name="uq_work_plans_participant"),
        UniqueConstraint("id", "participant_id", name="uq_work_plans_identity"),
        CheckConstraint("version >= 1 AND revision >= 1", name="ck_work_plans_version"),
        CheckConstraint("measurement_version >= 0", name="ck_work_plans_measurement_version"),
        CheckConstraint(
            "status IN ('DRAFT','SUBMITTED','CHANGES_REQUESTED','APPROVED')",
            name="ck_work_plans_status",
        ),
        CheckConstraint(
            "acknowledged_revision IS NULL OR acknowledged_revision = revision",
            name="ck_work_plans_ack",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("cycle_participants.id"))
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
    measurement_version: Mapped[int] = mapped_column(default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(24), default="DRAFT", server_default="DRAFT")
    acknowledged_revision: Mapped[int | None]
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PlanRevision(Base):
    __tablename__ = "work_plan_revisions"
    __table_args__ = (
        UniqueConstraint("plan_id", "number", name="uq_work_plan_revision"),
        CheckConstraint("number >= 1", name="ck_work_plan_revision_number"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"))
    number: Mapped[int]
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    objective: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkGoal(Base):
    __tablename__ = "work_goals"
    __table_args__ = (
        UniqueConstraint("id", "plan_id", "revision", name="uq_work_goal_revision"),
        ForeignKeyConstraint(
            ["plan_id", "revision"], ["work_plan_revisions.plan_id", "work_plan_revisions.number"]
        ),
        CheckConstraint("jsonb_typeof(specification) = 'object'", name="ck_work_goal_spec"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID]
    revision: Mapped[int]
    definition_id: Mapped[UUID] = mapped_column(ForeignKey("kpi_definitions.id"))
    specification: Mapped[dict[str, object]] = mapped_column(JSONB)


class WorkItem(Base):
    __tablename__ = "work_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["plan_id", "plan_revision"],
            ["work_plan_revisions.plan_id", "work_plan_revisions.number"],
        ),
        UniqueConstraint("id", "plan_id", name="uq_work_items_plan_id"),
        ForeignKeyConstraint(
            ["goal_id", "plan_id", "plan_revision"],
            ["work_goals.id", "work_goals.plan_id", "work_goals.revision"],
        ),
        CheckConstraint("version >= 1", name="ck_work_items_version"),
        CheckConstraint(
            "status IN ('PROPOSED','TODO','IN_PROGRESS','SUBMITTED',"
            "'CHANGES_REQUESTED','ACCEPTED','CANCELLED')",
            name="ck_work_items_status",
        ),
        CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_work_items_priority"),
        CheckConstraint(
            "NOT blocked OR length(btrim(blocked_reason)) > 0", name="ck_work_items_blocked"
        ),
        UniqueConstraint("plan_id", "source_key", name="uq_work_items_source"),
        Index("ix_work_items_plan", "plan_id", "created_at", "id"),
        Index("ix_work_items_inbox", "status", "due_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"))
    plan_revision: Mapped[int]
    goal_id: Mapped[UUID | None]
    source_key: Mapped[str] = mapped_column(String(120))
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))
    acceptance: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(12))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(24))
    blocked: Mapped[bool] = mapped_column(default=False, server_default="false")
    blocked_reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EvidenceSubmission(Base):
    __tablename__ = "work_submissions"
    __table_args__ = (
        UniqueConstraint("work_item_id", "number", name="uq_work_submission_number"),
        CheckConstraint("number >= 1", name="ck_work_submission_number"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    work_item_id: Mapped[UUID] = mapped_column(ForeignKey("work_items.id"))
    number: Mapped[int]
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WorkDeadlineRequest(Base):
    __tablename__ = "work_deadline_requests"
    __table_args__ = (
        UniqueConstraint("requested_by", "client_request_id", name="uq_deadline_request_client"),
        UniqueConstraint("work_item_id", "base_version", name="uq_deadline_request_version"),
        Index(
            "uq_deadline_request_pending",
            "work_item_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
        CheckConstraint("base_version >= 1 AND to_due_at > from_due_at", name="ck_deadline_bounds"),
        CheckConstraint(
            "requested_by <> reviewer_id AND length(btrim(reason)) > 0",
            name="ck_deadline_request_actor",
        ),
        CheckConstraint(
            "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL "
            "AND decision_reason IS NULL) OR "
            "(status IN ('APPROVED','REJECTED','WITHDRAWN','SUPERSEDED') "
            "AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL "
            "AND decision_reason IS NOT NULL AND length(btrim(decision_reason)) > 0)",
            name="ck_deadline_resolution",
        ),
        CheckConstraint(
            "(status = 'SUPERSEDED') = (handover_id IS NOT NULL)", name="ck_deadline_handover"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    work_item_id: Mapped[UUID] = mapped_column(ForeignKey("work_items.id"))
    client_request_id: Mapped[UUID]
    base_version: Mapped[int]
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reviewer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    from_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    to_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="PENDING", server_default="PENDING")
    resolved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handover_id: Mapped[UUID | None] = mapped_column(ForeignKey("manager_handovers.id"))


class GoalAmendment(Base):
    __tablename__ = "work_goal_amendments"
    __table_args__ = (
        UniqueConstraint("requested_by", "client_request_id", name="uq_goal_amendment_client"),
        UniqueConstraint("plan_id", "base_version", name="uq_goal_amendment_version"),
        Index(
            "uq_goal_amendment_pending",
            "plan_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
        CheckConstraint(
            "base_version >= 1 AND base_measurement_version >= 0", name="ck_goal_amendment_versions"
        ),
        CheckConstraint(
            "requested_by <> recipient_id AND length(btrim(reason)) > 0",
            name="ck_goal_amendment_actors",
        ),
        CheckConstraint(
            "jsonb_typeof(before_terms) = 'array' AND jsonb_typeof(after_terms) = 'array' "
            "AND jsonb_array_length(before_terms) BETWEEN 1 AND 30 "
            "AND jsonb_array_length(before_terms) = jsonb_array_length(after_terms) "
            "AND jsonb_typeof(proposed_impact) = 'object'",
            name="ck_goal_amendment_payload",
        ),
        CheckConstraint(
            "(status = 'PENDING' AND resolved_by IS NULL AND resolved_at IS NULL "
            "AND decision_reason IS NULL) OR "
            "(status IN ('ACCEPTED','REJECTED','WITHDRAWN','SUPERSEDED') "
            "AND resolved_by IS NOT NULL AND resolved_at IS NOT NULL "
            "AND decision_reason IS NOT NULL AND length(btrim(decision_reason)) > 0)",
            name="ck_goal_amendment_resolution",
        ),
        CheckConstraint(
            "(status = 'SUPERSEDED') = (handover_id IS NOT NULL)", name="ck_goal_handover"
        ),
        CheckConstraint(
            "(status = 'ACCEPTED' AND accepted_impact IS NOT NULL "
            "AND jsonb_typeof(accepted_impact) = 'object') OR "
            "(status <> 'ACCEPTED' AND accepted_impact IS NULL)",
            name="ck_goal_amendment_impact",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"))
    client_request_id: Mapped[UUID]
    base_version: Mapped[int]
    base_measurement_version: Mapped[int]
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    before_terms: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    after_terms: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    proposed_impact: Mapped[dict[str, object]] = mapped_column(JSONB)
    accepted_impact: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    handover_id: Mapped[UUID | None] = mapped_column(ForeignKey("manager_handovers.id"))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="PENDING", server_default="PENDING")
    resolved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkEvent(Base):
    __tablename__ = "work_events"
    __table_args__ = (
        ForeignKeyConstraint(["work_item_id", "plan_id"], ["work_items.id", "work_items.plan_id"]),
        CheckConstraint("revision >= 1", name="ck_work_events_revision"),
        CheckConstraint(
            "kind IN ('plan_saved','plan_submit','plan_approve','plan_clarify',"
            "'plan_acknowledge','plan_comment','created','publish','start','update',"
            "'block','unblock','submit','return','accept','cancel','reopen','comment',"
            "'request_change','deadline_request','deadline_approve','deadline_reject',"
            "'deadline_withdraw','goal_change_request','goal_change_accept',"
            "'goal_change_reject','goal_change_withdraw')",
            name="ck_work_events_kind",
        ),
        UniqueConstraint("actor_id", "client_request_id", name="uq_work_events_request"),
        Index("ix_work_events_history", "plan_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"))
    work_item_id: Mapped[UUID | None] = mapped_column(ForeignKey("work_items.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    client_request_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(40))
    body: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
