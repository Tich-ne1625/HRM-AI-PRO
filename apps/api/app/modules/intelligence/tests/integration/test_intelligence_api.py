from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.intelligence.models import KnowledgeChunk, KpiRiskPrediction
from app.modules.intelligence.tests.integration.conftest import IntelligenceWorld


@pytest.mark.integration
def test_ml_metrics_endpoint_returns_stratified_confusion_matrix(
    intelligence_world: IntelligenceWorld,
) -> None:
    resp = intelligence_world.client("alice").get("/api/v1/intelligence/ml/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["model_version"] == "logreg-continuous-v1"
    assert body["split_ratio"] == "80/20 stratified"
    assert body["sample_count"] >= 60
    assert body["live_sample_count"] == 3
    assert body["tp"] + body["tn"] + body["fp"] + body["fn"] > 0
    for key in ("precision", "recall", "f1_score", "accuracy"):
        assert 0.0 <= body[key] <= 1.0

    missing_cycle = intelligence_world.client("hr").get(
        f"/api/v1/intelligence/ml/metrics?cycle_id={uuid4()}"
    )
    assert missing_cycle.status_code == 404


@pytest.mark.integration
def test_risk_prediction_rbac_and_persistence(intelligence_world: IntelligenceWorld) -> None:
    # Unauthenticated -> 401
    unauth = intelligence_world.client("alice")
    unauth.cookies.clear()
    assert unauth.get("/api/v1/intelligence/risk").status_code == 401

    # EMPLOYEE sees only own active plan
    emp_resp = intelligence_world.client("alice").get("/api/v1/intelligence/risk")
    assert emp_resp.status_code == 200
    emp_data = emp_resp.json()
    assert emp_data["scope_applied"] == "SELF"
    assert len(emp_data["items"]) == 1
    alice_item = emp_data["items"][0]
    assert alice_item["employee_code"] == "EMP-ALICE"
    assert alice_item["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert 0.0 <= alice_item["risk_score"] <= 1.0
    assert len(alice_item["top_reasons_vi"]) == 3
    assert len(alice_item["top_factors"]) == 3
    assert alice_item["features"]["overdue_actions_count"] == 2
    assert alice_item["features"]["deadline_extension_count"] == 1

    # Unlinked EMPLOYEE -> empty list
    unlinked_resp = intelligence_world.client("unlinked").get("/api/v1/intelligence/risk")
    assert unlinked_resp.status_code == 200
    assert unlinked_resp.json()["items"] == []

    # MANAGER sees direct reports + own department (TECH: alice + bob), never carol (SALES)
    mgr_resp = intelligence_world.client("mgr_tech").get("/api/v1/intelligence/risk")
    assert mgr_resp.status_code == 200
    mgr_data = mgr_resp.json()
    assert mgr_data["scope_applied"] == "TEAM"
    mgr_codes = {item["employee_code"] for item in mgr_data["items"]}
    assert mgr_codes == {"EMP-ALICE", "EMP-BOB"}

    # HR sees all active plans
    hr_resp = intelligence_world.client("hr").get("/api/v1/intelligence/risk")
    assert hr_resp.status_code == 200
    hr_data = hr_resp.json()
    assert hr_data["scope_applied"] == "ALL"
    assert {item["employee_code"] for item in hr_data["items"]} == {
        "EMP-ALICE",
        "EMP-BOB",
        "EMP-CAROL",
    }

    with Session(intelligence_world.engine) as session:
        persisted = session.scalars(select(KpiRiskPrediction)).all()
        assert len(persisted) == 3

    # Unknown cycle_id -> 404
    assert (
        intelligence_world.client("hr")
        .get(f"/api/v1/intelligence/risk?cycle_id={uuid4()}")
        .status_code
        == 404
    )


@pytest.mark.integration
def test_rag_reindex_privacy_and_rbac_query_isolation(
    intelligence_world: IntelligenceWorld,
) -> None:
    # EMPLOYEE cannot trigger reindex
    forbidden = intelligence_world.client("alice").post("/api/v1/intelligence/rag/reindex", json={})
    assert forbidden.status_code == 403

    # Missing CSRF header -> 403
    no_csrf = intelligence_world.client("hr")
    no_csrf.headers.pop("X-CSRF-Token", None)
    assert no_csrf.post("/api/v1/intelligence/rag/reindex", json={}).status_code == 403

    # HR reindexes active cycle
    reindex_resp = intelligence_world.client("hr").post(
        "/api/v1/intelligence/rag/reindex",
        json={"cycle_id": intelligence_world.cycle_id},
    )
    assert reindex_resp.status_code == 200
    r_body = reindex_resp.json()
    assert r_body["embedding_mode"] == "test_hash"
    assert r_body["by_source_type"]["work_plan"] == 3
    assert r_body["by_source_type"]["work_submission"] == 3
    assert r_body["by_source_type"]["checkin"] == 3
    # Alice has 3 responses -> included; Bob has 2 and Carol has 0 -> suppressed=2
    assert r_body["feedback_summaries_included"] == 1
    assert r_body["feedback_summaries_suppressed"] == 2
    assert r_body["chunks_indexed"] == 10

    # Verify idempotency on second reindex + strict privacy rules in DB
    second_reindex = intelligence_world.client("hr").post(
        "/api/v1/intelligence/rag/reindex", json={}
    )
    assert second_reindex.status_code == 200
    assert second_reindex.json()["chunks_indexed"] == 10

    with Session(intelligence_world.engine) as session:
        chunks = session.scalars(select(KnowledgeChunk)).all()
        assert len(chunks) == 10
        all_texts = "\n".join(c.content_text for c in chunks)
        assert "RAW_PRIVATE_FEEDBACK_COMMENT_ALICE" not in all_texts
        assert "PRIVATE_UNSHARED_NOTE" not in all_texts
        fb_chunks = [c for c in chunks if c.source_type == "feedback_summary"]
        assert len(fb_chunks) == 1
        assert fb_chunks[0].source_id == intelligence_world.participants["alice"]
        # PEER group had <3 responses, so PEER label must not appear in summary
        assert "PEER:" not in fb_chunks[0].content_text

    # CRITICAL SECURITY: EMPLOYEE (Alice) queries for Bob's & Carol's secret keywords!
    bob_secret_query = intelligence_world.client("alice").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "BETA_CONFIDENTIAL_LAUNCH_Y GAMMA_SALES_PIPELINE_Z", "limit": 5},
    )
    assert bob_secret_query.status_code == 200
    alice_res = bob_secret_query.json()
    assert alice_res["scope_applied"] == "SELF"
    assert alice_res["ai_mode"] == "demo_mock"
    assert alice_res["embedding_mode"] == "test_hash"
    for citation in alice_res["citations"]:
        assert "BETA_CONFIDENTIAL_LAUNCH_Y" not in citation["snippet"]
        assert "GAMMA_SALES_PIPELINE_Z" not in citation["snippet"]
        assert "EMP-BOB" not in citation["snippet"]
        assert "EMP-CAROL" not in citation["snippet"]

    # EMPLOYEE (Alice) queries her own plan keyword -> retrieves own citation
    own_query = intelligence_world.client("alice").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "ALPHA_SECRET_PROJECT_X", "limit": 5},
    )
    assert own_query.status_code == 200
    own_data = own_query.json()
    assert len(own_data["citations"]) >= 1
    assert any("ALPHA_SECRET_PROJECT_X" in c["snippet"] for c in own_data["citations"])
    assert own_data["citations"][0]["link"].startswith("/")

    # Unlinked employee -> empty citations
    unlinked_query = intelligence_world.client("unlinked").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "ALPHA_SECRET_PROJECT_X"},
    )
    assert unlinked_query.status_code == 200
    assert unlinked_query.json()["citations"] == []

    # MANAGER (mgr_tech) can retrieve Bob (TECH), never Carol (SALES)
    mgr_query = intelligence_world.client("mgr_tech").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "GAMMA_SALES_PIPELINE_Z BETA_CONFIDENTIAL_LAUNCH_Y", "limit": 5},
    )
    assert mgr_query.status_code == 200
    mgr_data = mgr_query.json()
    assert mgr_data["scope_applied"] == "TEAM"
    assert any("BETA_CONFIDENTIAL_LAUNCH_Y" in c["snippet"] for c in mgr_data["citations"])
    assert all("GAMMA_SALES_PIPELINE_Z" not in c["snippet"] for c in mgr_data["citations"])

    # HR can query cycle-wide across all departments + anonymized feedback summary
    hr_query = intelligence_world.client("hr").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "GAMMA_SALES_PIPELINE_Z", "limit": 5},
    )
    assert hr_query.status_code == 200
    hr_data = hr_query.json()
    assert hr_data["scope_applied"] == "ALL"
    assert any("GAMMA_SALES_PIPELINE_Z" in c["snippet"] for c in hr_data["citations"])

    # Missing cycle -> 404
    missing_q = intelligence_world.client("hr").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "test", "cycle_id": str(uuid4())},
    )
    assert missing_q.status_code == 404

    # ADMIN can query cycle-wide with explicit cycle_id (no Employee row)
    admin_q = intelligence_world.client("admin").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "ALPHA_SECRET_PROJECT_X", "cycle_id": intelligence_world.cycle_id},
    )
    assert admin_q.status_code == 200
    assert admin_q.json()["scope_applied"] == "ALL"

    # MANAGER can trigger reindex
    mgr_reindex = intelligence_world.client("mgr_tech").post(
        "/api/v1/intelligence/rag/reindex",
        json={"cycle_id": intelligence_world.cycle_id},
    )
    assert mgr_reindex.status_code == 200


@pytest.mark.integration
def test_embedding_provider_error_maps_to_503(
    intelligence_world: IntelligenceWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.intelligence import use_cases
    from app.modules.intelligence.engine import EmbeddingProviderError

    def _boom(*args: object, **kwargs: object) -> list[float]:
        raise EmbeddingProviderError("provider down")

    monkeypatch.setattr(use_cases, "embed_text", _boom)

    r1 = intelligence_world.client("hr").post("/api/v1/intelligence/rag/reindex", json={})
    assert r1.status_code == 503

    r2 = intelligence_world.client("alice").post(
        "/api/v1/intelligence/rag/query",
        json={"query": "KPI"},
    )
    assert r2.status_code == 503


@pytest.mark.integration
def test_local_fastembed_init_failure_returns_503(
    intelligence_world: IntelligenceWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sys
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.modules.intelligence import engine

    monkeypatch.setattr(engine, "_FASTEMBED_MODEL", None)
    monkeypatch.setattr(intelligence_world.app.state.settings, "embedding_mode", "local_fastembed")
    fake_fastembed = SimpleNamespace(
        TextEmbedding=MagicMock(side_effect=RuntimeError("offline container"))
    )
    monkeypatch.setitem(sys.modules, "fastembed", fake_fastembed)

    resp = intelligence_world.client("hr").post("/api/v1/intelligence/rag/reindex", json={})
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "embedding_provider_unavailable"


