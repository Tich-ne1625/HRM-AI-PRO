from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import case, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.employees.models import Employee
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.models import SettlementPublication, SettlementReview
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import WorkPlan


def queue(
    session: Session,
    actor: User,
    cycle_id: UUID,
    *,
    page: int,
    state: str | None = None,
    q: str = "",
    department: str = "",
    manager: str = "",
) -> dict[str, Any]:
    with session.begin():
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        if actor.role != UserRole.HR:
            raise ApiError(403, "forbidden", "Only HR coordinates the settlement queue")
        cycle = session.get(ReviewCycle, cycle_id)
        if not cycle or cycle.workflow_mode != "CONTINUOUS":
            raise ApiError(404, "cycle_not_found", "Continuous cycle not found")
        assert cycle.workflow_schedule is not None
        stale = or_(
            SettlementPublication.bundle["settlement_version"].as_integer()
            != SettlementReview.source_version,
            SettlementPublication.bundle["evidence_version"].as_integer()
            != CycleParticipant.evidence_version,
            SettlementPublication.bundle["progress"]["version"].as_integer()
            != WorkPlan.measurement_version,
        )
        stage = case(
            (SettlementReview.status == "FINALIZED", "FINALIZED"),
            (SettlementReview.publication.is_(None), "PREPARING"),
            (stale, "STALE"),
            else_=SettlementReview.status,
        )
        query = (
            select(CycleParticipant, Employee, SettlementReview, WorkPlan, stage.label("stage"))
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .outerjoin(WorkPlan, WorkPlan.participant_id == CycleParticipant.id)
            .outerjoin(SettlementReview, SettlementReview.participant_id == CycleParticipant.id)
            .outerjoin(
                SettlementPublication,
                (SettlementPublication.review_id == SettlementReview.id)
                & (SettlementPublication.number == SettlementReview.publication),
            )
            .where(CycleParticipant.cycle_id == cycle_id)
        )
        if state:
            query = query.where(stage == state)
        if q.strip():
            query = query.where(
                or_(
                    Employee.display_name.icontains(q.strip(), autoescape=True),
                    Employee.employee_code.icontains(q.strip(), autoescape=True),
                )
            )
        if department.strip():
            query = query.where(
                CycleParticipant.snapshot["department_name"].astext.icontains(
                    department.strip(), autoescape=True
                )
            )
        if manager.strip():
            query = query.where(
                CycleParticipant.snapshot["manager_display_name"].astext.icontains(
                    manager.strip(), autoescape=True
                )
            )
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = session.execute(
            query.order_by(Employee.employee_code, CycleParticipant.id)
            .offset((page - 1) * 20)
            .limit(20)
        ).all()
        return {
            "total": total,
            "page": page,
            "page_size": 20,
            "items": [
                {
                    "participant_id": participant.id,
                    "employee_id": employee.id,
                    "employee_code": employee.employee_code,
                    "display_name": employee.display_name,
                    "department_name": (participant.snapshot or {}).get("department_name", ""),
                    "manager_name": (participant.snapshot or {}).get("manager_display_name", ""),
                    "status": state_name,
                    "response_due_at": review.response_due_at if review else None,
                    "has_plan": plan is not None,
                    "can_assign_feedback": cycle.status == "ACTIVE"
                    and participant.finalized_at is None
                    and datetime.now(UTC)
                    <= datetime.fromisoformat(str(cycle.workflow_schedule["input_cutoff_at"])),
                }
                for participant, employee, review, plan, state_name in rows
            ],
        }
