from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.cli import seed_showcase as cli
from app.cli import send_reminders
from app.core.config import Settings
from app.core.database import get_db_session
from app.core.errors import ApiError, register_error_handling
from app.core.policies import AuthContext, get_auth_context
from app.models import AuthSession, Employee, ReviewCycle, SettlementReview, User, UserRole
from app.modules.ai.demo_provider import DemoAdvisoryProvider
from app.modules.coaching.demo_provider import DemoCoachingProvider
from app.modules.demo import router as demo_router


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+psycopg://test:test@localhost/db_test",
        "access_signing_key": SecretStr("test-only-signing-key-32-characters"),
        "web_origin": "http://testserver",
        "demo_mode": True,
        "ai_mode": "demo_mock",
        "embedding_mode": "test_hash",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_seed_showcase_cmd_and_table_reset_helpers() -> None:
    assert "expected_version" not in cli._cmd(foo="bar")
    with_ver = cli._cmd(3, extra=True)
    assert with_ver["expected_version"] == 3
    assert with_ver["extra"] is True
    assert with_ver["client_request_id"]

    fake_session = MagicMock()
    cli.reset_showcase_tables(fake_session)
    executed = [str(call.args[0]) for call in fake_session.execute.call_args_list]
    assert any("lock_timeout" in sql for sql in executed)
    assert any("TRUNCATE TABLE" in sql and "RESTART IDENTITY CASCADE" in sql for sql in executed)


def test_seed_showcase_reset_with_retry_handles_transient_dbapi_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli.time, "sleep", lambda _s: None)
    attempts = {"count": 0}

    def flaky_reset(_session: object) -> None:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise DBAPIError("stmt", {}, RuntimeError("deadlock"))

    monkeypatch.setattr(cli, "reset_showcase_tables", flaky_reset)

    fake_session = MagicMock()
    fake_session.__enter__.return_value = fake_session
    fake_session.__exit__.return_value = False
    fake_session.begin.return_value.__enter__.return_value = None
    fake_session.begin.return_value.__exit__.return_value = False
    monkeypatch.setattr(cli, "Session", lambda **_kw: fake_session)

    cli._reset_with_retry(MagicMock())
    assert attempts["count"] == 3

    def always_fail(_session: object) -> None:
        raise DBAPIError("stmt", {}, RuntimeError("persistent"))

    monkeypatch.setattr(cli, "reset_showcase_tables", always_fail)
    with pytest.raises(DBAPIError):
        cli._reset_with_retry(MagicMock())


def test_seed_showcase_guards_and_error_rollback(monkeypatch: pytest.MonkeyPatch) -> None:
    lock_conn = MagicMock()
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = lock_conn
    engine.connect.return_value.__exit__.return_value = False

    session = MagicMock()
    session.__enter__.return_value = session
    session.__exit__.return_value = False
    session.begin.return_value.__enter__.return_value = None
    session.begin.return_value.__exit__.return_value = False

    monkeypatch.setattr(cli, "Session", lambda **_kw: session)
    monkeypatch.setattr(cli, "OrganizationRepository", lambda _s: MagicMock())
    reset_calls: list[object] = []
    monkeypatch.setattr(cli, "_reset_with_retry", lambda eng: reset_calls.append(eng))

    # Already seeded marker -> returns False without building
    session.scalar.side_effect = [uuid4()]
    assert cli.seed_showcase(engine, "demo1234", reset=False) is False

    # Existing user without --reset -> ShowcaseConflict
    session.scalar.side_effect = [None, uuid4()]
    with pytest.raises(cli.ShowcaseConflict, match="--reset"):
        cli.seed_showcase(engine, "demo1234", reset=False)

    # Exception during ShowcaseBuilder.build() -> rollback + _reset_with_retry + re-raise
    session.scalar.side_effect = [None, None]
    monkeypatch.setattr(cli.PasswordService, "hash", lambda _self, _pw: "hashed")
    boom_builder = MagicMock()
    boom_builder.build.side_effect = RuntimeError("build failed")
    monkeypatch.setattr(cli, "ShowcaseBuilder", lambda _s, _h: boom_builder)
    with pytest.raises(RuntimeError, match="build failed"):
        cli.seed_showcase(engine, "demo1234", reset=False)
    session.rollback.assert_called_once()
    assert len(reset_calls) == 1

    # reset=True succeeds when build() completes
    ok_builder = MagicMock()
    monkeypatch.setattr(cli, "ShowcaseBuilder", lambda _s, _h: ok_builder)
    assert cli.seed_showcase(engine, "demo1234", reset=True) is True
    ok_builder.build.assert_called_once()
    assert len(reset_calls) == 2


def test_ensure_showcase_on_empty_dev_db_and_main_cli(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    conn = MagicMock()
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    engine.connect.return_value.__exit__.return_value = False

    # Non-empty DB skips seeding
    conn.execute.return_value.scalar_one_or_none.return_value = uuid4()
    assert cli.ensure_showcase_on_empty_dev_db(engine, "demo1234") is False

    # Empty DB delegates to seed_showcase
    conn.execute.return_value.scalar_one_or_none.return_value = None
    monkeypatch.setattr(cli, "seed_showcase", lambda _e, _p, reset=False: True)
    assert cli.ensure_showcase_on_empty_dev_db(engine, "demo1234") is True

    # main() branches
    monkeypatch.setattr(cli, "get_settings", lambda: _settings(app_env="development"))
    monkeypatch.setattr(cli, "get_engine", lambda _s: engine)

    monkeypatch.setattr(cli, "seed_showcase", lambda _e, _p, reset=False: False)
    assert cli.main([]) == 0
    assert "already active" in capsys.readouterr().out

    monkeypatch.setattr(cli, "seed_showcase", lambda _e, _p, reset=False: True)
    assert cli.main(["--reset"]) == 0
    out = capsys.readouterr().out
    assert "showcase-v1" in out
    assert "an.demo@example.com" in out

    def raise_api(*_a: object, **_kw: object) -> bool:
        raise ApiError(503, "provider_down", "FastEmbed missing")

    monkeypatch.setattr(cli, "seed_showcase", raise_api)
    assert cli.main([]) == 1
    assert "provider_down" in capsys.readouterr().err

    def raise_sql(*_a: object, **_kw: object) -> bool:
        raise SQLAlchemyError("connection refused")

    monkeypatch.setattr(cli, "seed_showcase", raise_sql)
    assert cli.main([]) == 1
    assert "connection refused" in capsys.readouterr().err


def test_build_digital_intelligence_falls_back_to_test_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "get_settings", lambda: _settings(embedding_mode="local_fastembed"))
    calls: list[str] = []

    class FakeIntelService:
        def __init__(self, _session: object, settings: Settings) -> None:
            self.settings = settings

        def reindex_rag(self, **_kw: object) -> None:
            calls.append(self.settings.embedding_mode)
            if self.settings.embedding_mode != "test_hash":
                raise ApiError(503, "embedding_provider_unavailable", "offline")

        def get_risk_overview(self, **_kw: object) -> None:
            calls.append("risk:" + self.settings.embedding_mode)

    monkeypatch.setattr(cli, "IntelligenceService", FakeIntelService)
    builder = cli.ShowcaseBuilder(MagicMock(), "hash")
    builder.contexts["hr"] = MagicMock()
    builder.build_digital_intelligence()
    assert calls == ["local_fastembed", "test_hash", "risk:test_hash"]

    # Non-503 ApiError propagates
    class BrokenIntelService(FakeIntelService):
        def reindex_rag(self, **_kw: object) -> None:
            raise ApiError(404, "cycle_not_found", "missing")

    monkeypatch.setattr(cli, "IntelligenceService", BrokenIntelService)
    with pytest.raises(ApiError, match="cycle_not_found"):
        builder.build_digital_intelligence()


def _demo_test_app(settings: Settings, session: MagicMock) -> FastAPI:
    app = FastAPI()
    app.state.settings = settings
    app.state.engine = MagicMock()
    register_error_handling(app)
    app.include_router(demo_router.router)

    def override_db() -> object:
        yield session

    app.dependency_overrides[get_db_session] = override_db
    return app


def test_demo_router_status_and_switch_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    session = MagicMock()
    session.begin.return_value.__enter__.return_value = None
    session.begin.return_value.__exit__.return_value = False

    # 1. Demo disabled returns demo_mode=False
    disabled_app = _demo_test_app(_settings(demo_mode=False), session)
    disabled_client = TestClient(disabled_app, headers={"Origin": "http://testserver"})
    st_off = disabled_client.get("/api/v1/demo/status")
    assert st_off.status_code == 200
    assert st_off.json()["demo_mode"] is False
    assert (
        disabled_client.post(
            "/api/v1/demo/switch", json={"email": "an.demo@example.com"}
        ).status_code
        == 404
    )

    # 2. Demo enabled renders account summaries
    mgr_user = User(
        id=uuid4(),
        email="manager.demo@example.com",
        role=UserRole.MANAGER,
        is_active=True,
    )
    emp_user = User(id=uuid4(), email="an.demo@example.com", role=UserRole.EMPLOYEE, is_active=True)
    mgr_emp = Employee(id=uuid4(), employee_code="NV-MGR", display_name="Lan", user_id=mgr_user.id)
    staff_emp = Employee(id=uuid4(), employee_code="NV-AN", display_name="An", user_id=emp_user.id)

    session.execute.side_effect = [
        SimpleNamespace(all=lambda: [(mgr_user, mgr_emp), (emp_user, staff_emp)]),
        SimpleNamespace(all=lambda: [(emp_user.id, 2)]),
        SimpleNamespace(all=lambda: [(mgr_user.id, 1)]),
        SimpleNamespace(all=lambda: [(mgr_emp.id, 3)]),
        SimpleNamespace(all=lambda: [(emp_user.id, 4)]),
    ]
    enabled_app = _demo_test_app(_settings(demo_mode=True), session)
    client = TestClient(enabled_app, headers={"Origin": "http://testserver"})
    st_on = client.get("/api/v1/demo/status")
    assert st_on.status_code == 200
    accounts = {a["email"]: a["summary"] for a in st_on.json()["accounts"]}
    assert "1 việc chờ duyệt" in accounts["manager.demo@example.com"]
    assert "3 số đo chờ xác minh" in accounts["manager.demo@example.com"]
    assert "4 việc đang mở" in accounts["an.demo@example.com"]
    assert "2 phản hồi chờ" in accounts["an.demo@example.com"]

    # 3. Switch validation & user lookup
    assert client.post("/api/v1/demo/switch", json={"email": "not-an-email"}).status_code == 422
    monkeypatch.setattr(
        demo_router,
        "UserRepository",
        lambda _s: SimpleNamespace(get_by_normalized_email=lambda *_a, **_kw: None),
    )
    assert (
        client.post("/api/v1/demo/switch", json={"email": "missing@example.com"}).status_code
        == 404
    )

    # 4. Valid switch issues cookies & records audit
    monkeypatch.setattr(
        demo_router,
        "UserRepository",
        lambda _s: SimpleNamespace(get_by_normalized_email=lambda *_a, **_kw: emp_user),
    )
    monkeypatch.setattr(demo_router, "AuthSessionRepository", lambda _s: MagicMock())
    monkeypatch.setattr(demo_router, "AuditWriter", lambda: MagicMock())
    monkeypatch.setattr(
        demo_router,
        "current_user",
        lambda _s, u: SimpleNamespace(
            model_dump=lambda mode="json": {
                "id": str(u.id),
                "email": u.email,
                "role": u.role.value,
            }
        ),
    )
    ok_switch = client.post("/api/v1/demo/switch", json={"email": "an.demo@example.com"})
    assert ok_switch.status_code == 200
    assert ok_switch.json()["email"] == "an.demo@example.com"
    assert "insighthr_access" in ok_switch.cookies


def test_demo_router_advance_cycle_and_reset_unit(monkeypatch: pytest.MonkeyPatch) -> None:
    session = MagicMock()
    session.begin.return_value.__enter__.return_value = None
    session.begin.return_value.__exit__.return_value = False

    hr_user = User(id=uuid4(), email="hr.demo@example.com", role=UserRole.HR, is_active=True)
    emp_user = User(id=uuid4(), email="an.demo@example.com", role=UserRole.EMPLOYEE, is_active=True)
    active_actor = {"user": emp_user}

    app = _demo_test_app(_settings(app_env="test", demo_mode=True), session)
    app.dependency_overrides[get_auth_context] = lambda: AuthContext(
        user=active_actor["user"],
        family_id=uuid4(),
        session=AuthSession(),
    )
    monkeypatch.setattr(demo_router, "require_csrf", lambda _req, _sess: None)
    monkeypatch.setattr(demo_router, "AuditWriter", lambda: MagicMock())
    client = TestClient(app, headers={"Origin": "http://testserver"})

    cid = uuid4()
    # EMPLOYEE forbidden
    assert (
        client.post(
            f"/api/v1/demo/advance-cycle/{cid}", json={"stage": "VERIFICATION_DUE"}
        ).status_code
        == 403
    )

    # Missing cycle -> 404
    active_actor["user"] = hr_user
    session.get.return_value = None
    assert (
        client.post(
            f"/api/v1/demo/advance-cycle/{cid}", json={"stage": "VERIFICATION_DUE"}
        ).status_code
        == 404
    )

    # Continuous cycle exercises all 3 stages
    cycle = ReviewCycle(
        id=cid,
        name="Q4",
        workflow_mode="CONTINUOUS",
        workflow_schedule={"acknowledgement_due_at": datetime.now(UTC).isoformat()},
        version=1,
    )
    sr_open = SettlementReview(
        id=uuid4(), participant_id=uuid4(), status="PUBLISHED", finalized_at=None
    )
    session.get.return_value = cycle
    session.scalars.side_effect = [[uuid4()], [sr_open]]

    r_verify = client.post(
        f"/api/v1/demo/advance-cycle/{cid}", json={"stage": "VERIFICATION_DUE"}
    )
    assert r_verify.status_code == 200
    assert r_verify.json()["stage"] == "VERIFICATION_DUE"

    r_resp = client.post(f"/api/v1/demo/advance-cycle/{cid}", json={"stage": "RESPONSE_DUE"})
    assert r_resp.status_code == 200
    assert sr_open.response_due_at is not None

    r_reset_sched = client.post(
        f"/api/v1/demo/advance-cycle/{cid}", json={"stage": "RESET_SCHEDULE"}
    )
    assert r_reset_sched.status_code == 200
    assert cycle.version == 4

    # /reset forbidden in test, allowed in development
    assert client.post("/api/v1/demo/reset").status_code == 403

    dev_app = _demo_test_app(_settings(app_env="development", demo_mode=True), session)
    monkeypatch.setattr(cli, "seed_showcase", lambda *_a, **_kw: True)
    dev_client = TestClient(dev_app, headers={"Origin": "http://testserver"})
    r_reset = dev_client.post("/api/v1/demo/reset")
    assert r_reset.status_code == 200
    assert r_reset.json() == {"status": "reset_complete"}


def test_send_reminders_healthcheck_and_once_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hb = tmp_path / "hb.json"
    monkeypatch.setattr(send_reminders, "HEARTBEAT", hb)
    assert send_reminders.healthy(300) is False

    hb.write_text("{bad-json", encoding="utf-8")
    assert send_reminders.healthy(300) is False

    hb.write_text(json.dumps({"status": "ok", "at": time.time() - 5}), encoding="utf-8")
    assert send_reminders.healthy(300) is True

    monkeypatch.setattr("sys.argv", ["send_reminders", "--healthcheck"])
    monkeypatch.setenv("REMINDER_INTERVAL_SECONDS", "invalid")
    assert send_reminders.main() == 1

    monkeypatch.setenv("REMINDER_INTERVAL_SECONDS", "60")
    assert send_reminders.main() == 0

    # --once invalid config
    monkeypatch.setattr("sys.argv", ["send_reminders", "--once"])
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert send_reminders.main() == 1
    assert "invalid_reminder_configuration" in capsys.readouterr().out

    # --once success and failure
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pw@localhost/db")
    fake_engine = MagicMock()
    monkeypatch.setattr("sqlalchemy.create_engine", lambda *_a, **_kw: fake_engine)
    fake_session = MagicMock()
    fake_session.__enter__.return_value = fake_session
    fake_session.__exit__.return_value = False
    monkeypatch.setattr("sqlalchemy.orm.Session", lambda _e: fake_session)
    monkeypatch.setattr(
        "app.modules.notifications.reminders.run_once",
        lambda *_a, **_kw: {"status": "ok", "sent": 2},
    )
    assert send_reminders.main() == 0
    assert '"sent": 2' in capsys.readouterr().out

    def fail_once(*_a: object, **_kw: object) -> dict[str, object]:
        raise RuntimeError("db down")

    monkeypatch.setattr("app.modules.notifications.reminders.run_once", fail_once)
    assert send_reminders.main() == 1
    assert "reminder_tick_failed" in capsys.readouterr().out


def test_demo_advisory_and_coaching_providers_cover_additional_branches() -> None:
    # Advisory provider with LOWER_IS_BETTER, suppressed feedback group, HR_PRIVATE sampled
    adv = DemoAdvisoryProvider().generate(
        {
            "audience": "HR_PRIVATE",
            "scores": {"kpi_score": "80.00", "feedback_score": "85.00", "final_score": "82.00"},
            "kpis": [
                {
                    "reference": "KPI-LATENCY",
                    "target": "100",
                    "actual": "250",
                    "weight": "100",
                    "direction": "LOWER_IS_BETTER",
                }
            ],
            "feedback": {
                "count": 3,
                "mean": "4.20",
                "groups": [
                    {"relationship": "PEER", "suppressed": True},
                    {"relationship": "MANAGER", "suppressed": False, "count": 1, "mean": "4.50"},
                ],
            },
            "comments": ["Tot"],
            "comments_sampled": True,
        }
    )
    assert adv.output.strengths
    assert any("ẩn để bảo mật" in item for item in adv.output.feedback_themes)
    assert any("rút gọn" in item for item in adv.output.caveats)

    # Coaching provider for HR_COORDINATION_PRIVATE & pending measurement
    coach = DemoCoachingProvider().generate(
        {
            "audience": "HR_COORDINATION_PRIVATE",
            "question": "Tiến độ điều phối thế nào?",
            "context": {
                "sources": [
                    {
                        "alias": "S1",
                        "kind": "coordination",
                        "data": {
                            "counts": {
                                "waiting_measurements": 3,
                                "blocked": 1,
                                "open_support_actions": 2,
                            }
                        },
                    },
                    {
                        "alias": "S2",
                        "kind": "measurement",
                        "data": {"status": "SUBMITTED"},
                    },
                ]
            },
        }
    )
    assert "điều phối" in coach.output.answer
    assert len(coach.output.observations) >= 2
