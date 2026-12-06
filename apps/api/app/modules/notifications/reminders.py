"""Bounded offline reminders; no business transitions, scores or provider calls."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from typing import cast as type_cast
from uuid import UUID, uuid5

from sqlalchemy import (
    DateTime,
    Select,
    String,
    Table,
    case,
    cast,
    func,
    literal,
    select,
    text,
    union_all,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import RowMapping
from sqlalchemy.orm import Session, aliased

from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.feedback.models import FeedbackAssignment
from app.modules.notifications.delivery import signal
from app.modules.notifications.models import Notification
from app.modules.organization.repository import ORGANIZATION_WRITE_LOCK
from app.modules.progress.models import Checkin, CheckinAction
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.models import SettlementDiscussion, SettlementReview
from app.modules.users.models import User

NAMESPACE = UUID("20139bc1-02b3-48e9-aec0-67b22ddf4815")
WORKER_LOCK = 730015


def receipt(
    kind: str,
    target: UUID,
    recipient: UUID,
    due: datetime,
    now: datetime,
    role: str = "",
) -> UUID:
    """One receipt per recipient, deadline, step, phase and UTC calendar day."""
    phase = "overdue" if due < now else "upcoming"
    return uuid5(
        NAMESPACE,
        f"{kind}:{target}:{recipient}:{role}:{due.astimezone(UTC).isoformat()}:"
        f"{phase}:{now.astimezone(UTC).date()}",
    )


def candidates(
    session: Session,
    now: datetime,
    *,
    hours: int,
    limit: int,
) -> Sequence[RowMapping]:
    from app.modules.work_management.models import WorkItem, WorkPlan

    owner, manager, person = aliased(User), aliased(User), aliased(Employee)
    cutoff = cast(ReviewCycle.workflow_schedule["input_cutoff_at"].as_string(), DateTime(True))
    verification = cast(
        ReviewCycle.workflow_schedule["verification_due_at"].as_string(), DateTime(True)
    )
    base = (
        select(CycleParticipant.id)
        .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
        .join(Employee, CycleParticipant.employee_id == Employee.id)
        .join(owner, Employee.user_id == owner.id)
        .join(person, Employee.manager_id == person.id)
        .join(manager, person.user_id == manager.id)
        .where(
            ReviewCycle.workflow_mode == "CONTINUOUS",
            ReviewCycle.status == "ACTIVE",
            CycleParticipant.finalized_at.is_(None),
            Employee.employment_status == "ACTIVE",
            person.employment_status == "ACTIVE",
            owner.is_active,
            owner.role.in_(["EMPLOYEE", "MANAGER"]),
            manager.is_active,
            manager.role == "MANAGER",
            owner.id != manager.id,
        )
    )

    def branch(
        kind: str,
        target: Any,
        recipient: Any,
        role: Any,
        due: Any,
        *,
        work: Any = None,
        action: Any = None,
        meeting: Any = None,
    ) -> Any:
        return base.with_only_columns(
            literal("reminder." + kind).label("kind"),
            target.label("target_id"),
            recipient.label("recipient_id"),
            role.label("recipient_role"),
            Employee.id.label("employee_id"),
            ReviewCycle.id.label("cycle_id"),
            WorkPlan.id.label("work_plan_id"),
            (work if work is not None else cast(literal(None), WorkItem.id.type)).label(
                "work_item_id"
            ),
            (action if action is not None else cast(literal(None), WorkItem.id.type)).label(
                "checkin_action_id"
            ),
            (meeting if meeting is not None else cast(literal(None), WorkItem.id.type)).label(
                "checkin_id"
            ),
            cast(literal(None), WorkItem.id.type).label("assignment_id"),
            due.label("due_at"),
            maintain_column_froms=True,
        ).join(WorkPlan, WorkPlan.participant_id == CycleParticipant.id)

    manager_step = WorkItem.status.in_(["PROPOSED", "SUBMITTED"]) | WorkItem.blocked
    work = (
        branch(
            "work",
            WorkItem.id,
            case((manager_step, manager.id), else_=owner.id),
            case((manager_step, manager.role), else_=owner.role),
            WorkItem.due_at,
            work=WorkItem.id,
        )
        .join(WorkItem, WorkItem.plan_id == WorkPlan.id)
        .where(
            WorkItem.status.notin_(["ACCEPTED", "CANCELLED"]),
            now <= case((WorkItem.status == "SUBMITTED", verification), else_=cutoff),
        )
    )
    recipient = aliased(User)
    action = (
        branch(
            "support",
            CheckinAction.id,
            recipient.id,
            recipient.role,
            CheckinAction.due_at,
            action=CheckinAction.id,
            meeting=CheckinAction.checkin_id,
        )
        .join(CheckinAction, CheckinAction.plan_id == WorkPlan.id)
        .join(Checkin, Checkin.id == CheckinAction.checkin_id)
        .join(
            recipient,
            recipient.id
            == case(
                (CheckinAction.status == "SUBMITTED", CheckinAction.reviewer_id),
                else_=CheckinAction.owner_id,
            ),
        )
        .where(
            CheckinAction.status.notin_(["DONE", "CANCELLED"]),
            Checkin.status != "CANCELLED",
            now <= verification,
            recipient.is_active,
            recipient.role.in_(["EMPLOYEE", "MANAGER"]),
            recipient.id.in_([owner.id, manager.id]),
        )
    )
    review = (
        branch(
            "response",
            SettlementReview.id,
            owner.id,
            owner.role,
            SettlementReview.response_due_at,
        )
        .join(SettlementReview, SettlementReview.plan_id == WorkPlan.id)
        .where(
            SettlementReview.status == "PUBLISHED",
            now <= SettlementReview.response_due_at,
            ~select(SettlementDiscussion.id)
            .where(
                SettlementDiscussion.review_id == SettlementReview.id,
                SettlementDiscussion.kind == "ACKNOWLEDGE",
                SettlementDiscussion.author_id == owner.id,
                SettlementDiscussion.publication_id.in_(
                    select_publication(SettlementReview.id, SettlementReview.publication)
                ),
            )
            .exists(),
        )
    )
    # Feedback uses its own assigned-reader scope, including a legitimately assigned ADMIN.
    reviewer, reviewer_employee = aliased(User), aliased(Employee)
    feedback = (
        select(
            literal("reminder.feedback").label("kind"),
            FeedbackAssignment.id.label("target_id"),
            reviewer.id.label("recipient_id"),
            reviewer.role.label("recipient_role"),
            CycleParticipant.employee_id.label("employee_id"),
            ReviewCycle.id.label("cycle_id"),
            cast(literal(None), WorkPlan.id.type).label("work_plan_id"),
            cast(literal(None), WorkPlan.id.type).label("work_item_id"),
            cast(literal(None), WorkPlan.id.type).label("checkin_action_id"),
            cast(literal(None), WorkPlan.id.type).label("checkin_id"),
            FeedbackAssignment.id.label("assignment_id"),
            func.least(FeedbackAssignment.due_at, cutoff).label("due_at"),
        )
        .select_from(FeedbackAssignment)
        .join(CycleParticipant, FeedbackAssignment.participant_id == CycleParticipant.id)
        .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
        .join(reviewer, FeedbackAssignment.reviewer_id == reviewer.id)
        .join(reviewer_employee, FeedbackAssignment.reviewer_employee_id == reviewer_employee.id)
        .where(
            ReviewCycle.workflow_mode == "CONTINUOUS",
            ReviewCycle.status == "ACTIVE",
            CycleParticipant.finalized_at.is_(None),
            FeedbackAssignment.status == "OPEN",
            reviewer.is_active,
            reviewer_employee.user_id == reviewer.id,
            reviewer_employee.employment_status == "ACTIVE",
            now <= cutoff,
        )
    )
    hr = aliased(User)
    backlog = (
        select(CycleParticipant.id)
        .where(
            CycleParticipant.cycle_id == ReviewCycle.id,
            CycleParticipant.finalized_at.is_(None),
        )
        .exists()
    )
    coordination = (
        select(
            literal("reminder.coordination").label("kind"),
            ReviewCycle.id.label("target_id"),
            hr.id.label("recipient_id"),
            hr.role.label("recipient_role"),
            cast(literal(None), WorkPlan.id.type).label("employee_id"),
            ReviewCycle.id.label("cycle_id"),
            *[
                cast(literal(None), WorkPlan.id.type).label(name)
                for name in (
                    "work_plan_id",
                    "work_item_id",
                    "checkin_action_id",
                    "checkin_id",
                    "assignment_id",
                )
            ],
            verification.label("due_at"),
        )
        .select_from(ReviewCycle)
        .join(hr, hr.role == "HR")
        .where(
            hr.is_active,
            ReviewCycle.workflow_mode == "CONTINUOUS",
            ReviewCycle.status == "ACTIVE",
            now > verification,
            backlog,
        )
    )
    all_rows = union_all(work, action, review, feedback, coordination).subquery()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    phase = case((all_rows.c.due_at < now, "overdue"), else_="upcoming")
    delivered = (
        select(Notification.id)
        .join(AuditLog, Notification.event_id == AuditLog.id)
        .where(
            Notification.recipient_id == all_rows.c.recipient_id,
            Notification.recipient_role == all_rows.c.recipient_role,
            Notification.kind == all_rows.c.kind,
            Notification.created_at >= today,
            Notification.created_at < today + timedelta(days=1),
            AuditLog.action == "reminder.sent",
            AuditLog.entity_id == cast(all_rows.c.target_id, String),
            cast(AuditLog.metadata_["due_at"].as_string(), DateTime(True)) == all_rows.c.due_at,
            AuditLog.metadata_["phase"].as_string() == phase,
        )
        .exists()
    )
    return (
        session.execute(
            select(all_rows)
            .where(
                all_rows.c.due_at <= now + timedelta(hours=hours),
                ~delivered,
            )
            .order_by(
                all_rows.c.due_at,
                all_rows.c.kind,
                all_rows.c.target_id,
                all_rows.c.recipient_id,
            )
            .limit(limit)
        )
        .mappings()
        .all()
    )


def select_publication(review_id: Any, number: Any) -> Select[UUID]:
    from app.modules.review_settlement.models import SettlementPublication

    return (
        select(SettlementPublication.id)
        .where(SettlementPublication.review_id == review_id, SettlementPublication.number == number)
        .correlate(SettlementReview)
    )


def write_notifications(session: Session, rows: list[dict[str, object]]) -> None:
    session.execute(insert(Notification), rows)


def run_once(
    session: Session,
    *,
    now: datetime | None = None,
    hours: int = 24,
    limit: int = 100,
) -> dict[str, str | int]:
    """The optional clock is for service tests, never exposed through HTTP or CLI."""
    if not 1 <= hours <= 72 or not 1 <= limit <= 200:
        raise ValueError("Invalid reminder batch bounds")
    instant = now or datetime.now(UTC)
    if instant.tzinfo is None:
        raise ValueError("A timezone-aware clock is required")
    instant = instant.astimezone(UTC)
    with session.begin():
        if not session.scalar(select(func.pg_try_advisory_xact_lock(WORKER_LOCK))):
            return {"status": "busy", "sent": 0}
        if not session.scalar(select(func.pg_try_advisory_xact_lock(ORGANIZATION_WRITE_LOCK))):
            return {"status": "busy", "sent": 0}
        session.execute(text("SET LOCAL lock_timeout = '250ms'"))
        session.execute(text("SET LOCAL statement_timeout = '5s'"))
        # Organization -> active admins is the same order as domain commands.
        # User-management changes also lock admins, so recipient roles cannot race delivery.
        session.execute(
            select(User.id)
            .where(
                User.role == "ADMIN",
                User.is_active,
            )
            .order_by(User.id)
            .with_for_update()
        )
        rows = candidates(session, instant, hours=hours, limit=limit)
        if not rows:
            return {"status": "ok", "sent": 0}
        audits, notices = [], []
        for row in rows:
            due = row["due_at"]
            event_id = receipt(
                row["kind"],
                row["target_id"],
                row["recipient_id"],
                due,
                instant,
                row["recipient_role"],
            )
            audits.append(
                {
                    "id": event_id,
                    "actor_id": None,
                    "action": "reminder.sent",
                    "entity_type": "reminder_target",
                    "entity_id": str(row["target_id"]),
                    "request_id": f"reminder:{event_id}",
                    "created_at": instant,
                    "metadata": {
                        "due_at": due.astimezone(UTC).isoformat(),
                        "phase": "overdue" if due < instant else "upcoming",
                    },
                }
            )
            notices.append(
                {
                    "event_id": event_id,
                    "created_at": instant,
                    **{
                        k: row[k]
                        for k in (
                            "recipient_id",
                            "recipient_role",
                            "kind",
                            "employee_id",
                            "cycle_id",
                            "work_plan_id",
                            "work_item_id",
                            "checkin_action_id",
                            "checkin_id",
                            "assignment_id",
                        )
                    },
                }
            )
        created = set(
            session.scalars(
                insert(type_cast(Table, AuditLog.__table__))
                .values(audits)
                .on_conflict_do_nothing(index_elements=[AuditLog.id])
                .returning(AuditLog.id)
            )
        )
        new = [row for row in notices if row["event_id"] in created]
        if new:
            write_notifications(session, new)
            signal(
                session,
                {
                    row["recipient_id"]
                    for row in rows
                    if receipt(
                        row["kind"],
                        row["target_id"],
                        row["recipient_id"],
                        row["due_at"],
                        instant,
                        row["recipient_role"],
                    )
                    in created
                },
            )
        return {"status": "ok", "sent": len(new)}
