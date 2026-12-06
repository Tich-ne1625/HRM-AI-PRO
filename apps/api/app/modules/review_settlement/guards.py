"""A scoped exception extends measurement deadlines, never authority or source identity."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.progress.models import Measurement
from app.modules.review_settlement.models import ReconciliationCase, ReconciliationScope


def measurement_windows(session: Session, plan_id: UUID) -> dict[UUID, tuple[bool, bool]]:
    now = datetime.now(UTC)
    return {
        source_id: (input_due >= now, verify_due >= now)
        for source_id, input_due, verify_due in session.execute(
            select(
                ReconciliationScope.measurement_id,
                ReconciliationCase.input_due_at,
                ReconciliationCase.verification_due_at,
            )
            .join(ReconciliationCase, ReconciliationScope.case_id == ReconciliationCase.id)
            .where(
                ReconciliationScope.plan_id == plan_id,
                ReconciliationCase.plan_id == plan_id,
                ReconciliationCase.status == "APPROVED",
                ReconciliationCase.verification_due_at >= now,
            )
        )
    }


def measurement_window(session: Session, row: Measurement, *, verification: bool) -> bool:
    return measurement_windows(session, row.plan_id).get(row.id, (False, False))[int(verification)]
