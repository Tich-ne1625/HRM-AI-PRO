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


class CoachingThread(Base):
    __tablename__ = "coaching_threads"
    __table_args__ = (
        ForeignKeyConstraint(["work_id", "plan_id"], ["work_items.id", "work_items.plan_id"]),
        ForeignKeyConstraint(["checkin_id", "plan_id"], ["checkins.id", "checkins.plan_id"]),
        CheckConstraint("version >= 1", name="ck_coaching_threads_version"),
        CheckConstraint(
            "(audience='HR_COORDINATION_PRIVATE' AND anchor_kind='CYCLE' AND plan_id IS NULL "
            "AND work_id IS NULL AND checkin_id IS NULL) OR "
            "(audience IN ('EMPLOYEE_PRIVATE','MANAGER_PRIVATE') AND plan_id IS NOT NULL AND "
            "((anchor_kind='PLAN' AND work_id IS NULL AND checkin_id IS NULL) OR "
            "(anchor_kind='WORK' AND work_id IS NOT NULL AND checkin_id IS NULL) OR "
            "(anchor_kind='CHECKIN' AND work_id IS NULL AND checkin_id IS NOT NULL)))",
            name="ck_coaching_threads_scope",
        ),
        UniqueConstraint("owner_id", "client_request_id", name="uq_coaching_threads_request"),
        Index("ix_coaching_threads_owner", "owner_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    cycle_id: Mapped[UUID] = mapped_column(ForeignKey("review_cycles.id"))
    plan_id: Mapped[UUID | None] = mapped_column(ForeignKey("work_plans.id"))
    work_id: Mapped[UUID | None] = mapped_column(ForeignKey("work_items.id"))
    checkin_id: Mapped[UUID | None] = mapped_column(ForeignKey("checkins.id"))
    audience: Mapped[str] = mapped_column(String(32))
    anchor_kind: Mapped[str] = mapped_column(String(16))
    client_request_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CoachingTurn(Base):
    __tablename__ = "coaching_turns"
    __table_args__ = (
        UniqueConstraint("actor_id", "client_request_id", name="uq_coaching_turns_request"),
        UniqueConstraint("thread_id", "number", name="uq_coaching_turns_number"),
        Index(
            "uq_coaching_actor_running",
            "actor_id",
            unique=True,
            postgresql_where=text("status='RUNNING'"),
        ),
        CheckConstraint(
            "number >= 1 AND lease_until > reserved_at", name="ck_coaching_turns_lease"
        ),
        CheckConstraint(
            "(status='RUNNING' AND output IS NULL AND error_code IS NULL AND completed_at IS NULL) "
            "OR (status='SUCCEEDED' AND output IS NOT NULL AND jsonb_typeof(output)='object' "
            "AND error_code IS NULL AND completed_at IS NOT NULL) "
            "OR (status='FAILED' AND output IS NULL AND error_code IS NOT NULL "
            "AND completed_at IS NOT NULL)",
            name="ck_coaching_turns_result",
        ),
        Index("ix_coaching_turns_thread", "thread_id", "number"),
        Index("ix_coaching_turns_actor_time", "actor_id", "reserved_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    thread_id: Mapped[UUID] = mapped_column(ForeignKey("coaching_threads.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    number: Mapped[int]
    question: Mapped[str] = mapped_column(Text)
    client_request_id: Mapped[UUID]
    request_hash: Mapped[str] = mapped_column(String(64))
    retry_of: Mapped[UUID | None] = mapped_column(ForeignKey("coaching_turns.id"))
    status: Mapped[str] = mapped_column(String(16), default="RUNNING")
    model: Mapped[str] = mapped_column(String(128))
    actual_model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str] = mapped_column(String(16), default="coaching-v1")
    schema_version: Mapped[str] = mapped_column(String(16), default="coaching-v1")
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fence: Mapped[UUID] = mapped_column(default=uuid4)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(48))
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


class CoachingContext(Base):
    __tablename__ = "coaching_contexts"
    id: Mapped[UUID] = mapped_column(ForeignKey("coaching_turns.id"), primary_key=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CoachingHandoff(Base):
    __tablename__ = "coaching_handoffs"
    __table_args__ = (
        UniqueConstraint("owner_id", "client_request_id", name="uq_coaching_handoffs_request"),
        UniqueConstraint("owner_id", "confirm_request_id", name="uq_coaching_handoffs_confirm"),
        CheckConstraint(
            "kind IN ('CREATE_WORK','PREPARE_CHECKIN','SHARE_EXCERPT')",
            name="ck_coaching_handoffs_kind",
        ),
        CheckConstraint(
            "(confirmed_at IS NULL AND result IS NULL) OR "
            "(confirmed_at IS NOT NULL AND result IS NOT NULL)",
            name="ck_coaching_handoffs_result",
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    turn_id: Mapped[UUID] = mapped_column(ForeignKey("coaching_turns.id"))
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("work_plans.id"))
    client_request_id: Mapped[UUID]
    domain_request_id: Mapped[UUID] = mapped_column(default=uuid4)
    confirm_request_id: Mapped[UUID | None]
    request_hash: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(24))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    work_id: Mapped[UUID | None] = mapped_column(ForeignKey("work_items.id"))
    preparation_id: Mapped[UUID | None] = mapped_column(ForeignKey("checkin_preparations.id"))
    event_id: Mapped[UUID | None] = mapped_column(ForeignKey("work_events.id"))


class CoachingUsageBucket(Base):
    __tablename__ = "coaching_usage_buckets"
    __table_args__ = (CheckConstraint("attempts >= 0", name="ck_coaching_usage_attempts"),)
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    attempts: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
