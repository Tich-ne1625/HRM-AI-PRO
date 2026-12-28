from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import Settings, get_settings
from app.core.database import get_engine, get_session_factory
from app.core.policies import AuthContext
from app.core.security import PasswordService, TokenService, hash_opaque_token, new_opaque_token
from app.main import create_app
from app.models import (
    AuthSession,
    CycleParticipant,
    Department,
    Employee,
    EmploymentStatus,
    KPIDefinition,
    KPIDirection,
    Position,
    User,
    UserRole,
)
from app.modules.ingestion.router import router as ingestion_router
from app.modules.review_cycles.activation import CycleActivation
from app.modules.review_cycles.schemas import CycleCreate, Enrollment
from app.modules.review_cycles.service import CycleService
from app.modules.work_management.schemas import PlanAction, PlanDraft, WorkCreate, WorkflowSchedule
from app.modules.work_management.service import WorkService


@dataclass
class IngestionWorld:
    app: FastAPI
    engine: Engine
    client: Callable[[str], TestClient]
    anon: TestClient
    users: dict[str, User]
    employees: dict[str, Employee]
    plans: dict[str, dict[str, Any]]
    cycle: Any
    secret: str

ALEMBIC_INI = Path(__file__).resolve().parents[5] / "alembic.ini"


def _drop_all_test_tables(engine: Engine) -> None:
    if not (engine.url.database or "").endswith("_test"):
        raise ValueError("Cleanup requires an explicitly disposable _test database")
    with engine.begin() as connection:
        for table in (
            "knowledge_chunks",
            "kpi_risk_predictions",
            "ingestion_events",
            "settlement_sources",
            "settlement_dispositions",
            "reconciliation_scopes",
            "settlement_discussions",
            "settlement_commands",
            "settlement_publications",
            "settlement_reviews",
            "reconciliation_cases",
            "coaching_handoffs",
            "coaching_contexts",
            "coaching_turns",
            "coaching_threads",
            "coaching_usage_buckets",
            "notifications",
            "progress_events",
            "checkin_actions",
            "checkin_publications",
            "checkin_preparations",
            "checkins",
            "progress_snapshots",
            "measurement_revisions",
            "measurements",
            "metric_rules",
            "work_events",
            "work_deadline_requests",
            "work_goal_amendments",
            "manager_handovers",
            "work_submissions",
            "work_items",
            "work_goals",
            "work_plan_revisions",
            "work_plans",
            "post_comments",
            "internal_posts",
            "chat_messages",
            "auth_login_limits",
            "ai_analyses",
            "performance_review_revisions",
            "performance_reviews",
            "feedback",
            "feedback_assignments",
            "employee_kpis",
            "kpi_definitions",
            "cycle_participants",
            "review_cycles",
            "system_config",
            "employees",
            "positions",
            "departments",
            "audit_logs",
            "auth_sessions",
            "users",
            "alembic_version",
        ):
            connection.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))


@pytest.fixture
def ingestion_engine(monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    database_url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL integration tests")
    if not (make_url(database_url).database or "").endswith("_test"):
        pytest.fail("Integration tests require an explicitly disposable _test database")
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("AUTH_ACCESS_SECRET", "integration-test-signing-key-32-chars")
    get_settings.cache_clear()
    engine = get_engine(Settings(_env_file=None))
    _drop_all_test_tables(engine)
    config = Config(str(ALEMBIC_INI))
    heads = ScriptDirectory.from_config(config).get_heads()
    assert len(heads) == 1
    command.upgrade(config, heads[0])
    try:
        yield engine
    finally:
        _drop_all_test_tables(engine)
        engine.dispose()
        get_settings.cache_clear()


@pytest.fixture
def ingestion_world(ingestion_engine: Engine) -> IngestionWorld:
    db_url = ingestion_engine.url.render_as_string(hide_password=False)
    app = create_app(
        Settings(
            _env_file=None,
            app_env="test",
            database_url=db_url,
            web_origin="http://testserver",
            access_signing_key="integration-test-signing-key-32-chars",
            github_webhook_secret="test-github-webhook-secret",
        )
    )
    app.state.engine.dispose()
    app.state.engine = ingestion_engine
    app.state.session_factory = get_session_factory(ingestion_engine)
    if not any(getattr(route, "path", "") == "/api/v1/ingestion/events" for route in app.routes):
        app.include_router(ingestion_router)

    pw_hash = PasswordService().hash("TestPassword123!")
    users: dict[str, User] = {}
    employees: dict[str, Employee] = {}
    contexts: dict[str, AuthContext] = {}
    cookies: dict[str, dict[str, str]] = {}
    kpi_defs: dict[str, KPIDefinition] = {}

    with Session(ingestion_engine, expire_on_commit=False) as session:
        with session.begin():
            eng = Department(code="ENG", name="Engineering")
            sales = Department(code="SALES", name="Sales")
            session.add_all([eng, sales])
            session.flush()

            lead = Position(code="LEAD", title="Lead")
            dev = Position(code="DEV", title="Developer")
            session.add_all([lead, dev])
            session.flush()

            for key, role in [
                ("admin", UserRole.ADMIN),
                ("hr", UserRole.HR),
                ("manager", UserRole.MANAGER),
                ("other_mgr", UserRole.MANAGER),
                ("alice", UserRole.EMPLOYEE),
                ("bob", UserRole.EMPLOYEE),
            ]:
                user = User(email=f"{key}@example.com", role=role, password_hash=pw_hash)
                session.add(user)
                session.flush()
                users[key] = user
                family = uuid4()
                refresh, csrf = new_opaque_token(), new_opaque_token()
                auth_sess = AuthSession(
                    user_id=user.id,
                    family_id=family,
                    token_hash=hash_opaque_token(refresh),
                    csrf_hash=hash_opaque_token(csrf),
                    expires_at=datetime.now(UTC) + timedelta(days=7),
                )
                session.add(auth_sess)
                session.flush()
                contexts[key] = AuthContext(user=user, family_id=family, session=auth_sess)
                cookies[key] = {
                    "insighthr_access": TokenService(
                        app.state.settings.access_signing_key
                    ).create_access_token(user.id, family),
                    "insighthr_refresh": refresh,
                    "insighthr_csrf": csrf,
                }

            for key, mgr_key, dept, pos, code in [
                ("manager", None, eng, lead, "NV-MGR"),
                ("other_mgr", None, sales, lead, "NV-OTHER"),
                ("alice", "manager", eng, dev, "NV-ALICE"),
                ("bob", "other_mgr", sales, dev, "NV-BOB"),
            ]:
                emp = Employee(
                    employee_code=code,
                    display_name=key.title(),
                    department_id=dept.id,
                    position_id=pos.id,
                    manager_id=employees[mgr_key].id if mgr_key else None,
                    user_id=users[key].id,
                    employment_status=EmploymentStatus.ACTIVE,
                )
                session.add(emp)
                session.flush()
                employees[key] = emp

            for code, name, unit in [
                ("KPI-DELIVERY", "Delivered items", "items"),
                ("KPI-SLA", "On-time SLA", "%"),
                ("KPI-COVERAGE", "Test coverage", "%"),
                ("KPI-LAUNCH", "Milestone launch", "%"),
            ]:
                kd = KPIDefinition(
                    code=code,
                    name=name,
                    unit=unit,
                    direction=KPIDirection.HIGHER_IS_BETTER,
                )
                session.add(kd)
                session.flush()
                kpi_defs[code] = kd
        session.expunge_all()

        now = datetime.now(UTC)
        start = (now - timedelta(days=15)).date()
        end = (now + timedelta(days=30)).date()
        cycle = CycleService(session).write(
            CycleCreate(
                name="Q4 Continuous Integration",
                start_date=start,
                end_date=end,
                workflow_mode="CONTINUOUS",
                workflow_schedule=WorkflowSchedule(
                    timezone="Asia/Ho_Chi_Minh",
                    acknowledgement_due_at=datetime.fromisoformat(
                        f"{start - timedelta(days=1)}T00:00:00+00:00"
                    ),
                    input_cutoff_at=datetime.fromisoformat(
                        f"{end + timedelta(days=2)}T00:00:00+00:00"
                    ),
                    verification_due_at=datetime.fromisoformat(
                        f"{end + timedelta(days=3)}T00:00:00+00:00"
                    ),
                    response_due_at=datetime.fromisoformat(
                        f"{end + timedelta(days=4)}T00:00:00+00:00"
                    ),
                ),
            ),
            contexts["hr"],
            csrf=lambda _: None,
            request_id="ingestion-test-setup",
        )
        enrolled = CycleService(session).enroll(
            cycle.id,
            Enrollment(
                expected_version=cycle.version,
                employee_ids=[employees["alice"].id, employees["bob"].id],
            ),
            contexts["hr"],
            csrf=lambda _: None,
            request_id="ingestion-test-setup",
        )

        with session.begin():
            participants = {
                p.employee_id: p.id
                for p in session.scalars(
                    select(CycleParticipant).where(CycleParticipant.cycle_id == cycle.id)
                )
            }
        session.expunge_all()

        work_service = WorkService(session)
        plans: dict[str, dict[str, Any]] = {}
        for emp_key, mgr_key in [("alice", "manager"), ("bob", "other_mgr")]:
            pid = participants[employees[emp_key].id]
            plan = work_service.save_plan(
                contexts[mgr_key],
                lambda _: None,
                pid,
                PlanDraft(
                    client_request_id=uuid4(),
                    expected_version=1,
                    objective=f"Continuous objective for {emp_key}",
                    goals=[
                        {
                            "definition_id": kpi_defs["KPI-DELIVERY"].id,
                            "baseline": "0",
                            "target": "20",
                            "weight": "30",
                            "method": "SUM",
                            "source": "PRs and tasks",
                            "acceptance": "Verified",
                        },
                        {
                            "definition_id": kpi_defs["KPI-SLA"].id,
                            "baseline": "0",
                            "target": "95",
                            "weight": "25",
                            "method": "RATIO",
                            "source": "SLA ratio",
                            "acceptance": "Verified",
                            "numerator": "On time",
                            "denominator": "Total",
                        },
                        {
                            "definition_id": kpi_defs["KPI-COVERAGE"].id,
                            "baseline": "0",
                            "target": "100",
                            "weight": "25",
                            "method": "LAST",
                            "source": "Latest coverage",
                            "acceptance": "Verified",
                        },
                        {
                            "definition_id": kpi_defs["KPI-LAUNCH"].id,
                            "baseline": "0",
                            "target": "100",
                            "weight": "20",
                            "method": "MILESTONE",
                            "source": "Launch checklist",
                            "acceptance": "Verified",
                            "milestones": [
                                {"title": "Spec", "weight": "40"},
                                {"title": "Launch", "weight": "60"},
                            ],
                        },
                    ],
                ),
                "ingestion-test-setup",
            )
            for action, actor_key in [
                ("submit", mgr_key),
                ("approve", mgr_key),
                ("acknowledge", emp_key),
            ]:
                plan_id = UUID(str(plan["id"]))
                plan = work_service.plan_action(
                    contexts[actor_key],
                    lambda _: None,
                    plan_id,
                    PlanAction(
                        client_request_id=uuid4(),
                        expected_version=int(plan["version"]),
                        revision=int(plan["revision"]),
                        action=action,
                        body="ok",
                    ),
                    "ingestion-test-setup",
                )
            plans[emp_key] = plan

        CycleActivation(session).activate(
            cycle.id,
            enrolled.version,
            contexts["hr"],
            csrf=lambda _: None,
            request_id="ingestion-test-setup",
        )

        alice_plan = work_service.detail(users["manager"], UUID(str(plans["alice"]["id"])))
        work_service.create_work(
            contexts["manager"],
            lambda _: None,
            UUID(str(alice_plan["id"])),
            WorkCreate(
                client_request_id=uuid4(),
                expected_version=int(alice_plan["version"]),
                title="Optimize ingestion pipeline",
                source_key="github:pr:insighthr/core:42",
                goal_id=UUID(str(alice_plan["goals"][0]["id"])),
                priority="HIGH",
                acceptance="PR merged and verified",
                due_at=now + timedelta(days=5),
            ),
            "ingestion-test-setup",
        )

    def make_client(role_key: str) -> TestClient:
        c = cookies[role_key]
        return TestClient(
            app,
            cookies=c,
            raise_server_exceptions=False,
            headers={"Origin": "http://testserver", "X-CSRF-Token": c["insighthr_csrf"]},
        )

    return IngestionWorld(
        app=app,
        engine=ingestion_engine,
        client=make_client,
        anon=TestClient(app, raise_server_exceptions=False),
        users=users,
        employees=employees,
        plans=plans,
        cycle=cycle,
        secret="test-github-webhook-secret",
    )
