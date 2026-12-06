from decimal import Decimal
from typing import Any

from sqlalchemy import Numeric, cast, func, select
from sqlalchemy.orm import Session

from app.modules.employees.models import Employee
from app.modules.employees.repository import employee_scope
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.models import SettlementPublication, SettlementReview
from app.modules.users.models import User


def metrics(session: Session, actor: User, cycle: ReviewCycle) -> dict[str, Any]:
    scored = SettlementPublication.outcome == "SCORED"
    final_score = cast(SettlementPublication.result["final_score"].astext, Numeric(20, 2))
    count, sample, insufficient, average = session.execute(
        select(
            func.count(),
            func.count().filter(scored),
            func.count().filter(~scored),
            func.avg(final_score).filter(scored),
        )
        .select_from(SettlementReview)
        .join(CycleParticipant, SettlementReview.participant_id == CycleParticipant.id)
        .join(Employee, CycleParticipant.employee_id == Employee.id)
        .join(
            SettlementPublication,
            (SettlementPublication.review_id == SettlementReview.id)
            & (SettlementPublication.number == SettlementReview.publication),
        )
        .where(
            CycleParticipant.cycle_id == cycle.id,
            employee_scope(actor),
            SettlementReview.status == "FINALIZED",
            SettlementReview.finalized_at == CycleParticipant.finalized_at,
        )
    ).one()
    from app.modules.dashboard.service import rounded

    return {
        "finalized": count,
        "scored": sample,
        "insufficient_data": insufficient,
        "average": str(rounded(Decimal(average))) if average is not None else None,
    }
