from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.ai.demo_provider import DemoAdvisoryProvider
from app.modules.coaching.demo_provider import DemoCoachingProvider


@pytest.fixture(autouse=True)
def _clear_ai_and_demo_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "AI_MODE",
        "EMBEDDING_MODE",
        "DEMO_MODE",
        "DEMO_PASSWORD",
        "GITHUB_WEBHOOK_SECRET",
        "GEMINI_ENABLED",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)


def _base_settings(**kwargs: Any) -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test:test@localhost/db_test",
        **kwargs,
    )


def test_demo_mode_is_rejected_in_production() -> None:
    with pytest.raises(ValidationError, match="Demo mode is not allowed in production"):
        _base_settings(
            app_env="production",
            cookie_secure=True,
            access_signing_key="a" * 32,
            demo_mode=True,
        )

    with pytest.raises(ValidationError, match="Demo mock AI is not allowed in production"):
        _base_settings(
            app_env="production",
            cookie_secure=True,
            access_signing_key="a" * 32,
            ai_mode="demo_mock",
        )


def test_effective_ai_mode_resolution() -> None:
    assert _base_settings().effective_ai_mode == "off"
    assert _base_settings(demo_mode=True).effective_ai_mode == "demo_mock"
    assert _base_settings(demo_mode=True, ai_mode="off").effective_ai_mode == "off"
    assert (
        _base_settings(
            gemini_enabled=True,
            gemini_api_key="key",
            gemini_model="gemini-2.5-flash",
            demo_mode=True,
            ai_mode="auto",
        ).effective_ai_mode
        == "gemini"
    )
    assert (
        _base_settings(
            gemini_enabled=True,
            gemini_api_key="key",
            gemini_model="gemini-2.5-flash",
            demo_mode=True,
            ai_mode="demo_mock",
        ).effective_ai_mode
        == "demo_mock"
    )


def test_demo_advisory_provider_grounds_scores_and_kpis() -> None:
    result = DemoAdvisoryProvider().generate(
        {
            "audience": "PUBLIC",
            "scores": {"kpi_score": "88.00", "feedback_score": "90.00", "final_score": "88.60"},
            "kpis": [
                {
                    "reference": "KPI-01",
                    "target": "100",
                    "actual": "95",
                    "weight": "60",
                    "direction": "HIGHER_IS_BETTER",
                },
                {
                    "reference": "KPI-02",
                    "target": "100",
                    "actual": "70",
                    "weight": "40",
                    "direction": "HIGHER_IS_BETTER",
                },
            ],
            "feedback": {"count": 4, "mean": "4.50", "groups": []},
        }
    )
    assert result.model == "insighthr-demo-grounded-v1"
    assert "88.60" in result.output.summary
    assert any("KPI-01" in item for item in result.output.strengths)
    assert any("KPI-02" in item for item in result.output.improvement_areas)


def test_demo_coaching_provider_cites_only_valid_source_aliases() -> None:
    sources = [
        {
            "alias": "S1",
            "kind": "work",
            "data": {"title": "Tích hợp log", "blocked": True, "blocker": "Thiếu quyền"},
        },
        {
            "alias": "S2",
            "kind": "goal",
            "data": {
                "name": "Hạng mục QA",
                "method": "SUM",
                "actual": "4",
                "target": "15",
                "unit": "hạng mục",
            },
        },
    ]
    result = DemoCoachingProvider().generate(
        {
            "audience": "EMPLOYEE_PRIVATE",
            "question": "Tôi cần làm gì tiếp theo?",
            "context": {"sources": sources},
        }
    )
    assert result.model == "insighthr-demo-grounded-v1"
    aliases = {"S1", "S2"}
    for obs in result.output.observations:
        assert set(obs.source_ids).issubset(aliases)
    assert result.output.suggestions


def test_seed_showcase_refuses_production(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.cli import seed_showcase as cli

    monkeypatch.setattr(
        cli,
        "get_settings",
        lambda: _base_settings(
            app_env="production",
            cookie_secure=True,
            access_signing_key="a" * 32,
        ),
    )
    assert cli.main([]) == 1


def test_advance_cycle_timeline_does_not_mutate_append_only_publications() -> None:
    import inspect

    from app.modules.demo import router as demo_router

    source = inspect.getsource(demo_router.advance_cycle_timeline)
    assert "SettlementPublication" not in source
    assert "SettlementReview" in source


def test_seed_showcase_detaches_foundation_snapshots() -> None:
    import inspect

    from app.cli import seed_showcase as cli

    src_foundation = inspect.getsource(cli.ShowcaseBuilder.foundation)
    assert "expunge_all()" in src_foundation
    src_q4 = inspect.getsource(cli.ShowcaseBuilder.build_active_q4)
    assert "PreparationDraft.model_validate" in src_q4


def test_demo_and_showcase_audit_metadata_passes_allowlist() -> None:
    from unittest.mock import MagicMock
    from uuid import uuid4

    from app.cli.seed_showcase import DATASET, MARKER
    from app.modules.audit.service import AuditWriter

    writer = AuditWriter()
    session = MagicMock()
    actor_id = uuid4()

    writer.record(session, actor_id, MARKER, "demo_dataset", DATASET, DATASET, {})
    writer.record(
        session,
        actor_id,
        "auth.demo_switched",
        "user",
        str(actor_id),
        "req-1",
        {"role": "HR"},
    )
    writer.record(
        session,
        actor_id,
        "review_cycle.demo_timeline_advanced",
        "review_cycle",
        str(uuid4()),
        "req-2",
        {"version": 2, "status": "VERIFICATION_DUE"},
    )


def test_advance_cycle_response_due_preserves_schedule_when_verification_already_past(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from uuid import uuid4

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.core.database import get_db_session
    from app.core.errors import register_error_handling
    from app.core.policies import AuthContext, get_auth_context
    from app.models import AuthSession, ReviewCycle, SettlementReview, User, UserRole
    from app.modules.demo import router as demo_router

    now = datetime.now(UTC)
    original_schedule = {
        "timezone": "Asia/Ho_Chi_Minh",
        "acknowledgement_due_at": (now - timedelta(days=10)).isoformat(),
        "input_cutoff_at": (now - timedelta(hours=3)).isoformat(),
        "verification_due_at": (now - timedelta(hours=1)).isoformat(),
        "response_due_at": (now + timedelta(hours=72)).isoformat(),
    }
    cycle_id = uuid4()
    cycle = ReviewCycle(
        id=cycle_id,
        name="Q4",
        workflow_mode="CONTINUOUS",
        workflow_schedule=dict(original_schedule),
        version=2,
    )
    sr_published = SettlementReview(
        id=uuid4(),
        participant_id=uuid4(),
        status="PUBLISHED",
        finalized_at=None,
        response_due_at=now + timedelta(hours=72),
    )

    session = MagicMock()
    session.begin.return_value.__enter__.return_value = None
    session.begin.return_value.__exit__.return_value = False
    session.get.return_value = cycle
    session.scalars.side_effect = [[sr_published.participant_id], [sr_published]]

    app = FastAPI()
    app.state.settings = _base_settings(app_env="test", demo_mode=True)
    register_error_handling(app)
    app.include_router(demo_router.router)
    app.dependency_overrides[get_db_session] = lambda: session
    hr_user = User(id=uuid4(), email="hr.demo@example.com", role=UserRole.HR, is_active=True)
    app.dependency_overrides[get_auth_context] = lambda: AuthContext(
        user=hr_user, family_id=uuid4(), session=AuthSession()
    )
    monkeypatch.setattr(demo_router, "require_csrf", lambda _req, _sess: None)
    monkeypatch.setattr(demo_router, "AuditWriter", lambda: SimpleNamespace(record=lambda *a: None))

    resp = TestClient(app, headers={"Origin": "http://testserver"}).post(
        f"/api/v1/demo/advance-cycle/{cycle_id}",
        json={"stage": "RESPONSE_DUE"},
    )
    assert resp.status_code == 200
    assert cycle.workflow_schedule == original_schedule
    assert resp.json()["schedule"] == original_schedule
    assert sr_published.response_due_at is not None
    assert sr_published.response_due_at < now
