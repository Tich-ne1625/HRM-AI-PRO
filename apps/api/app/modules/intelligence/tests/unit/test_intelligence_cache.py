from __future__ import annotations

import time
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.modules.intelligence import use_cases
from app.modules.intelligence.engine import PlanRiskInput, train_and_evaluate
from app.modules.intelligence.repository import IntelligenceRepository
from app.modules.users.models import UserRole


def _sample(idx: int) -> PlanRiskInput:
    return PlanRiskInput(
        work_plan_id=f"00000000-0000-0000-0000-{idx:012d}",
        cycle_id="00000000-0000-0000-0001-000000000001",
        employee_id=f"00000000-0000-0002-0000-{idx:012d}",
        employee_code=f"EMP-{idx:03d}",
        employee_name=f"Nhân viên {idx}",
        department_name="TECH",
        progress_ratio=0.75,
        time_elapsed_ratio=0.6,
        pace_gap=-0.15,
        velocity_slope=0.2,
        overdue_actions_count=0,
        deadline_extension_count=0,
        snapshot_count=2,
    )


def test_ml_cache_eviction_and_expiry(monkeypatch: pytest.MonkeyPatch) -> None:
    use_cases.invalidate_ml_cache()
    monkeypatch.setattr(use_cases, "_ML_CACHE_MAX_ENTRIES", 2)

    clock = 100.0
    monkeypatch.setattr(time, "monotonic", lambda: clock)

    train_calls = 0
    original_train = train_and_evaluate

    def _spy_train(samples: object) -> object:
        nonlocal train_calls
        train_calls += 1
        return original_train(samples)  # type: ignore[arg-type]

    monkeypatch.setattr(use_cases, "train_and_evaluate", _spy_train)

    use_cases._get_or_train_model(samples=[_sample(1)], cycle_id=None)
    use_cases._get_or_train_model(samples=[_sample(2)], cycle_id=None)
    use_cases._get_or_train_model(samples=[_sample(3)], cycle_id=None)
    assert train_calls == 3
    assert len(use_cases._ML_MODEL_CACHE) == 2

    # Advance past TTL so expired entries are pruned
    clock = 200.0
    use_cases._get_or_train_model(samples=[_sample(3)], cycle_id=None)
    assert train_calls == 4
    assert len(use_cases._ML_MODEL_CACHE) == 1
    use_cases.invalidate_ml_cache()


def test_query_embed_cache_for_local_fastembed(monkeypatch: pytest.MonkeyPatch) -> None:
    use_cases.invalidate_ml_cache()
    monkeypatch.setattr(use_cases, "_QUERY_EMBED_CACHE_MAX_ENTRIES", 2)

    calls: list[str] = []

    def _fake_embed(
        text: str,
        *,
        mode: str,
        kind: str = "passage",
        gemini_api_key: str = "",
    ) -> list[float]:
        del mode, kind, gemini_api_key
        calls.append(text)
        return [0.1, 0.2]

    monkeypatch.setattr(use_cases, "embed_text", _fake_embed)
    monkeypatch.setattr(use_cases, "_DEFAULT_EMBED_TEXT", _fake_embed)

    session = MagicMock()
    service = use_cases.IntelligenceService(session, Settings(_env_file=None))

    assert service._embed_query("q1", mode="local_fastembed", gemini_key="") == [0.1, 0.2]
    assert service._embed_query("q1", mode="local_fastembed", gemini_key="") == [0.1, 0.2]
    assert calls == ["q1"]

    assert service._embed_query("q2", mode="local_fastembed", gemini_key="") == [0.1, 0.2]
    assert service._embed_query("q3", mode="local_fastembed", gemini_key="") == [0.1, 0.2]
    assert len(use_cases._QUERY_EMBED_CACHE) == 2
    use_cases.invalidate_ml_cache()


def test_risk_overview_no_cycle_and_empty_repository_helpers() -> None:
    session = MagicMock()
    session.begin.return_value.__enter__ = MagicMock(return_value=None)
    session.begin.return_value.__exit__ = MagicMock(return_value=False)

    service = use_cases.IntelligenceService(session, Settings(_env_file=None))
    service.repo.resolve_cycle = MagicMock(return_value=None)  # type: ignore[method-assign]

    ctx = SimpleNamespace(user=SimpleNamespace(id=uuid4(), role=UserRole.HR))
    resp = service.get_risk_overview(
        context=ctx,  # type: ignore[arg-type]
        cycle_id=None,
        request_id="req-1",
    )
    assert resp.cycle_id is None
    assert resp.items == []

    repo = IntelligenceRepository(session)
    assert (
        repo.load_fresh_risk_predictions(
            cycle_id=uuid4(),
            work_plan_ids=[],
            model_version="v1",
            now=datetime.now(UTC),
        )
        == {}
    )
    assert (
        repo.replace_risk_predictions(
            cycle_id=uuid4(),
            scored_items=[],
            model_version="v1",
        )
        == []
    )
