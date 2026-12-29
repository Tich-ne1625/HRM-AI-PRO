"""Development-only demo convenience endpoints (strictly disabled in production)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, cast
from uuid import UUID, uuid4

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db_session
from app.core.errors import ApiError
from app.core.policies import AuthContext, get_auth_context
from app.core.security import TokenService, hash_opaque_token, new_opaque_token
from app.models import (
    AuthSession,
    CycleParticipant,
    CycleStatus,
    Employee,
    FeedbackAssignment,
    Measurement,
    ReviewCycle,
    SettlementReview,
    User,
    UserRole,
    WorkItem,
    WorkPlan,
)
from app.modules.audit.service import AuditWriter
from app.modules.auth.cookies import clear_auth_cookies, set_auth_cookies
from app.modules.auth.repository import AuthSessionRepository
from app.modules.auth.router import require_csrf, require_same_origin
from app.modules.auth.service import AuthResult
from app.modules.feedback.models import AssignmentStatus
from app.modules.users.presenters import current_user
from app.modules.users.repository import UserRepository

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])
Database = Annotated[Session, Depends(get_db_session)]


class SwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)


class AdvanceCycleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Literal["VERIFICATION_DUE", "RESPONSE_DUE", "RESET_SCHEDULE"]


def _require_demo(request: Request) -> Settings:
    settings = cast(Settings, request.app.state.settings)
    if not settings.demo_mode or settings.app_env == "production":
        raise ApiError(404, "not_found", "Demo endpoints are disabled")
    return settings


@router.get("/status")
def demo_status(request: Request, response: Response, session: Database) -> dict[str, object]:
    response.headers["Cache-Control"] = "no-store"
    settings = cast(Settings, request.app.state.settings)
    enabled = settings.demo_mode and settings.app_env != "production"
    if not enabled:
        return {
            "demo_mode": False,
            "ai_mode": settings.effective_ai_mode,
            "accounts": [],
        }

    with session.begin():
        rows = session.execute(
            select(User, Employee)
            .outerjoin(Employee, Employee.user_id == User.id)
            .where(User.is_active.is_(True))
            .order_by(User.role, User.email)
        ).all()
        fb_counts = dict(
            session.execute(
                select(FeedbackAssignment.reviewer_id, func.count())
                .join(CycleParticipant, FeedbackAssignment.participant_id == CycleParticipant.id)
                .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
                .where(
                    FeedbackAssignment.status == AssignmentStatus.OPEN,
                    CycleParticipant.finalized_at.is_(None),
                    ReviewCycle.status == CycleStatus.ACTIVE,
                )
                .group_by(FeedbackAssignment.reviewer_id)
            ).all()
        )
        submitted_work_by_mgr = dict(
            session.execute(
                select(WorkItem.reviewer_id, func.count())
                .where(WorkItem.status == "SUBMITTED")
                .group_by(WorkItem.reviewer_id)
            ).all()
        )
        submitted_meas_by_mgr = dict(
            session.execute(
                select(Employee.manager_id, func.count())
                .select_from(Measurement)
                .join(WorkPlan, Measurement.plan_id == WorkPlan.id)
                .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
                .join(Employee, CycleParticipant.employee_id == Employee.id)
                .where(Measurement.status == "SUBMITTED", Employee.manager_id.is_not(None))
                .group_by(Employee.manager_id)
            ).all()
        )
        open_work_by_emp = dict(
            session.execute(
                select(Employee.user_id, func.count())
                .select_from(WorkItem)
                .join(WorkPlan, WorkItem.plan_id == WorkPlan.id)
                .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
                .join(Employee, CycleParticipant.employee_id == Employee.id)
                .where(
                    WorkItem.status.in_(["PROPOSED", "TODO", "IN_PROGRESS", "CHANGES_REQUESTED"]),
                    Employee.user_id.is_not(None),
                )
                .group_by(Employee.user_id)
            ).all()
        )
        accounts = []
        for user, emp in rows:
            pending_items: list[str] = []
            if user.role == UserRole.MANAGER and emp is not None:
                w_count = int(submitted_work_by_mgr.get(user.id, 0) or 0)
                m_count = int(submitted_meas_by_mgr.get(emp.id, 0) or 0)
                if w_count:
                    pending_items.append(f"{w_count} việc chờ duyệt")
                if m_count:
                    pending_items.append(f"{m_count} số đo chờ xác minh")
            if user.role == UserRole.EMPLOYEE:
                o_count = int(open_work_by_emp.get(user.id, 0) or 0)
                if o_count:
                    pending_items.append(f"{o_count} việc đang mở")
            fb_count = int(fb_counts.get(user.id, 0) or 0)
            if fb_count:
                pending_items.append(f"{fb_count} phản hồi chờ")
            accounts.append(
                {
                    "email": user.email,
                    "role": user.role.value,
                    "display_name": emp.display_name if emp else user.email.split("@")[0],
                    "summary": " · ".join(pending_items)
                    if pending_items
                    else "Sẵn sàng trải nghiệm",
                }
            )
    return {
        "demo_mode": True,
        "ai_mode": settings.effective_ai_mode,
        "accounts": accounts,
    }


@router.post("/switch", dependencies=[Depends(require_same_origin)])
def demo_switch(
    body: SwitchRequest,
    request: Request,
    response: Response,
    session: Database,
) -> dict[str, object]:
    settings = _require_demo(request)
    try:
        normalized = validate_email(body.email, check_deliverability=False).normalized.casefold()
    except EmailNotValidError as error:
        raise ApiError(422, "validation_error", "Invalid email") from error

    tokens = TokenService(
        settings.access_signing_key, access_token_minutes=settings.access_token_minutes
    )
    with session.begin():
        user = UserRepository(session).get_by_normalized_email(normalized, for_update=True)
        if user is None or not user.is_active:
            raise ApiError(404, "user_not_found", "Demo account is unavailable")
        family_id = uuid4()
        refresh_token, csrf_token = new_opaque_token(), new_opaque_token()
        expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_session_days)
        AuthSessionRepository(session).add(
            AuthSession(
                user_id=user.id,
                family_id=family_id,
                token_hash=hash_opaque_token(refresh_token),
                csrf_hash=hash_opaque_token(csrf_token),
                expires_at=expires_at,
            )
        )
        AuditWriter().record(
            session,
            user.id,
            "auth.demo_switched",
            "user",
            str(user.id),
            request.state.request_id,
            {"role": user.role.value},
        )
        result = AuthResult(
            user=current_user(session, user),
            access_token=SecretStr(tokens.create_access_token(user.id, family_id)),
            refresh_token=SecretStr(refresh_token),
            csrf_token=SecretStr(csrf_token),
            expires_at=expires_at,
        )
    set_auth_cookies(response, result, settings)
    response.headers["Cache-Control"] = "no-store"
    return result.user.model_dump(mode="json")


@router.post("/advance-cycle/{cycle_id}", dependencies=[Depends(require_same_origin)])
def advance_cycle_timeline(
    cycle_id: UUID,
    body: AdvanceCycleRequest,
    context: Annotated[AuthContext, Depends(get_auth_context)],
    request: Request,
    session: Database,
) -> dict[str, object]:
    _require_demo(request)
    require_csrf(request, context.session)
    if context.user.role not in {UserRole.HR, UserRole.MANAGER}:
        raise ApiError(403, "forbidden", "HR or Manager role required")

    now = datetime.now(UTC)
    with session.begin():
        cycle = session.get(ReviewCycle, cycle_id, with_for_update=True, populate_existing=True)
        if cycle is None or cycle.workflow_mode != "CONTINUOUS" or not cycle.workflow_schedule:
            raise ApiError(404, "cycle_not_found", "Continuous cycle not found")
        schedule = dict(cycle.workflow_schedule)
        if body.stage == "VERIFICATION_DUE":
            schedule["acknowledgement_due_at"] = (now - timedelta(days=10)).isoformat()
            schedule["input_cutoff_at"] = (now - timedelta(hours=3)).isoformat()
            schedule["verification_due_at"] = (now - timedelta(hours=1)).isoformat()
            schedule["response_due_at"] = (now + timedelta(hours=72)).isoformat()
            cycle.workflow_schedule = schedule
        elif body.stage == "RESPONSE_DUE":
            past_due = now - timedelta(hours=1)
            raw_verify = schedule.get("verification_due_at")
            already_past_verify = False
            if isinstance(raw_verify, str):
                parsed_verify = datetime.fromisoformat(raw_verify)
                if parsed_verify.tzinfo is None:
                    parsed_verify = parsed_verify.replace(tzinfo=UTC)
                already_past_verify = parsed_verify <= now
            if not already_past_verify:
                schedule["acknowledgement_due_at"] = (now - timedelta(days=10)).isoformat()
                schedule["input_cutoff_at"] = (now - timedelta(hours=5)).isoformat()
                schedule["verification_due_at"] = (now - timedelta(hours=3)).isoformat()
                schedule["response_due_at"] = past_due.isoformat()
                cycle.workflow_schedule = schedule
            part_ids = list(
                session.scalars(
                    select(CycleParticipant.id).where(CycleParticipant.cycle_id == cycle.id)
                )
            )
            if part_ids:
                reviews = list(
                    session.scalars(
                        select(SettlementReview).where(
                            SettlementReview.participant_id.in_(part_ids)
                        )
                    )
                )
                for sr in reviews:
                    if sr.status != "FINALIZED" and sr.finalized_at is None:
                        sr.response_due_at = past_due
        else:
            schedule["acknowledgement_due_at"] = (now - timedelta(days=10)).isoformat()
            schedule["input_cutoff_at"] = (now + timedelta(days=46)).isoformat()
            schedule["verification_due_at"] = (now + timedelta(days=50)).isoformat()
            schedule["response_due_at"] = (now + timedelta(days=55)).isoformat()
            cycle.workflow_schedule = schedule

        cycle.version += 1
        AuditWriter().record(
            session,
            context.user.id,
            "review_cycle.demo_timeline_advanced",
            "review_cycle",
            str(cycle.id),
            request.state.request_id,
            {"version": cycle.version, "status": body.stage},
        )
    return {"cycle_id": str(cycle_id), "stage": body.stage, "schedule": schedule}


@router.post("/reset", dependencies=[Depends(require_same_origin)])
def reset_demo_dataset(request: Request, response: Response) -> dict[str, object]:
    settings = _require_demo(request)
    if settings.app_env != "development":
        raise ApiError(403, "forbidden", "Reset is allowed only in development")
    from app.cli.seed_showcase import seed_showcase

    seed_showcase(request.app.state.engine, settings.demo_password, reset=True)
    clear_auth_cookies(response, settings)
    response.headers["Cache-Control"] = "no-store"
    return {"status": "reset_complete"}
