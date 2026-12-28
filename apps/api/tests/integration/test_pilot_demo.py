import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.cli.legacy.seed_demo import DemoConflict
from app.cli.legacy.seed_pilot_demo import PilotDemo, seed_pilot_demo
from app.models import (
    AuditLog,
    AuthSession,
    CycleParticipant,
    Department,
    Employee,
    EmployeeKPI,
    FeedbackAssignment,
    KPIDefinition,
    ProgressSnapshot,
    ReviewCycle,
    User,
    WorkGoal,
    WorkItem,
    WorkPlan,
)
from app.modules.progress.models import Checkin, CheckinAction, Measurement

from .test_handover_demo import fingerprint


def test_pilot_is_service_created_realistic_and_repeat_preserves_every_table(auth_engine):
    assert seed_pilot_demo(auth_engine)
    with Session(auth_engine) as session:
        for model, count in (
            (User, 62),
            (Employee, 60),
            (Department, 8),
            (KPIDefinition, 32),
            (CycleParticipant, 52),
            (WorkPlan, 52),
            (WorkGoal, 208),
            (WorkItem, 208),
            (Measurement, 260),
            (Checkin, 60),
            (CheckinAction, 16),
            (FeedbackAssignment, 104),
            (EmployeeKPI, 0),
        ):
            assert session.scalar(select(func.count()).select_from(model)) == count, model.__name__
        assert session.scalar(select(ReviewCycle.workflow_mode)) == "CONTINUOUS"
        assert session.scalar(select(ReviewCycle.status)) == "ACTIVE"
        assert (
            session.scalar(
                select(func.count())
                .select_from(AuthSession)
                .where(AuthSession.revoked_at.is_(None))
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count())
                .select_from(Measurement)
                .where(Measurement.status == "VERIFIED")
            )
            == 208
        )
        for status in ("TODO", "IN_PROGRESS", "SUBMITTED", "ACCEPTED"):
            assert (
                session.scalar(
                    select(func.count()).select_from(WorkItem).where(WorkItem.status == status)
                )
                == 52
            )
        versions = (
            select(
                ProgressSnapshot.plan_id,
                func.max(ProgressSnapshot.version).label("latest"),
            )
            .group_by(ProgressSnapshot.plan_id)
            .subquery()
        )
        latest = session.scalars(
            select(ProgressSnapshot).join(
                versions,
                (ProgressSnapshot.plan_id == versions.c.plan_id)
                & (ProgressSnapshot.version == versions.c.latest),
            )
        ).all()
        assert len(latest) == 52
        for snapshot in latest:
            assert {g["method"]: g["actual"] for g in snapshot.data["goals"]} == {
                "SUM": "3.0000",
                "RATIO": "80.00",
                "LAST": "50.0000",
                "MILESTONE": "30.00",
            }
        context = session.scalar(select(User).where(User.email == "care01.pilot@example.com"))
        assert context and context.role == "EMPLOYEE"
        # Record a user change: repeat must never reset it.
        session.get(
            Employee, session.scalar(select(Employee.id).where(Employee.user_id == context.id))
        ).display_name = "Tên đã sửa khi thực hành"
        session.commit()
    before = fingerprint(auth_engine)
    assert not seed_pilot_demo(auth_engine)
    assert fingerprint(auth_engine) == before


def test_pilot_refuses_existing_company_without_writes(world):
    before = fingerprint(world.engine)
    with pytest.raises(DemoConflict):
        seed_pilot_demo(world.engine)
    assert fingerprint(world.engine) == before


def test_pilot_requires_explicit_isolated_database(auth_engine):
    engine = create_engine(auth_engine.url.set(database="company"))
    try:
        with pytest.raises(DemoConflict, match="isolated _test"):
            seed_pilot_demo(engine)
    finally:
        engine.dispose()


def test_pilot_partial_process_failure_rolls_back_foundation_and_work(auth_engine, monkeypatch):
    original = PilotDemo.seed_staff

    def fail(self, *args):
        original(self, *args)
        raise RuntimeError("pilot late failure")

    monkeypatch.setattr(PilotDemo, "seed_staff", fail)
    with pytest.raises(RuntimeError, match="pilot late failure"):
        seed_pilot_demo(auth_engine)
    with Session(auth_engine) as session:
        for model in (User, Employee, Department, WorkItem, WorkPlan, Measurement, AuditLog):
            assert session.scalar(select(func.count()).select_from(model)) == 0


def test_pilot_refuses_other_fixture_marker(auth_engine):
    from app.cli.legacy.seed_continuous_demo import seed_continuous_demo

    assert seed_continuous_demo(auth_engine)
    before = fingerprint(auth_engine)
    with pytest.raises(DemoConflict):
        seed_pilot_demo(auth_engine)
    assert fingerprint(auth_engine) == before
