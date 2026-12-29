from __future__ import annotations

import os
import sys
from collections.abc import Iterator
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
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

API_ROOT = Path(__file__).resolve().parents[2] / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

os.environ.setdefault("EMBEDDING_MODE", "test_hash")
os.environ.setdefault("AI_MODE", "demo_mock")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://insighthr_test:test-password@127.0.0.1:5433/insighthr_test",
)
os.environ.setdefault("TEST_DATABASE_URL", os.environ["DATABASE_URL"])
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("AUTH_ACCESS_SECRET", "test-only-signing-key-32-characters")
os.environ.setdefault("WEB_ORIGIN", "http://testserver")

from alembic import command  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.core.database import get_engine, get_session_factory  # noqa: E402
from app.core.policies import AuthContext  # noqa: E402
from app.core.security import PasswordService, hash_opaque_token, new_opaque_token  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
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
from app.modules.review_cycles.activation import CycleActivation  # noqa: E402
from app.modules.review_cycles.schemas import CycleCreate, Enrollment  # noqa: E402
from app.modules.review_cycles.service import CycleService  # noqa: E402
from app.modules.work_management.schemas import (  # noqa: E402
    PlanAction,
    PlanDraft,
    WorkflowSchedule,
)
from app.modules.work_management.service import WorkService  # noqa: E402

ALEMBIC_INI = API_ROOT / "alembic.ini"
ORIGIN = "http://testserver"
TEST_PASSWORD = "ApiContractPassword123!"
TEST_WEBHOOK_SECRET = "api-contract-webhook-secret"


def _drop_all_public_tables(engine: Engine) -> None:
    if not (engine.url.database or "").endswith("_test"):
        raise ValueError("API contract suite requires a disposable *_test database")
    with engine.begin() as connection:
        tables = (
            connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
            .scalars()
            .all()
        )
        if tables:
            joined = ", ".join(f'"{name}"' for name in tables)
            connection.execute(text(f"DROP TABLE IF EXISTS {joined} CASCADE"))


@dataclass
class ApiWorld:
    app: FastAPI
    engine: Engine
    users: dict[str, dict[str, Any]]
    department_id: UUID
    position_id: UUID
    employee_id: UUID
    manager_employee_id: UUID
    kpi_definition_id: UUID
    active_cycle_id: UUID
    draft_cycle_id: UUID
    draft_cycle_version: int
    participant_id: UUID
    plan_id: UUID
    webhook_secret: str

    def anon_client(self) -> TestClient:
        return TestClient(
            self.app,
            raise_server_exceptions=False,
            headers={"Origin": ORIGIN},
        )

    def login_client(self, key: str) -> TestClient:
        client = self.anon_client()
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": self.users[key]["email"], "password": TEST_PASSWORD},
        )
        assert resp.status_code == 200, resp.text
        csrf = client.cookies.get("insighthr_csrf")
        assert csrf, "Login must issue insighthr_csrf cookie"
        client.headers["X-CSRF-Token"] = csrf
        return client


@pytest.fixture(scope="session")
def api_engine() -> Iterator[Engine]:
    database_url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL or DATABASE_URL is required for API contract tests")
    if not (make_url(database_url).database or "").endswith("_test"):
        pytest.fail("API contract suite requires an explicitly disposable _test database")

    get_settings.cache_clear()
    engine = get_engine(
        Settings(
            _env_file=None,
            app_env="test",
            database_url=database_url,
            alembic_config_path=ALEMBIC_INI,
            access_signing_key=SecretStr("test-only-signing-key-32-characters"),
            web_origin=ORIGIN,
            embedding_mode="test_hash",
            ai_mode="demo_mock",
        )
    )
    _drop_all_public_tables(engine)
    config = Config(str(ALEMBIC_INI))
    heads = ScriptDirectory.from_config(config).get_heads()
    assert len(heads) == 1
    command.upgrade(config, heads[0])
    try:
        yield engine
    finally:
        _drop_all_public_tables(engine)
        engine.dispose()
        get_settings.cache_clear()


@pytest.fixture(scope="session")
def api_world(api_engine: Engine) -> ApiWorld:
    db_url = api_engine.url.render_as_string(hide_password=False)
    app = create_app(
        Settings(
            _env_file=None,
            app_env="test",
            database_url=db_url,
            alembic_config_path=ALEMBIC_INI,
            access_signing_key=SecretStr("test-only-signing-key-32-characters"),
            web_origin=ORIGIN,
            demo_mode=True,
            ai_mode="demo_mock",
            embedding_mode="test_hash",
            github_webhook_secret=SecretStr(TEST_WEBHOOK_SECRET),
        )
    )
    app.state.engine.dispose()
    app.state.engine = api_engine
    app.state.session_factory = get_session_factory(api_engine)

    pwd_hash = PasswordService().hash(TEST_PASSWORD)
    users_info: dict[str, dict[str, Any]] = {}
    contexts: dict[str, AuthContext] = {}

    with Session(api_engine, expire_on_commit=False, autoflush=False) as session:
        with session.begin():
            dept = Department(code="TECH-API", name="Engineering Contract")
            pos = Position(code="ENG-API", title="Software Engineer")
            session.add_all([dept, pos])
            session.flush()

            role_specs = (
                ("admin", "admin.api@example.com", UserRole.ADMIN),
                ("hr", "hr.api@example.com", UserRole.HR),
                ("manager", "manager.api@example.com", UserRole.MANAGER),
                ("employee", "employee.api@example.com", UserRole.EMPLOYEE),
            )
            for key, email, role in role_specs:
                user = User(
                    email=email,
                    role=role,
                    is_active=True,
                    password_hash=pwd_hash,
                )
                session.add(user)
                session.flush()
                auth_row = AuthSession(
                    user_id=user.id,
                    family_id=user.id,
                    token_hash=hash_opaque_token(new_opaque_token()),
                    csrf_hash=hash_opaque_token(new_opaque_token()),
                    expires_at=datetime.now(UTC) + timedelta(hours=2),
                )
                session.add(auth_row)
                session.flush()
                users_info[key] = {"id": user.id, "email": email, "role": role.value}
                contexts[key] = AuthContext(user=user, family_id=user.id, session=auth_row)

            mgr_emp = Employee(
                employee_code="NV-MGR-API",
                display_name="Manager API",
                department_id=dept.id,
                position_id=pos.id,
                user_id=UUID(str(users_info["manager"]["id"])),
                employment_status=EmploymentStatus.ACTIVE,
            )
            session.add(mgr_emp)
            session.flush()

            emp = Employee(
                employee_code="NV-EMP-API",
                display_name="Employee API",
                department_id=dept.id,
                position_id=pos.id,
                user_id=UUID(str(users_info["employee"]["id"])),
                manager_id=mgr_emp.id,
                employment_status=EmploymentStatus.ACTIVE,
            )
            session.add(emp)
            session.flush()

            kpi = KPIDefinition(
                code="KPI-DELIVERY",
                name="Delivery QA Items",
                unit="items",
                description="Verified delivery count",
                direction=KPIDirection.HIGHER_IS_BETTER,
                is_active=True,
            )
            session.add(kpi)
            session.flush()

            dept_id = dept.id
            pos_id = pos.id
            mgr_emp_id = mgr_emp.id
            emp_id = emp.id
            kpi_id = kpi.id
        session.expunge_all()

        def noop_csrf(_: AuthSession) -> None:
            return None

        now = datetime.now(UTC)
        schedule = WorkflowSchedule(
            timezone="Asia/Ho_Chi_Minh",
            acknowledgement_due_at=now - timedelta(days=12),
            input_cutoff_at=now + timedelta(days=22),
            verification_due_at=now + timedelta(days=25),
            response_due_at=now + timedelta(days=30),
        )
        cycle_svc = CycleService(session)
        active_cycle = cycle_svc.write(
            CycleCreate(
                name="API Contract Active Cycle",
                start_date=now.date() - timedelta(days=10),
                end_date=now.date() + timedelta(days=20),
                workflow_mode="CONTINUOUS",
                workflow_schedule=schedule,
            ),
            contexts["hr"],
            csrf=noop_csrf,
            request_id="api-seed-active",
        )
        enrolled = cycle_svc.enroll(
            active_cycle.id,
            Enrollment(expected_version=active_cycle.version, employee_ids=[emp_id]),
            contexts["hr"],
            csrf=noop_csrf,
            request_id="api-seed-enroll",
        )
        with session.begin():
            participant = (
                session.query(CycleParticipant)
                .filter(
                    CycleParticipant.cycle_id == active_cycle.id,
                    CycleParticipant.employee_id == emp_id,
                )
                .one()
            )
            participant_id = participant.id
        session.expunge_all()

        work_svc = WorkService(session)
        plan = work_svc.save_plan(
            contexts["manager"],
            noop_csrf,
            participant_id,
            PlanDraft.model_validate(
                {
                    "client_request_id": str(uuid4()),
                    "expected_version": 1,
                    "objective": "Ship API contract coverage",
                    "goals": [
                        {
                            "definition_id": str(kpi_id),
                            "baseline": "0",
                            "target": "10",
                            "weight": "100",
                            "method": "SUM",
                            "source": "Verified PR deliveries",
                            "acceptance": "Reviewed by manager",
                            "milestones": [],
                        }
                    ],
                }
            ),
            "api-seed-plan",
        )
        for act, actor_key in (
            ("submit", "manager"),
            ("approve", "manager"),
            ("acknowledge", "employee"),
        ):
            plan = work_svc.plan_action(
                contexts[actor_key],
                noop_csrf,
                UUID(str(plan["id"])),
                PlanAction.model_validate(
                    {
                        "client_request_id": str(uuid4()),
                        "expected_version": plan["version"],
                        "action": act,
                        "revision": plan["revision"],
                        "body": f"Action {act}",
                    }
                ),
                f"api-seed-{act}",
            )
        CycleActivation(session).activate(
            active_cycle.id,
            enrolled.version,
            contexts["hr"],
            csrf=noop_csrf,
            request_id="api-seed-activate",
        )

        draft_cycle = cycle_svc.write(
            CycleCreate(
                name="API Contract Draft Cycle",
                start_date=now.date() + timedelta(days=30),
                end_date=now.date() + timedelta(days=60),
                workflow_mode="CONTINUOUS",
                workflow_schedule=WorkflowSchedule(
                    timezone="Asia/Ho_Chi_Minh",
                    acknowledgement_due_at=now + timedelta(days=28),
                    input_cutoff_at=now + timedelta(days=62),
                    verification_due_at=now + timedelta(days=65),
                    response_due_at=now + timedelta(days=70),
                ),
            ),
            contexts["hr"],
            csrf=noop_csrf,
            request_id="api-seed-draft",
        )

    return ApiWorld(
        app=app,
        engine=api_engine,
        users=users_info,
        department_id=dept_id,
        position_id=pos_id,
        employee_id=emp_id,
        manager_employee_id=mgr_emp_id,
        kpi_definition_id=kpi_id,
        active_cycle_id=active_cycle.id,
        draft_cycle_id=draft_cycle.id,
        draft_cycle_version=draft_cycle.version,
        participant_id=participant_id,
        plan_id=UUID(str(plan["id"])),
        webhook_secret=TEST_WEBHOOK_SECRET,
    )
