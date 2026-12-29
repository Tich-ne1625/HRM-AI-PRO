from __future__ import annotations

import ast
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.modules.intelligence import engine
from app.modules.intelligence.engine import (
    EMBEDDING_DIM,
    FASTEMBED_MODEL_NAME,
    FEATURE_NAMES,
    MODEL_VERSION,
    EmbeddingProviderError,
    PlanRiskInput,
    compute_snapshot_progress_ratio,
    compute_velocity_slope,
    derive_risk_label,
    embed_text,
    embed_text_hash,
    score_plan,
    synthesize_rag_answer,
    train_and_evaluate,
)


def _sample(
    idx: int = 1,
    *,
    progress: float = 0.8,
    elapsed: float = 0.7,
    velocity: float = 0.15,
    overdue: int = 0,
    extensions: int = 0,
    label: int | None = None,
) -> PlanRiskInput:
    return PlanRiskInput(
        work_plan_id=f"00000000-0000-0000-0000-{idx:012d}",
        cycle_id="00000000-0000-0000-0001-000000000001",
        employee_id=f"00000000-0000-0002-0000-{idx:012d}",
        employee_code=f"EMP-{idx:03d}",
        employee_name=f"Nhân viên {idx}",
        department_name="TECH",
        progress_ratio=progress,
        time_elapsed_ratio=elapsed,
        pace_gap=round(elapsed - progress, 4),
        velocity_slope=velocity,
        overdue_actions_count=overdue,
        deadline_extension_count=extensions,
        snapshot_count=2,
        is_at_risk_label=label,
    )


def test_engine_has_no_sqlalchemy_imports() -> None:
    engine_path = Path(engine.__file__)
    tree = ast.parse(engine_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "sqlalchemy" not in imported
    assert "fastapi" not in imported


def test_snapshot_progress_ratio_and_velocity_slope() -> None:
    assert compute_snapshot_progress_ratio({}) == 0.0
    assert compute_snapshot_progress_ratio({"goals": ["bad"]}) == 0.0
    assert (
        compute_snapshot_progress_ratio(
            {
                "goals": [
                    {"actual": "50", "target": "100"},
                    {"actual": None, "target": "100"},
                    {"actual": "bad", "target": "100"},
                    {"actual": "5", "target": "0"},
                    {"actual": "300", "target": "100"},
                ]
            }
        )
        == 0.6
    )

    assert compute_velocity_slope([]) == 0.0
    assert compute_velocity_slope([(0.0, 0.2)]) == 0.0
    assert compute_velocity_slope([(5.0, 0.2), (5.0, 0.45)]) == 0.25
    assert compute_velocity_slope([(0.0, 0.1), (30.0, 0.4), (60.0, 0.7)]) == 0.3


def test_derive_risk_label_rules() -> None:
    assert derive_risk_label(_sample(label=1)) == 1
    assert derive_risk_label(_sample(label=0)) == 0
    assert derive_risk_label(_sample(progress=0.4, elapsed=0.7)) == 1
    assert derive_risk_label(_sample(progress=0.8, elapsed=0.8, overdue=2)) == 1
    assert derive_risk_label(_sample(progress=0.65, elapsed=0.75, extensions=2)) == 1
    assert derive_risk_label(_sample(progress=0.5, elapsed=0.65)) == 1
    assert derive_risk_label(_sample(progress=0.85, elapsed=0.7, overdue=0)) == 0


def test_ml_pipeline_trains_with_synthetic_augmentation_and_top3_reasons() -> None:
    live = [
        _sample(1, progress=0.2, elapsed=0.85, velocity=-0.1, overdue=3, extensions=2),
        _sample(2, progress=0.9, elapsed=0.75, velocity=0.3, overdue=0, extensions=0),
    ]
    pipeline, metrics = train_and_evaluate(live)
    assert metrics.model_version == MODEL_VERSION
    assert metrics.live_sample_count == 2
    assert metrics.synthetic_sample_count >= 60
    assert metrics.sample_count == metrics.live_sample_count + metrics.synthetic_sample_count
    assert metrics.tp + metrics.tn + metrics.fp + metrics.fn > 0
    assert 0.0 <= metrics.precision <= 1.0
    assert 0.0 <= metrics.recall <= 1.0
    assert 0.0 <= metrics.f1_score <= 1.0
    assert 0.0 <= metrics.accuracy <= 1.0

    high_scored = score_plan(pipeline, live[0])
    assert high_scored.risk_level == "HIGH"
    assert high_scored.risk_score >= 0.65
    assert len(high_scored.top_factors) == 3
    assert len(high_scored.top_reasons_vi) == 3
    assert all(isinstance(r, str) and len(r) > 10 for r in high_scored.top_reasons_vi)
    assert set(high_scored.features.keys()) == set(FEATURE_NAMES)

    low_scored = score_plan(pipeline, live[1])
    assert low_scored.risk_level == "LOW"
    assert low_scored.risk_score < 0.35
    assert len(low_scored.top_factors) == 3
    assert len(low_scored.top_reasons_vi) == 3


def test_ml_pipeline_without_augmentation_when_enough_live_samples() -> None:
    live: list[PlanRiskInput] = []
    for idx in range(1, 25):
        live.append(
            _sample(idx, progress=0.9, elapsed=0.7, velocity=0.25, overdue=0, extensions=0)
        )
    for idx in range(25, 51):
        live.append(
            _sample(idx, progress=0.25, elapsed=0.85, velocity=-0.1, overdue=3, extensions=2)
        )
    pipeline, metrics = train_and_evaluate(live)
    assert metrics.live_sample_count == 50
    assert metrics.synthetic_sample_count == 0
    assert metrics.sample_count == 50
    assert metrics.accuracy >= 0.8

    borderline = _sample(99, progress=0.55, elapsed=0.75, velocity=0.02, overdue=1, extensions=1)
    scored = score_plan(pipeline, borderline)
    assert scored.risk_level in {"LOW", "MEDIUM", "HIGH"}
    assert 0.0 <= scored.risk_score <= 1.0


def test_test_hash_embedding_determinism_and_normalization() -> None:
    v1 = embed_text("KPI giao hàng đạt QA quý 4", mode="test_hash")
    v2 = embed_text("KPI   giao hàng đạt QA quý 4", mode="test_hash")
    v_related = embed_text("KPI giao hàng đạt QA", mode="test_hash")
    v_unrelated = embed_text("Lịch nghỉ phép năm doanh nghiệp", mode="test_hash")
    v_empty = embed_text("   ", mode="test_hash")

    assert len(v1) == EMBEDDING_DIM
    assert v1 == v2
    assert math.isclose(float(np.linalg.norm(v1)), 1.0, rel_tol=1e-5)
    assert math.isclose(float(np.linalg.norm(v_empty)), 1.0, rel_tol=1e-5)

    sim_related = float(np.dot(v1, v_related))
    sim_unrelated = float(np.dot(v1, v_unrelated))
    assert sim_related > sim_unrelated

    assert embed_text_hash("abc") == embed_text("abc", mode="test_hash")


def test_fastembed_and_gemini_embedding_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    assert FASTEMBED_MODEL_NAME == "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    fake_model = MagicMock()
    fake_model.embed.return_value = [np.ones(EMBEDDING_DIM, dtype=np.float64) * 2.0]
    monkeypatch.setattr(engine, "_FASTEMBED_MODEL", fake_model)

    vec = embed_text("Tiến độ dự án", mode="local_fastembed", kind="query")
    assert len(vec) == EMBEDDING_DIM
    assert math.isclose(float(np.linalg.norm(vec)), 1.0, rel_tol=1e-5)
    fake_model.embed.assert_called_once_with(["Tiến độ dự án"])

    fake_model.embed.return_value = []
    with pytest.raises(EmbeddingProviderError):
        embed_text("Tiến độ", mode="local_fastembed", kind="passage")

    fake_model.embed.side_effect = RuntimeError("onnx runtime failure")
    with pytest.raises(EmbeddingProviderError):
        embed_text("Tiến độ", mode="local_fastembed", kind="passage")

    # TextEmbedding init failure (e.g. offline download failure) raises EmbeddingProviderError
    monkeypatch.setattr(engine, "_FASTEMBED_MODEL", None)
    fake_fastembed_mod = SimpleNamespace(
        TextEmbedding=MagicMock(side_effect=ValueError("model download blocked"))
    )
    monkeypatch.setitem(sys.modules, "fastembed", fake_fastembed_mod)
    with pytest.raises(EmbeddingProviderError):
        embed_text("Tiến độ", mode="local_fastembed", kind="query")
    fake_fastembed_mod.TextEmbedding.assert_called_once_with(model_name=FASTEMBED_MODEL_NAME)

    with pytest.raises(EmbeddingProviderError):
        embed_text("Tiến độ", mode="gemini", gemini_api_key="")

    with pytest.raises(EmbeddingProviderError):
        embed_text("Tiến độ", mode="unknown_mode")

    # Mock google.genai for gemini mode
    fake_client = MagicMock()
    fake_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[3.0, 4.0] + [0.0] * 10)]
    )
    fake_genai = MagicMock()
    fake_genai.Client.return_value = fake_client
    fake_types = MagicMock()
    fake_google = SimpleNamespace(genai=fake_genai)
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    gem_vec = embed_text("Test Gemini", mode="gemini", gemini_api_key="fake-key")
    assert len(gem_vec) == EMBEDDING_DIM
    assert math.isclose(float(np.linalg.norm(gem_vec)), 1.0, rel_tol=1e-5)
    fake_client.close.assert_called_once()


def test_synthesize_rag_answer_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    empty = synthesize_rag_answer(query="KPI?", citations=[], ai_mode="demo_mock")
    assert "Không tìm thấy" in empty

    citations = [
        {
            "source_type": "work_plan",
            "source_id": "id-1",
            "snippet": "Hoàn thành 10 hạng mục QA",
            "score": 0.91,
            "link": "/work-management?planId=id-1",
        }
    ]
    demo_ans = synthesize_rag_answer(query="Tiến độ QA?", citations=citations, ai_mode="demo_mock")
    assert "[1]" in demo_ans
    assert "Hoàn thành 10 hạng mục QA" in demo_ans

    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = SimpleNamespace(
        text="Nhân viên đã hoàn thành 10 hạng mục QA [1]."
    )
    fake_genai = MagicMock()
    fake_genai.Client.return_value = fake_client
    fake_types = MagicMock()
    monkeypatch.setitem(sys.modules, "google", SimpleNamespace(genai=fake_genai))
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    gem_ans = synthesize_rag_answer(
        query="Tiến độ QA?",
        citations=citations,
        ai_mode="gemini",
        gemini_api_key="fake-key",
        gemini_model="gemini-2.5-flash",
    )
    assert "[1]" in gem_ans

    fake_client.models.generate_content.side_effect = RuntimeError("network")
    fallback_ans = synthesize_rag_answer(
        query="Tiến độ QA?",
        citations=citations,
        ai_mode="gemini",
        gemini_api_key="fake-key",
        gemini_model="gemini-2.5-flash",
    )
    assert "Hoàn thành 10 hạng mục QA" in fallback_ans
