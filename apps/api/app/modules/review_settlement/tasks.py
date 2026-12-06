from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.employees.models import Employee
from app.modules.notifications.schemas import WorkItem as Task
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.models import SettlementReview
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import WorkPlan
from app.modules.work_management.repository import work_scope


def pending_tasks(session: Session, actor: User) -> tuple[list[Task], bool]:
    if actor.role == UserRole.ADMIN:
        return [], False
    rows = session.execute(
        select(CycleParticipant, Employee, ReviewCycle, SettlementReview)
        .join(Employee, CycleParticipant.employee_id == Employee.id)
        .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
        .join(WorkPlan, WorkPlan.participant_id == CycleParticipant.id)
        .outerjoin(SettlementReview, SettlementReview.participant_id == CycleParticipant.id)
        .where(
            work_scope(actor),
            ReviewCycle.workflow_mode == "CONTINUOUS",
            ReviewCycle.status == "ACTIVE",
            CycleParticipant.finalized_at.is_(None),
        )
        .order_by(CycleParticipant.id)
        .limit(21)
    ).all()
    result = []
    now = datetime.now(UTC)
    for participant, employee, cycle, review in rows[:20]:
        assert cycle.workflow_schedule
        cutoff = datetime.fromisoformat(str(cycle.workflow_schedule["input_cutoff_at"]))
        if now <= cutoff:
            continue
        own = actor.id == employee.user_id
        if own and not (review and review.publication):
            continue
        title = (
            "Xem kết quả và phản hồi"
            if own
            else "Kiểm tra hồ sơ cuối kỳ"
            if actor.role == UserRole.HR
            else "Đối soát / trả lời giải trình cuối kỳ"
        )
        waiting = bool(
            actor.role == UserRole.HR
            and (not review or not review.response_due_at or now <= review.response_due_at)
        )
        result.append(
            Task(
                id=f"settlement:{participant.id}",
                title=title,
                detail=f"{employee.display_name} · {cycle.name}. "
                "Đã đọc không phải đồng ý đánh giá.",
                href=f"/employees/{employee.id}/performance?cycle_id={cycle.id}",
                waiting=waiting,
            )
        )
    return result, len(rows) > 20
