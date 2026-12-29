from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import Settings, get_settings
from app.core.database import get_engine, get_session_factory
from app.core.security import PasswordService, TokenService, hash_opaque_token, new_opaque_token
from app.main import create_app
from app.models import (
    AuthSession,
    Checkin,
    CheckinAction,
    CheckinPreparation,
    CheckinPublication,
    CycleParticipant,
    CycleStatus,
    Department,
    Employee,
    EmploymentStatus,
    EvidenceSubmission,
    Feedback,
    FeedbackAssignment,
    KPIDefinition,
    KPIDirection,
    PlanRevision,
    Position,
    ProgressSnapshot,
    Relationship,
    ReviewCycle,
    User,
    UserRole,
    WorkDeadlineRequest,
    WorkGoal,
    WorkItem,
    WorkPlan,
)
from app.modules.feedback.models import AssignmentStatus
from app.modules.intelligence.router import router as intelligence_router
from app.modules.review_cycles.models import WorkflowMode

ALEMBIC_INI = Path(__file__).resolve().parents[5] / "alembic.ini"


def _drop_all_intelligence_test_tables(engine: Engine) -> None:
    if not (engine.url.database or "").endswith("_test"):
        raise ValueError("Integration tests require an explicitly disposable _test database")
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public'"
            )
        ).scalars().all()
        if rows:
            joined = ", ".join(f'"{name}"' for name in rows)
            conn.execute(text(f"DROP TABLE IF EXISTS {joined} CASCADE"))


@pytest.fixture
def intelligence_engine(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    database_url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL integration tests")
    if not (make_url(database_url).database or "").endswith("_test"):
        pytest.skip("Integration tests require a _test database")

    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AUTH_ACCESS_SECRET", "test-only-signing-key-32-characters")
    monkeypatch.setenv("WEB_ORIGIN", "http://testserver")
    monkeypatch.setenv("EMBEDDING_MODE", "test_hash")
    monkeypatch.setenv("AI_MODE", "demo_mock")
    get_settings.cache_clear()

    engine = get_engine(Settings(_env_file=None))
    _drop_all_intelligence_test_tables(engine)
    config = Config(str(ALEMBIC_INI))
    heads = ScriptDirectory.from_config(config).get_heads()
    assert len(heads) == 1
    command.upgrade(config, heads[0])
    try:
        yield engine
    finally:
        _drop_all_intelligence_test_tables(engine)
        engine.dispose()
        get_settings.cache_clear()


class IntelligenceWorld:
    def __init__(self, app: FastAPI, engine: Engine) -> None:
        self.app = app
        self.engine = engine
        self.users: dict[str, UUID] = {}
        self.employees: dict[str, UUID] = {}
        self.cookies: dict[str, dict[str, str]] = {}
        self.cycle_id: str = ""
        self.plans: dict[str, str] = {}
        self.participants: dict[str, UUID] = {}

    def client(self, name: str = "hr") -> TestClient:
        cookies = self.cookies[name]
        return TestClient(
            self.app,
            cookies=cookies,
            raise_server_exceptions=False,
            headers={
                "Origin": "http://testserver",
                "X-CSRF-Token": cookies["insighthr_csrf"],
            },
        )


@pytest.fixture
def intelligence_world(intelligence_engine: Engine) -> IntelligenceWorld:
    settings = Settings(
        _env_file=None,
        database_url=intelligence_engine.url.render_as_string(hide_password=False),
        app_env="test",
        access_signing_key=SecretStr("test-only-signing-key-32-characters"),
        web_origin="http://testserver",
        embedding_mode="test_hash",
        ai_mode="demo_mock",
    )
    app = create_app(settings)
    if not any(getattr(route, "path", "") == "/api/v1/intelligence/risk" for route in app.routes):
        app.include_router(intelligence_router)
    app.state.engine.dispose()
    app.state.engine = intelligence_engine
    app.state.session_factory = get_session_factory(intelligence_engine)

    world = IntelligenceWorld(app, intelligence_engine)
    now = datetime.now(UTC)
    pwd_hash = PasswordService().hash("demo1234")

    with Session(intelligence_engine) as session, session.begin():
        dept_tech = Department(code="TECH", name="Kỹ thuật")
        dept_sales = Department(code="SALES", name="Kinh doanh")
        pos_lead = Position(code="LEAD", title="Trưởng nhóm")
        pos_staff = Position(code="STAFF", title="Chuyên viên")
        session.add_all([dept_tech, dept_sales, pos_lead, pos_staff])
        session.flush()

        for key, role in (
            ("admin", UserRole.ADMIN),
            ("hr", UserRole.HR),
            ("mgr_tech", UserRole.MANAGER),
            ("mgr_sales", UserRole.MANAGER),
            ("alice", UserRole.EMPLOYEE),
            ("bob", UserRole.EMPLOYEE),
            ("carol", UserRole.EMPLOYEE),
            ("unlinked", UserRole.EMPLOYEE),
        ):
            user = User(
                email=f"{key}@example.com",
                role=role,
                password_hash=pwd_hash,
                is_active=True,
            )
            session.add(user)
            session.flush()
            world.users[key] = user.id

        emp_specs = (
            ("mgr_tech", "EMP-MGR-T", "Quản lý Kỹ thuật", dept_tech.id, pos_lead.id, None),
            ("mgr_sales", "EMP-MGR-S", "Quản lý Kinh doanh", dept_sales.id, pos_lead.id, None),
            ("alice", "EMP-ALICE", "Nguyễn Minh An", dept_tech.id, pos_staff.id, "mgr_tech"),
            ("bob", "EMP-BOB", "Trần Thanh Bình", dept_tech.id, pos_staff.id, "mgr_tech"),
            ("carol", "EMP-CAROL", "Lê Thu Hà", dept_sales.id, pos_staff.id, "mgr_sales"),
        )
        emp_rows: dict[str, Employee] = {}
        for key, code, name, dept_id, pos_id, mgr_key in emp_specs:
            emp = Employee(
                employee_code=code,
                display_name=name,
                department_id=dept_id,
                position_id=pos_id,
                manager_id=emp_rows[mgr_key].id if mgr_key else None,
                user_id=world.users[key],
                employment_status=EmploymentStatus.ACTIVE,
            )
            session.add(emp)
            session.flush()
            emp_rows[key] = emp
            world.employees[key] = emp.id

        kpi = KPIDefinition(
            code="KPI-QA",
            name="Tỷ lệ hoàn thành hạng mục QA",
            unit="%",
            description="KPI test",
            direction=KPIDirection.HIGHER_IS_BETTER,
        )
        session.add(kpi)
        session.flush()

        cycle = ReviewCycle(
            name="Chu kỳ Q4 Continuous",
            start_date=date.today() - timedelta(days=60),
            end_date=date.today() + timedelta(days=30),
            status=CycleStatus.ACTIVE,
            scoring_policy_snapshot={"kpi_weight": 70, "feedback_weight": 30},
            policy_source_version=1,
            activated_at=now - timedelta(days=60),
            workflow_mode=WorkflowMode.CONTINUOUS,
            workflow_schedule={
                "timezone": "Asia/Ho_Chi_Minh",
                "acknowledgement_due_at": (now - timedelta(days=50)).isoformat(),
                "input_cutoff_at": (now + timedelta(days=20)).isoformat(),
                "verification_due_at": (now + timedelta(days=25)).isoformat(),
                "response_due_at": (now + timedelta(days=28)).isoformat(),
            },
        )
        session.add(cycle)
        session.flush()
        world.cycle_id = str(cycle.id)

        plan_configs = [
            (
                "alice",
                "mgr_tech",
                "Mục tiêu ALPHA_SECRET_PROJECT_X tối ưu hóa pipeline CI",
                "25",
                "30",
                2,
                True,
            ),
            (
                "bob",
                "mgr_tech",
                "Mục tiêu BETA_CONFIDENTIAL_LAUNCH_Y triển khai gateway",
                "85",
                "90",
                0,
                False,
            ),
            (
                "carol",
                "mgr_sales",
                "Mục tiêu GAMMA_SALES_PIPELINE_Z mở rộng khách hàng B2B",
                "70",
                "80",
                0,
                False,
            ),
        ]

        for (
            emp_key,
            mgr_key,
            objective,
            snap1_actual,
            snap2_actual,
            overdue_cnt,
            add_ext,
        ) in plan_configs:
            participant = CycleParticipant(cycle_id=cycle.id, employee_id=emp_rows[emp_key].id)
            session.add(participant)
            session.flush()
            world.participants[emp_key] = participant.id

            plan = WorkPlan(
                participant_id=participant.id,
                version=1,
                revision=1,
                status="APPROVED",
                acknowledged_revision=1,
                approved_by=world.users[mgr_key],
            )
            session.add(plan)
            session.flush()
            world.plans[emp_key] = str(plan.id)

            rev = PlanRevision(
                plan_id=plan.id,
                number=1,
                author_id=world.users[emp_key],
                objective=objective,
            )
            session.add(rev)
            session.flush()

            goal = WorkGoal(
                plan_id=plan.id,
                revision=1,
                definition_id=kpi.id,
                specification={
                    "method": "LAST",
                    "target": "100",
                    "weight": "100",
                    "definition": {"name": kpi.name, "unit": "%"},
                },
            )
            session.add(goal)
            session.flush()

            work_item = WorkItem(
                plan_id=plan.id,
                plan_revision=1,
                goal_id=goal.id,
                source_key=f"task-{emp_key}-1",
                reviewer_id=world.users[mgr_key],
                title=f"Hạng mục {emp_key.upper()}",
                acceptance="Hoàn thành kiểm thử",
                priority="HIGH",
                due_at=now - timedelta(days=5) if overdue_cnt > 0 else now + timedelta(days=10),
                status="IN_PROGRESS" if overdue_cnt > 0 else "ACCEPTED",
            )
            session.add(work_item)
            session.flush()

            sub = EvidenceSubmission(
                work_item_id=work_item.id,
                number=1,
                author_id=world.users[emp_key],
                body=f"Báo cáo tiến độ cho {objective}",
                url=f"https://github.com/org/repo/pull/{len(world.plans)}",
            )
            session.add(sub)

            if add_ext:
                ext = WorkDeadlineRequest(
                    work_item_id=work_item.id,
                    client_request_id=uuid4(),
                    base_version=1,
                    requested_by=world.users[emp_key],
                    reviewer_id=world.users[mgr_key],
                    from_due_at=now - timedelta(days=5),
                    to_due_at=now + timedelta(days=5),
                    reason="Cần thêm thời gian tích hợp",
                    requested_at=now - timedelta(days=6),
                    status="PENDING",
                )
                session.add(ext)

            snap1 = ProgressSnapshot(
                plan_id=plan.id,
                version=1,
                data={"goals": [{"actual": snap1_actual, "target": "100"}]},
                content_hash=f"hash1-{emp_key}",
                created_at=now - timedelta(days=20),
            )
            snap2 = ProgressSnapshot(
                plan_id=plan.id,
                version=2,
                data={"goals": [{"actual": snap2_actual, "target": "100"}]},
                content_hash=f"hash2-{emp_key}",
                created_at=now - timedelta(days=2),
            )
            session.add_all([snap1, snap2])
            session.flush()

            checkin = Checkin(
                plan_id=plan.id,
                title=f"Check-in giữa kỳ {emp_key.upper()}",
                scheduled_at=now - timedelta(days=3),
                period_start=date.today() - timedelta(days=14),
                period_end=date.today(),
                status="PUBLISHED",
                snapshot_id=snap2.id,
            )
            session.add(checkin)
            session.flush()

            session.add(
                CheckinPublication(
                    checkin_id=checkin.id,
                    number=1,
                    author_id=world.users[mgr_key],
                    body=f"Tổng kết check-in {objective}",
                    shared_preparations=[],
                )
            )
            session.add(
                CheckinPreparation(
                    checkin_id=checkin.id,
                    author_id=world.users[emp_key],
                    body="PRIVATE_UNSHARED_NOTE không được lập chỉ mục",
                    shared=False,
                )
            )
            session.add(
                CheckinPreparation(
                    checkin_id=checkin.id,
                    author_id=world.users[mgr_key],
                    body=f"Ghi chú chia sẻ check-in {emp_key.upper()}",
                    shared=True,
                )
            )
            if overdue_cnt > 1:
                session.add(
                    CheckinAction(
                        plan_id=plan.id,
                        checkin_id=checkin.id,
                        owner_id=world.users[emp_key],
                        reviewer_id=world.users[mgr_key],
                        body="Khắc phục lỗi chậm tiến độ",
                        due_at=now - timedelta(days=2),
                        status="OPEN",
                    )
                )

        # Feedback: Alice has 3 submitted (including 1 PEER <3 suppressed in group breakdown),
        # Bob has only 2 submitted (<3 total -> NO feedback_summary chunk at all!)
        alice_fb_specs = [
            ("alice", Relationship.SELF, 4, "RAW_PRIVATE_FEEDBACK_COMMENT_ALICE_SELF"),
            ("mgr_tech", Relationship.MANAGER, 4, "RAW_PRIVATE_FEEDBACK_COMMENT_ALICE_MGR"),
            ("bob", Relationship.PEER, 5, "RAW_PRIVATE_FEEDBACK_COMMENT_ALICE_PEER"),
        ]
        for rev_key, rel, rating, comment in alice_fb_specs:
            assign = FeedbackAssignment(
                participant_id=world.participants["alice"],
                reviewer_id=world.users[rev_key],
                reviewer_employee_id=world.employees[rev_key],
                relationship=rel,
                required=rel in (Relationship.SELF, Relationship.MANAGER),
                status=AssignmentStatus.SUBMITTED,
                eligibility_snapshot={"source": "test"},
            )
            session.add(assign)
            session.flush()
            session.add(Feedback(assignment_id=assign.id, rating=rating, comment=comment))

        bob_fb_specs = [
            ("bob", Relationship.SELF, 5, "RAW_BOB_SELF"),
            ("mgr_tech", Relationship.MANAGER, 4, "RAW_BOB_MGR"),
        ]
        for rev_key, rel, rating, comment in bob_fb_specs:
            assign = FeedbackAssignment(
                participant_id=world.participants["bob"],
                reviewer_id=world.users[rev_key],
                reviewer_employee_id=world.employees[rev_key],
                relationship=rel,
                required=True,
                status=AssignmentStatus.SUBMITTED,
                eligibility_snapshot={"source": "test"},
            )
            session.add(assign)
            session.flush()
            session.add(Feedback(assignment_id=assign.id, rating=rating, comment=comment))

        for name, user_id in world.users.items():
            family = uuid4()
            refresh, csrf = new_opaque_token(), new_opaque_token()
            session.add(
                AuthSession(
                    user_id=user_id,
                    family_id=family,
                    token_hash=hash_opaque_token(refresh),
                    csrf_hash=hash_opaque_token(csrf),
                    expires_at=now + timedelta(days=7),
                )
            )
            world.cookies[name] = {
                "insighthr_access": TokenService(
                    settings.access_signing_key
                ).create_access_token(user_id, family),
                "insighthr_refresh": refresh,
                "insighthr_csrf": csrf,
            }

    return world
