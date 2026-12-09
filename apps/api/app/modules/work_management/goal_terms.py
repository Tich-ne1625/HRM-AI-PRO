"""Current consented targets, independent of immutable measurement methodology."""

from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.work_management.models import GoalAmendment, WorkGoal, WorkPlan


def resolved_specifications(
    session: Session, plan: WorkPlan
) -> tuple[dict[UUID, dict[str, Any]], UUID | None]:
    goals = session.scalars(
        select(WorkGoal).where(WorkGoal.plan_id == plan.id, WorkGoal.revision == plan.revision)
    ).all()
    result = {goal.id: dict(goal.specification) for goal in goals}
    accepted = session.scalar(
        select(GoalAmendment)
        .where(GoalAmendment.plan_id == plan.id, GoalAmendment.status == "ACCEPTED")
        .order_by(GoalAmendment.base_version.desc())
        .limit(1)
    )
    if accepted:
        terms = {UUID(row["goal_id"]): row for row in accepted.after_terms}
        if len(terms) != len(accepted.after_terms) or set(terms) != set(result):
            raise ApiError(
                409, "goal_terms_inconsistent", "The accepted goal allocation is inconsistent"
            )
        for identifier, spec in result.items():
            spec.update(target=terms[identifier]["target"], weight=terms[identifier]["weight"])
    return result, accepted.id if accepted else None


def specifications(session: Session, plan: WorkPlan) -> dict[UUID, dict[str, Any]]:
    return resolved_specifications(session, plan)[0]


def canonical_terms(specs: dict[UUID, dict[str, Any]]) -> list[dict[str, str]]:
    return [
        {
            "goal_id": str(identifier),
            "target": format(Decimal(str(spec["target"])), ".4f"),
            "weight": format(Decimal(str(spec["weight"])), ".2f"),
        }
        for identifier, spec in sorted(specs.items(), key=lambda item: str(item[0]))
    ]
