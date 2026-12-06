"""Test-clock harness mounted ONLY in the disposable Phase 14 acceptance stack.

Not part of the production Python package. No fake scores or provider responses.
"""

import importlib
from datetime import UTC, timedelta
from datetime import datetime as RealDateTime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.cli.seed_progress_demo import ProgressDemo
from app.core.config import get_settings
from app.core.policies import AuthContext
from app.core.security import hash_opaque_token, new_opaque_token
from app.main import create_app
from app.models import AuditLog, AuthSession, CycleParticipant, ReviewCycle, User
from app.modules.audit.service import AuditWriter
from app.modules.feedback.schemas import AssignmentCreate, FeedbackCreate
from app.modules.feedback.service import FeedbackService
from app.modules.review_settlement.models import SettlementReview
from app.modules.review_settlement.schemas import Disposition
from app.modules.review_settlement.service import SettlementService

settings = get_settings()
if (
    settings.app_env != "test"
    or settings.gemini_enabled
    or make_url(settings.database_url.get_secret_value()).database != "settlement_demo_test"
):
    raise RuntimeError(
        "Phase 14 clock harness requires isolated settlement_demo_test and Gemini off"
    )

DATASET = "continuous-settlement-demo-v1"
CONTROL = "phase14-isolated-control"
_instant: RealDateTime | None = None


class Clock(RealDateTime):
    @classmethod
    def now(cls, tz=None):
        value = _instant or RealDateTime.now(UTC)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)


for module_name in (
    "work_management.service",
    "progress.service",
    "progress.checkins",
    "progress.tasks",
    "feedback.service",
    "review_settlement.service",
    "review_settlement.guards",
    "review_settlement.queue",
    "review_settlement.tasks",
):
    importlib.import_module(f"app.modules.{module_name}").datetime = Clock


class Fixture(ProgressDemo):
    def cycle(self, title: str) -> tuple[UUID, UUID]:
        self.fixture_cycle, self.fixture_participant = super().cycle(
            "[PHASE 14 · MÔ PHỎNG THỜI GIAN] CSKH — đối soát và giải trình"
        )
        return self.fixture_cycle, self.fixture_participant


app = create_app(settings)
with (
    app.state.engine.begin() as connection,
    Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    ) as session,
):
    with session.begin():
        seeded = bool(session.scalar(select(AuditLog.id).where(AuditLog.entity_id == DATASET)))
        if not seeded and session.scalar(select(User.id).limit(1)):
            raise RuntimeError(
                "Use a fresh isolated acceptance database; existing users were not changed"
            )
    if not seeded:
        builder = Fixture(session)
        builder.foundation()
        builder.story()
        contexts = {}
        with session.begin():
            for name in ("hr", "care01", "care.manager"):
                user = builder.contexts[name].user
                family = uuid4()
                auth = AuthSession(
                    user_id=user.id,
                    family_id=family,
                    token_hash=hash_opaque_token(new_opaque_token()),
                    csrf_hash=hash_opaque_token(new_opaque_token()),
                    expires_at=RealDateTime.now(UTC) + timedelta(hours=1),
                )
                session.add(auth)
                session.flush()
                contexts[name] = AuthContext(user, family, auth)
        for name, relation in (("care01", "SELF"), ("care.manager", "MANAGER")):
            with session.begin():
                participant = session.get(CycleParticipant, builder.fixture_participant)
                version = participant.evidence_version
            assignment = FeedbackService(session).create(
                AssignmentCreate.model_validate(
                    {
                        "participant_id": builder.fixture_participant,
                        "reviewer_id": contexts[name].user.id,
                        "relationship": relation,
                        "required": True,
                        "expected_evidence_version": version,
                    }
                ),
                contexts["hr"],
                csrf=builder.csrf,
                request_id=DATASET,
            )
            FeedbackService(session).submit(
                FeedbackCreate(
                    assignment_id=assignment.id,
                    expected_assignment_version=assignment.version,
                    expected_evidence_version=assignment.evidence_version,
                    rating=4,
                    comment="[DỮ LIỆU HƯ CẤU] Phản hồi phục vụ kiểm thử quy trình",
                ),
                contexts[name],
                csrf=builder.csrf,
                request_id=DATASET,
            )
        with session.begin():
            cycle = session.get(ReviewCycle, builder.fixture_cycle)
            _instant = RealDateTime.fromisoformat(
                str(cycle.workflow_schedule["verification_due_at"])
            ) + timedelta(seconds=1)
        with session.begin():
            service = SettlementService(session)
            actor = contexts["care.manager"].user
            review = service.view(actor, *service.load(builder.fixture_participant, actor))
        for source in review["preview"]["evidence"]["excluded_sources"]:
            if source["disposition"] or (
                not source["suspended"]
                and source["status"] not in {"DRAFT", "SUBMITTED", "RETURNED"}
            ):
                continue
            review = SettlementService(session).dispose(
                builder.fixture_participant,
                Disposition(
                    expected_version=review["version"],
                    client_request_id=uuid4(),
                    measurement_id=UUID(source["measurement_id"]),
                    revision_id=UUID(source["revision_id"]),
                    body="[DỮ LIỆU HƯ CẤU] Nguồn chờ/treo chưa đủ xác nhận; "
                    "giữ bản hiệu lực đã xác minh và công bố rõ phần chưa được tính.",
                ),
                contexts["care.manager"],
                builder.csrf,
                DATASET,
            )
        with session.begin():
            for context in contexts.values():
                context.session.revoked_at = RealDateTime.now(UTC)
            AuditWriter().record(
                session, None, "user.demo_seed_completed", "demo_dataset", DATASET, DATASET, {}
            )
    with session.begin():
        cycle = session.scalar(
            select(ReviewCycle)
            .where(ReviewCycle.workflow_mode == "CONTINUOUS")
            .order_by(ReviewCycle.created_at.desc())
        )
        _instant = RealDateTime.fromisoformat(
            str(cycle.workflow_schedule["verification_due_at"])
        ) + timedelta(seconds=1)
        saved = session.scalar(
            select(AuditLog)
            .where(AuditLog.action == "work.demo_clock")
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(1)
        )
        if saved:
            _instant = RealDateTime.fromtimestamp(int(saved.metadata_["version"]), UTC)


class Advance(BaseModel):
    phase: Literal["AFTER_VERIFY", "AFTER_RESPONSE"]


@app.post("/__phase14_test__/clock")
def advance(data: Advance, x_test_control: str = Header("")):
    global _instant
    if x_test_control != CONTROL:
        raise HTTPException(403, "Disposable acceptance controller only")
    with app.state.session_factory.begin() as session:
        if data.phase == "AFTER_RESPONSE":
            due = session.scalar(select(func.max(SettlementReview.response_due_at)))
            if not due:
                raise HTTPException(409, "Publish a result before advancing its response period")
            _instant = max(_instant, due + timedelta(seconds=1))
        AuditWriter().record(
            session,
            None,
            "work.demo_clock",
            "demo_dataset",
            DATASET,
            DATASET,
            {"version": int(_instant.timestamp())},
        )
    return {"label": "MÔ PHỎNG THỜI GIAN — CHỈ TRONG STACK KIỂM THỬ", "now": _instant.isoformat()}
