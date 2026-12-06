"""Read-only collection. Internal bundles must pass a role projection before disclosure."""

import json
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.feedback.models import AssignmentStatus, Feedback, FeedbackAssignment
from app.modules.feedback.summary import coverage
from app.modules.progress.aggregation import digest
from app.modules.progress.models import (
    Checkin,
    CheckinAction,
    Measurement,
    MeasurementRevision,
    ProgressEvent,
)
from app.modules.progress.service import ProgressService
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.engine import ALGORITHM, compute
from app.modules.review_settlement.models import (
    ReconciliationCase,
    SettlementDisposition,
    SettlementReview,
)
from app.modules.settings.schemas import ScoringPolicy
from app.modules.work_management.models import WorkGoal, WorkItem, WorkPlan


def collect(
    session: Session, plan: WorkPlan, participant: CycleParticipant, cycle: ReviewCycle
) -> dict[str, Any]:
    source_count = (
        session.scalar(
            select(func.count()).select_from(Measurement).where(Measurement.plan_id == plan.id)
        )
        or 0
    )
    if source_count > 5000:
        raise ApiError(
            409, "settlement_source_limit", "This review exceeds the supported source budget"
        )
    snapshot = ProgressService(session).snapshot_data(plan)
    known_at = snapshot.pop("known_at")
    specifications: dict[str, dict[str, Any]] = {
        str(g.id): g.specification
        for g in session.scalars(
            select(WorkGoal).where(WorkGoal.plan_id == plan.id, WorkGoal.revision == plan.revision)
        )
    }
    issues: list[dict[str, Any]] = []
    try:
        ScoringPolicy.model_validate(cycle.scoring_policy_snapshot)
    except ValueError:
        issues.append({"code": "scoring_incompatible", "blocking": True})
    verifications = {
        (str(event.measurement_id), event.payload.get("number")): event
        for event in session.scalars(
            select(ProgressEvent)
            .where(ProgressEvent.plan_id == plan.id, ProgressEvent.kind == "measurement.verify")
            .order_by(ProgressEvent.created_at, ProgressEvent.id)
        )
    }
    if plan.status != "APPROVED" or plan.acknowledged_revision != plan.revision:
        issues.append({"code": "plan_not_acknowledged", "blocking": True})
    for goal in snapshot["goals"]:
        for source in goal["sources"]:
            event = verifications.get((source["measurement_id"], source["number"]))
            if event is None:
                issues.append({"code": "source_verification_missing", "blocking": True})
            else:
                source["verification_event_id"] = str(event.id)
                source["verified_at"] = event.created_at.isoformat()
        spec = specifications[goal["goal_id"]]
        goal.update({"weight": spec["weight"], "direction": spec["definition"]["direction"]})
        if goal["actual"] is None:
            issues.append(
                {"code": "measurement_missing", "goal_id": goal["goal_id"], "blocking": False}
            )
    disposed = {
        str(d.revision_id): d.reason
        for d in session.scalars(
            select(SettlementDisposition).where(SettlementDisposition.plan_id == plan.id)
        )
    }
    pending = []
    for row, revision in session.execute(
        select(Measurement, MeasurementRevision)
        .join(
            MeasurementRevision,
            and_(
                MeasurementRevision.measurement_id == Measurement.id,
                MeasurementRevision.number == Measurement.number,
            ),
        )
        .where(Measurement.plan_id == plan.id)
        .order_by(Measurement.id)
    ):
        unresolved = row.status in {"DRAFT", "SUBMITTED", "RETURNED"}
        unresolved = unresolved and row.number != row.effective_number
        excluded = row.suspended or row.retired or unresolved or row.status == "REJECTED"
        if excluded:
            reason = disposed.get(str(revision.id))
            pending.append(
                {
                    "measurement_id": str(row.id),
                    "revision_id": str(revision.id),
                    "status": row.status,
                    "suspended": row.suspended,
                    "retired": row.retired,
                    "number": row.number,
                    "disposition": reason,
                }
            )
            if (unresolved or row.suspended) and not reason:
                issues.append(
                    {
                        "code": "source_needs_disposition",
                        "measurement_id": str(row.id),
                        "source_key": row.source_label,
                        "blocking": True,
                    }
                )
    cases = [
        {"id": str(c.id), "version": c.version, "status": c.status}
        for c in session.scalars(
            select(ReconciliationCase)
            .where(ReconciliationCase.plan_id == plan.id)
            .order_by(ReconciliationCase.id)
        )
    ]
    if any(c["status"] in {"REQUESTED", "APPROVED"} for c in cases):
        issues.append({"code": "reconciliation_open", "blocking": True})
    assignments: list[dict[str, Any]] = []
    for assignment, feedback in session.execute(
        select(FeedbackAssignment, Feedback)
        .outerjoin(Feedback, Feedback.assignment_id == FeedbackAssignment.id)
        .where(FeedbackAssignment.participant_id == participant.id)
        .order_by(FeedbackAssignment.id)
    ):
        if (assignment.status == AssignmentStatus.SUBMITTED) != (feedback is not None):
            issues.append({"code": "feedback_inconsistent", "blocking": True})
        assignments.append(
            {
                "id": str(assignment.id),
                "version": assignment.version,
                "relationship": assignment.relationship.value,
                "required": assignment.required,
                "status": assignment.status.value,
                "rating": feedback.rating if feedback else None,
            }
        )
    if not coverage(session, participant.id).ready:
        issues.append({"code": "feedback_incomplete", "blocking": False})
    outstanding: list[dict[str, Any]] = []
    for work in session.scalars(
        select(WorkItem)
        .where(WorkItem.plan_id == plan.id, WorkItem.status.not_in(["ACCEPTED", "CANCELLED"]))
        .order_by(WorkItem.id)
        .limit(1001)
    ):
        outstanding.append(
            {
                "kind": "WORK",
                "id": str(work.id),
                "title": work.title,
                "status": work.status,
                "due_at": work.due_at.isoformat(),
                "owner": "MANAGER"
                if work.status in {"PROPOSED", "SUBMITTED"} or work.blocked
                else "EMPLOYEE",
            }
        )
    for meeting in session.scalars(
        select(Checkin)
        .where(
            Checkin.plan_id == plan.id,
            Checkin.status != "CANCELLED",
            or_(
                Checkin.status != "PUBLISHED",
                Checkin.clarification_pending,
                Checkin.acknowledged_publication.is_(None),
            ),
        )
        .order_by(Checkin.id)
        .limit(1001)
    ):
        outstanding.append(
            {
                "kind": "CHECKIN",
                "id": str(meeting.id),
                "title": meeting.title,
                "status": meeting.status,
                "due_at": meeting.scheduled_at.isoformat(),
                "owner": "MANAGER"
                if meeting.status != "PUBLISHED" or meeting.clarification_pending
                else "EMPLOYEE",
            }
        )
    for action in session.scalars(
        select(CheckinAction)
        .where(CheckinAction.plan_id == plan.id, CheckinAction.status.not_in(["DONE", "CANCELLED"]))
        .order_by(CheckinAction.id)
        .limit(1001)
    ):
        outstanding.append(
            {
                "kind": "SUPPORT",
                "id": str(action.id),
                "title": "Hành động hỗ trợ đã thống nhất",
                "status": action.status,
                "due_at": action.due_at.isoformat(),
                "owner_user_id": str(
                    action.reviewer_id if action.status == "SUBMITTED" else action.owner_id
                ),
                "owner": "EMPLOYEE"
                if str(action.reviewer_id if action.status == "SUBMITTED" else action.owner_id)
                == str((participant.snapshot or {}).get("user_id"))
                else "MANAGER",
            }
        )
    if len(outstanding) > 1000:
        raise ApiError(
            409, "settlement_source_limit", "This review exceeds the outstanding-work budget"
        )
    bundle = {
        "outstanding": outstanding,
        "settlement_version": session.scalar(
            select(SettlementReview.source_version).where(SettlementReview.plan_id == plan.id)
        )
        or 0,
        "schema_version": 1,
        "algorithm": ALGORITHM,
        "progress": snapshot,
        "participant_id": str(participant.id),
        "subject": participant.snapshot,
        "evidence_version": participant.evidence_version,
        "schedule": cycle.workflow_schedule,
        "policy": cycle.scoring_policy_snapshot,
        "assignments": assignments,
        "excluded_sources": pending,
        "cases": cases,
        "issues": issues,
    }
    result = None
    if not issues:
        try:
            result = compute(
                snapshot["goals"],
                [a["rating"] for a in assignments if a["status"] == "SUBMITTED"],
                dict(cycle.scoring_policy_snapshot or {}),
            )
        except (ValueError, TypeError, KeyError, ZeroDivisionError):
            issues.append({"code": "scoring_incompatible", "blocking": True})
    if (
        len(json.dumps(bundle, ensure_ascii=False, allow_nan=False).encode("utf-8"))
        > 2 * 1024 * 1024
    ):
        raise ApiError(409, "settlement_source_limit", "The review bundle exceeds the byte budget")
    return {
        "bundle": bundle,
        "hash": digest(bundle),
        "known_at": known_at,
        "result": result,
        "issues": issues,
    }


def public_bundle(bundle: dict[str, Any], *, hr: bool) -> dict[str, Any]:
    """Explicit allowlist; never return internal assignments, subject tree or private text."""
    common = {
        "open_optional_count": sum(
            a["status"] == "OPEN" and not a["required"] for a in bundle["assignments"]
        ),
        "outstanding_counts": {
            kind: sum(item["kind"] == kind for item in bundle["outstanding"])
            for kind in ("WORK", "CHECKIN", "SUPPORT")
        },
        "algorithm": bundle["algorithm"],
        "policy": bundle["policy"],
        "issues": [
            {k: v for k, v in issue.items() if k in {"code", "blocking"}}
            for issue in bundle["issues"]
        ],
        "feedback_count": sum(a["status"] == "SUBMITTED" for a in bundle["assignments"]),
    }
    if hr:
        return common
    return {
        **common,
        "progress": bundle["progress"],
        "excluded_sources": bundle["excluded_sources"],
        "outstanding": bundle["outstanding"],
    }


def public_result(result: dict[str, Any] | None, *, hr: bool) -> dict[str, Any] | None:
    if result is None or not hr:
        return result
    return {key: result[key] for key in ("algorithm", "kpi_score", "feedback_score", "final_score")}
