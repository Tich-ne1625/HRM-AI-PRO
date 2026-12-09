from datetime import UTC, datetime

from sqlalchemy import DateTime, cast, select
from sqlalchemy.orm import Session, aliased

from app.modules.employees.models import Employee
from app.modules.notifications.schemas import WorkItem as Task
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import (
    GoalAmendment,
    WorkDeadlineRequest,
    WorkItem,
    WorkPlan,
)
from app.modules.work_management.repository import participant_query


def pending_tasks(session: Session, user: User) -> tuple[list[Task], bool]:
    """Derived workflow inbox; no writes and no claims of scheduled/offline reminders."""
    items: list[Task] = []
    participants = session.execute(
        participant_query(user)
        .outerjoin(WorkPlan, WorkPlan.participant_id == CycleParticipant.id)
        .where(WorkPlan.id.is_(None) | (WorkPlan.acknowledged_revision.is_(None)))
        .order_by(CycleParticipant.id)
        .limit(21)
    ).all()
    truncated = len(participants) > 20
    for participant, employee, cycle in participants[:20]:
        plan = session.scalar(select(WorkPlan).where(WorkPlan.participant_id == participant.id))
        manager = user.role == UserRole.MANAGER and employee.user_id != user.id
        title = (
            "Chuẩn bị / thống nhất kế hoạch"
            if manager
            else "Xem và xác nhận kế hoạch"
            if employee.user_id == user.id
            else "Theo dõi kế hoạch chưa được xác nhận"
        )
        items.append(
            Task(
                id=f"plan:{participant.id}",
                title=title,
                detail=f"{employee.display_name} · {cycle.name}",
                href=f"/work-management?plan={plan.id}"
                if plan
                else f"/work-management?cycle_id={cycle.id}",
                waiting=not manager and (not plan or plan.status != "APPROVED"),
            )
        )
    if user.role not in {UserRole.MANAGER, UserRole.EMPLOYEE}:
        return items, truncated
    base = participant_query(user, hr=False).subquery()
    query = (
        select(WorkItem, base.c.display_name, base.c.user_id)
        .join(WorkPlan, WorkItem.plan_id == WorkPlan.id)
        .join(base, WorkPlan.participant_id == base.c.id)
        .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
        .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
        .where(
            ReviewCycle.status == "ACTIVE",
            CycleParticipant.finalized_at.is_(None),
            WorkItem.status.notin_(["ACCEPTED", "CANCELLED"]),
        )
        .order_by(WorkItem.due_at, WorkItem.id)
        .limit(21)
    )
    rows = session.execute(query).all()
    for work, name, owner in rows[:20]:
        manager_step = work.status in {"SUBMITTED", "PROPOSED"} or work.blocked
        title = (
            "Hỗ trợ gỡ vướng"
            if work.blocked
            else "Xác minh bản nộp"
            if work.status == "SUBMITTED"
            else "Duyệt đề xuất việc"
            if work.status == "PROPOSED"
            else "Bổ sung công việc"
            if work.status == "CHANGES_REQUESTED"
            else "Thực hiện công việc"
        )
        items.append(
            Task(
                id=f"work:{work.id}",
                title=title,
                detail=f"{name} · {work.title}",
                href=f"/work-management?item={work.id}",
                waiting=manager_step == (owner == user.id),
            )
        )
    owner_account = aliased(User)
    manager_employee, manager_account = aliased(Employee), aliased(User)
    deadline_rows = session.execute(
        select(WorkDeadlineRequest, WorkItem.title, base.c.display_name)
        .join(WorkItem, WorkDeadlineRequest.work_item_id == WorkItem.id)
        .join(WorkPlan, WorkItem.plan_id == WorkPlan.id)
        .join(base, WorkPlan.participant_id == base.c.id)
        .join(ReviewCycle, base.c.cycle_id == ReviewCycle.id)
        .join(owner_account, owner_account.id == base.c.user_id)
        .join(manager_employee, manager_employee.id == base.c.manager_id)
        .join(manager_account, manager_account.id == manager_employee.user_id)
        .where(
            WorkDeadlineRequest.status == "PENDING",
            WorkDeadlineRequest.reviewer_id == WorkItem.reviewer_id,
            WorkDeadlineRequest.reviewer_id == manager_account.id,
            WorkDeadlineRequest.requested_by == base.c.user_id,
            WorkItem.status.in_(["TODO", "IN_PROGRESS", "CHANGES_REQUESTED"]),
            ReviewCycle.status == "ACTIVE",
            base.c.finalized_at.is_(None),
            base.c.employment_status == "ACTIVE",
            owner_account.is_active,
            owner_account.role.in_(["EMPLOYEE", "MANAGER"]),
            manager_employee.employment_status == "ACTIVE",
            manager_account.is_active,
            manager_account.role == "MANAGER",
            WorkPlan.status == "APPROVED",
            WorkPlan.acknowledged_revision == WorkPlan.revision,
            datetime.now(UTC)
            < cast(ReviewCycle.workflow_schedule["input_cutoff_at"].as_string(), DateTime(True)),
        )
        .order_by(WorkDeadlineRequest.requested_at, WorkDeadlineRequest.id)
        .limit(21)
    ).all()
    for request, title, name in deadline_rows[:20]:
        items.append(
            Task(
                id=f"deadline:{request.id}",
                title="Xử lý đề nghị gia hạn công việc",
                detail=f"{name} · {title}",
                href=f"/work-management?item={request.work_item_id}",
                waiting=user.id != request.reviewer_id,
            )
        )
    amendments = session.execute(
        select(GoalAmendment, base.c.display_name)
        .join(WorkPlan, GoalAmendment.plan_id == WorkPlan.id)
        .join(base, WorkPlan.participant_id == base.c.id)
        .join(ReviewCycle, base.c.cycle_id == ReviewCycle.id)
        .join(owner_account, owner_account.id == base.c.user_id)
        .join(manager_employee, manager_employee.id == base.c.manager_id)
        .join(manager_account, manager_account.id == manager_employee.user_id)
        .where(
            GoalAmendment.status == "PENDING",
            GoalAmendment.requested_by == manager_account.id,
            GoalAmendment.recipient_id == base.c.user_id,
            ReviewCycle.status == "ACTIVE",
            base.c.finalized_at.is_(None),
            base.c.employment_status == "ACTIVE",
            owner_account.is_active,
            owner_account.role.in_(["EMPLOYEE", "MANAGER"]),
            manager_employee.employment_status == "ACTIVE",
            manager_account.is_active,
            manager_account.role == "MANAGER",
            WorkPlan.status == "APPROVED",
            WorkPlan.acknowledged_revision == WorkPlan.revision,
            datetime.now(UTC)
            < cast(ReviewCycle.workflow_schedule["input_cutoff_at"].as_string(), DateTime(True)),
        )
        .order_by(GoalAmendment.created_at, GoalAmendment.id)
        .limit(21)
    ).all()
    for request, name in amendments[:20]:
        items.append(
            Task(
                id=f"goal-change:{request.id}",
                title="Xác nhận đề nghị điều chỉnh mục tiêu KPI",
                detail=f"{name} · xem mục tiêu trước/sau và tác động",
                href=f"/work-management?plan={request.plan_id}",
                waiting=user.id != request.recipient_id,
            )
        )
    return items, truncated or len(rows) > 20 or len(deadline_rows) > 20 or len(amendments) > 20
