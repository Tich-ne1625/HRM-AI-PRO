from __future__ import annotations

import hashlib
import hmac
import io
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from openpyxl import Workbook  # type: ignore[import-untyped]
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.ingestion.models import IngestionEvent
from app.modules.ingestion.tests.integration.conftest import IngestionWorld
from app.modules.progress.models import Measurement, ProgressEvent, ProgressSnapshot
from app.modules.review_cycles.models import CycleParticipant, CycleStatus, ReviewCycle
from app.modules.review_settlement.evidence import collect as collect_settlement_evidence
from app.modules.work_management.models import EvidenceSubmission, WorkPlan

BASE = "/api/v1/ingestion"


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.mark.integration
def test_github_webhook_hmac_and_idempotency(ingestion_world: IngestionWorld) -> None:
    anon = ingestion_world.anon
    secret = ingestion_world.secret
    engine = ingestion_world.engine

    payload = {
        "action": "closed",
        "repository": {"full_name": "insighthr/core"},
        "sender": {"login": "alice"},
        "pull_request": {
            "number": 42,
            "title": "Optimize ingestion pipeline",
            "merged": True,
            "html_url": "https://github.com/insighthr/core/pull/42",
            "user": {"login": "alice", "email": "alice@example.com"},
        },
        "kpi_code": "KPI-DELIVERY",
    }
    raw_body = json.dumps(payload).encode("utf-8")

    # Missing/bad signature -> 401
    missing_resp = anon.post(f"{BASE}/webhooks/github", content=raw_body)
    assert missing_resp.status_code == 401
    bad_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=raw_body,
        headers={"X-Hub-Signature-256": "sha256=badsignature"},
    )
    assert bad_resp.status_code == 401

    # Invalid JSON with valid HMAC -> 422
    bad_json = b"not-json"
    bad_json_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=bad_json,
        headers={"X-Hub-Signature-256": _sign(secret, bad_json)},
    )
    assert bad_json_resp.status_code == 422

    # Valid signed delivery -> creates EvidenceSubmission, Measurement, Snapshot, IngestionEvent
    headers = {
        "X-Hub-Signature-256": _sign(secret, raw_body),
        "X-GitHub-Delivery": "deliv-pr-42",
        "X-GitHub-Event": "pull_request",
        "Content-Type": "application/json",
    }
    first = anon.post(f"{BASE}/webhooks/github", content=raw_body, headers=headers)
    assert first.status_code == 200, first.text
    first_data = first.json()
    assert first_data["source_type"] == "github_webhook"
    assert first_data["duplicate"] is False
    assert first_data["records_processed"] >= 1
    assert first_data["status"] == "PROCESSED"

    # Duplicate delivery -> idempotent 200 without duplicate DB records
    second = anon.post(f"{BASE}/webhooks/github", content=raw_body, headers=headers)
    assert second.status_code == 200, second.text
    second_data = second.json()
    assert second_data["duplicate"] is True
    assert second_data["event_id"] == first_data["event_id"]

    # Unsupported ping event -> 200 processed=0
    ping_body = json.dumps({"zen": "ok"}).encode("utf-8")
    ping_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=ping_body,
        headers={
            "X-Hub-Signature-256": _sign(secret, ping_body),
            "X-GitHub-Delivery": "deliv-ping-1",
            "X-GitHub-Event": "ping",
        },
    )
    assert ping_resp.status_code == 200
    assert ping_resp.json()["records_processed"] == 0

    # Unmatched author -> 200 with error_summary
    unknown_body = json.dumps(
        {
            "action": "opened",
            "issue": {"number": 9, "title": "Unknown user", "user": {"login": "stranger"}},
        }
    ).encode("utf-8")
    unknown_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=unknown_body,
        headers={
            "X-Hub-Signature-256": _sign(secret, unknown_body),
            "X-GitHub-Delivery": "deliv-unknown-1",
            "X-GitHub-Event": "issues",
        },
    )
    assert unknown_resp.status_code == 200
    assert "stranger" in (unknown_resp.json()["error_summary"] or "")

    with Session(engine) as session:
        assert session.scalar(select(func.count(EvidenceSubmission.id))) == 1
        assert session.scalar(select(func.count(Measurement.id))) == 1
        assert session.scalar(select(func.count(IngestionEvent.id))) == 3
        assert (
            session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.action == "ingestion.github_webhook"
                )
            )
            == 3
        )


@pytest.mark.integration
def test_batch_upload_csv_xlsx_dedup_zscore_and_rbac(ingestion_world: IngestionWorld) -> None:
    hr = ingestion_world.client("hr")
    manager = ingestion_world.client("manager")
    employee = ingestion_world.client("alice")
    engine = ingestion_world.engine

    sample_csv = (
        b"employee_code,kpi_code,period_date,value\n"
        b"NV-ALICE,KPI-DELIVERY,2026-12-01,2"
    )

    # RBAC: EMPLOYEE gets 403
    emp_resp = employee.post(
        f"{BASE}/batch-upload",
        files={"file": ("m.csv", sample_csv, "text/csv")},
    )
    assert emp_resp.status_code == 403
    assert emp_resp.json()["error"]["code"] == "forbidden"

    # CSRF check: missing token -> 403
    no_csrf = manager.post(
        f"{BASE}/batch-upload",
        headers={"Origin": "http://testserver", "X-CSRF-Token": "wrong"},
        files={"file": ("m.csv", sample_csv, "text/csv")},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_failed"

    # Manager uploads CSV with 9 normal rows, 1 dup key, 1 Z-score outlier, 1 Bob row
    base_date = datetime.now(UTC).date()
    lines = ["employee_code,kpi_code,period_date,value,note"]
    for i in range(9):
        d = (base_date - timedelta(days=i)).isoformat()
        lines.append(f"NV-ALICE,KPI-DELIVERY,{d},{2 + (i % 2)},Normal sprint {i}")
    lines.append(f"NV-ALICE,KPI-DELIVERY,{base_date.isoformat()},99,Duplicate row")
    outlier_date = (base_date - timedelta(days=10)).isoformat()
    lines.append(f"NV-ALICE,KPI-DELIVERY,{outlier_date},180,Spike outlier")
    other_date = (base_date - timedelta(days=11)).isoformat()
    lines.append(f"NV-BOB,KPI-DELIVERY,{other_date},3,Unauthorized employee")

    csv_bytes = "\n".join(lines).encode("utf-8")
    resp = manager.post(
        f"{BASE}/batch-upload",
        files={"file": ("team.csv", csv_bytes, "text/csv")},
        headers={"X-Idempotency-Key": "batch-mgr-1"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["source_type"] == "csv_batch"
    assert data["status"] == "PARTIAL"
    assert data["duplicates_skipped"] == 1
    assert data["anomalies_detected"] == 1
    assert abs(data["anomalies"][0]["z_score"]) > 2.5
    assert data["anomalies"][0]["value"] == 180.0
    assert data["records_processed"] == 9
    assert len(data["rejected_rows"]) == 1
    assert "Not authorized" in data["rejected_rows"][0]["reason"]

    # Idempotent repeat returns duplicate=True
    dup_resp = manager.post(
        f"{BASE}/batch-upload",
        files={"file": ("team.csv", csv_bytes, "text/csv")},
        headers={"X-Idempotency-Key": "batch-mgr-1"},
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["duplicate"] is True

    # HR uploads XLSX across RATIO, LAST, and MILESTONE KPIs
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["employee_code", "kpi_code", "period_date", "value", "note"])
    ws.append(["NV-BOB", "KPI-SLA", base_date.isoformat(), 92, "XLSX SLA"])
    ws.append(["NV-BOB", "KPI-COVERAGE", base_date.isoformat(), 88, "XLSX Coverage"])
    ws.append(["NV-BOB", "KPI-LAUNCH", base_date.isoformat(), 0, "XLSX Milestone 0"])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)

    xlsx_resp = hr.post(
        f"{BASE}/batch-upload",
        files={
            "file": (
                "hr_metrics.xlsx",
                xlsx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        headers={"X-Idempotency-Key": "batch-hr-xlsx"},
    )
    assert xlsx_resp.status_code == 200, xlsx_resp.text
    xlsx_data = xlsx_resp.json()
    assert xlsx_data["status"] == "PROCESSED"
    assert xlsx_data["records_processed"] == 3
    assert xlsx_data["anomalies_detected"] == 0

    with Session(engine) as session:
        assert session.scalar(select(func.count(Measurement.id))) == 12
        assert (session.scalar(select(func.count(ProgressSnapshot.id))) or 0) >= 2
        assert (
            session.scalar(
                select(func.count(AuditLog.id)).where(AuditLog.action == "ingestion.csv_batch")
            )
            == 2
        )


@pytest.mark.integration
def test_simulate_sync_and_events_rbac_scoping(ingestion_world: IngestionWorld) -> None:
    hr = ingestion_world.client("hr")
    manager = ingestion_world.client("manager")
    other_mgr = ingestion_world.client("other_mgr")
    employee = ingestion_world.client("alice")
    admin = ingestion_world.client("admin")

    # EMPLOYEE / ADMIN forbidden
    assert employee.post(f"{BASE}/simulate-sync", json={}).status_code == 403
    assert employee.get(f"{BASE}/events").status_code == 403
    assert admin.get(f"{BASE}/events").status_code == 403

    # HR simulate-sync with idempotency_key
    hr_sim = hr.post(
        f"{BASE}/simulate-sync",
        json={"idempotency_key": "q4-demo-1", "include_anomaly": True},
    )
    assert hr_sim.status_code == 200, hr_sim.text
    hr_sim_data = hr_sim.json()
    assert hr_sim_data["source_type"] == "demo_sim"
    assert hr_sim_data["status"] == "PARTIAL"
    assert hr_sim_data["anomalies_detected"] == 1
    assert hr_sim_data["records_processed"] == 10

    # Idempotent replay
    hr_sim_dup = hr.post(
        f"{BASE}/simulate-sync",
        json={"idempotency_key": "q4-demo-1", "include_anomaly": True},
    )
    assert hr_sim_dup.status_code == 200
    assert hr_sim_dup.json()["duplicate"] is True

    # Manager simulate-sync without anomaly
    mgr_sim = manager.post(f"{BASE}/simulate-sync", json={"include_anomaly": False})
    assert mgr_sim.status_code == 200, mgr_sim.text
    assert mgr_sim.json()["status"] == "PROCESSED"
    assert mgr_sim.json()["anomalies_detected"] == 0

    # GET /events scoping: HR sees both, manager sees only own, other_mgr sees 0
    hr_events = hr.get(f"{BASE}/events")
    assert hr_events.status_code == 200
    assert hr_events.json()["total"] == 2
    assert hr_events.json()["total_anomalies"] == 1

    mgr_events = manager.get(f"{BASE}/events")
    assert mgr_events.status_code == 200
    assert mgr_events.json()["total"] == 1
    assert mgr_events.json()["items"][0]["id"] == mgr_sim.json()["event_id"]

    other_events = other_mgr.get(f"{BASE}/events")
    assert other_events.status_code == 200
    assert other_events.json()["total"] == 0


@pytest.mark.integration
def test_ingestion_edge_cases_and_error_paths(ingestion_world: IngestionWorld) -> None:
    hr = ingestion_world.client("hr")
    anon = ingestion_world.anon
    secret = ingestion_world.secret
    engine = ingestion_world.engine
    today = datetime.now(UTC).date()

    # Non-dict JSON webhook -> 422
    arr_body = b"[1, 2, 3]"
    arr_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=arr_body,
        headers={"X-Hub-Signature-256": _sign(secret, arr_body)},
    )
    assert arr_resp.status_code == 422

    # Push webhook matching Bob by email & creating verified measurement (no kpi_code hint)
    push_body = json.dumps(
        {
            "after": "deadbeef1234",
            "repository": {"full_name": "insighthr/core"},
            "pusher": {"name": "bob_gh", "email": "bob@example.com"},
            "head_commit": {"message": "Close NV-BOB task", "url": "https://github.com/c/2"},
            "commits": [{"id": "1"}],
        }
    ).encode("utf-8")
    push_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=push_body,
        headers={
            "X-Hub-Signature-256": _sign(secret, push_body),
            "X-GitHub-Delivery": "deliv-push-bob",
            "X-GitHub-Event": "push",
        },
    )
    assert push_resp.status_code == 200
    assert push_resp.json()["records_processed"] == 1

    # Webhook matching by employee_code login directly
    code_body = json.dumps(
        {
            "action": "closed",
            "issue": {"number": 55, "title": "Code login match", "user": {"login": "NV-BOB"}},
        }
    ).encode("utf-8")
    code_resp = anon.post(
        f"{BASE}/webhooks/github",
        content=code_body,
        headers={
            "X-Hub-Signature-256": _sign(secret, code_body),
            "X-GitHub-Delivery": "deliv-issue-code",
            "X-GitHub-Event": "issues",
        },
    )
    assert code_resp.status_code == 200
    assert code_resp.json()["records_processed"] == 1

    # Invalid upload payload -> 422
    bad_json_upload = hr.post(f"{BASE}/batch-upload", json={"filename": "x.csv"})
    assert bad_json_upload.status_code == 422
    bad_csv_upload = hr.post(
        f"{BASE}/batch-upload",
        files={"file": ("bad.csv", b"col1,col2\n1,2", "text/csv")},
    )
    assert bad_csv_upload.status_code == 422

    # Batch upload via JSON rows exercising validation, unknown emp, KPI, date, RATIO, MILESTONE
    rejected_resp = hr.post(
        f"{BASE}/batch-upload",
        json={
            "idempotency_key": "batch-all-rejected",
            "rows": [
                {
                    "employee_code": "NV-ALICE",
                    "kpi_code": "KPI-DELIVERY",
                    "period_date": today.isoformat(),
                    "value": "not-a-number",
                },
                {
                    "employee_code": "NV-MISSING",
                    "kpi_code": "KPI-DELIVERY",
                    "period_date": today.isoformat(),
                    "value": 5,
                },
                {
                    "employee_code": "NV-ALICE",
                    "kpi_code": "KPI-UNKNOWN",
                    "period_date": today.isoformat(),
                    "value": 5,
                },
                {
                    "employee_code": "NV-ALICE",
                    "kpi_code": "KPI-DELIVERY",
                    "period_date": (today - timedelta(days=120)).isoformat(),
                    "value": 5,
                },
                {
                    "employee_code": "NV-ALICE",
                    "kpi_code": "KPI-SLA",
                    "period_date": today.isoformat(),
                    "value": 150,
                },
                {
                    "employee_code": "NV-ALICE",
                    "kpi_code": "KPI-LAUNCH",
                    "period_date": today.isoformat(),
                    "value": 9,
                },
            ],
        },
    )
    assert rejected_resp.status_code == 200, rejected_resp.text
    rej_data = rejected_resp.json()
    assert rej_data["status"] == "REJECTED"
    assert rej_data["records_processed"] == 0
    assert len(rej_data["rejected_rows"]) == 6

    # Duplicate source_key already persisted in DB gets skipped cleanly + RATIO baseline query
    dup_source_resp = hr.post(
        f"{BASE}/batch-upload",
        json={
            "idempotency_key": "batch-dup-source-1",
            "rows": [
                {
                    "employee_code": "NV-BOB",
                    "kpi_code": "KPI-SLA",
                    "period_date": today.isoformat(),
                    "value": 94,
                    "source_key": "fixed-source-key-1",
                }
            ],
        },
    )
    assert dup_source_resp.status_code == 200
    assert dup_source_resp.json()["records_processed"] == 1

    dup_source_resp2 = hr.post(
        f"{BASE}/batch-upload",
        json={
            "idempotency_key": "batch-dup-source-2",
            "rows": [
                {
                    "employee_code": "NV-BOB",
                    "kpi_code": "KPI-SLA",
                    "period_date": today.isoformat(),
                    "value": 94,
                    "source_key": "fixed-source-key-1",
                }
            ],
        },
    )
    assert dup_source_resp2.status_code == 200
    assert dup_source_resp2.json()["records_processed"] == 0
    assert dup_source_resp2.json()["duplicates_skipped"] == 1

    # Simulate sync with no active plans -> 409
    with Session(engine) as session, session.begin():
        session.execute(update(ReviewCycle).values(status=CycleStatus.CLOSED))
    no_plans_resp = hr.post(f"{BASE}/simulate-sync", json={})
    assert no_plans_resp.status_code == 409


@pytest.mark.integration
def test_ingested_measurement_emits_verify_event_and_passes_settlement_evidence(
    ingestion_world: IngestionWorld,
) -> None:
    hr = ingestion_world.client("hr")
    engine = ingestion_world.engine
    alice_plan_id = UUID(str(ingestion_world.plans["alice"]["id"]))
    today = datetime.now(UTC).date()

    resp = hr.post(
        f"{BASE}/batch-upload",
        json={
            "idempotency_key": "batch-settlement-verify-1",
            "rows": [
                {
                    "employee_code": "NV-ALICE",
                    "kpi_code": "KPI-DELIVERY",
                    "period_date": today.isoformat(),
                    "value": 5,
                    "source_key": "jira:sprint-10:alice",
                    "note": "Sprint 10 delivered items",
                }
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["records_processed"] == 1

    with Session(engine) as session:
        measurement = session.scalar(
            select(Measurement).where(
                Measurement.plan_id == alice_plan_id,
                Measurement.source_key == "jira:sprint-10:alice",
            )
        )
        assert measurement is not None
        assert measurement.status == "VERIFIED"

        verify_event = session.scalar(
            select(ProgressEvent).where(
                ProgressEvent.plan_id == alice_plan_id,
                ProgressEvent.measurement_id == measurement.id,
                ProgressEvent.kind == "measurement.verify",
            )
        )
        assert verify_event is not None
        assert verify_event.payload.get("number") == 1
        assert verify_event.payload.get("private") is False

        plan = session.get(WorkPlan, alice_plan_id)
        assert plan is not None
        participant = session.scalar(
            select(CycleParticipant).where(CycleParticipant.id == plan.participant_id)
        )
        assert participant is not None
        cycle = session.scalar(select(ReviewCycle).where(ReviewCycle.id == participant.cycle_id))
        assert cycle is not None

        evidence = collect_settlement_evidence(session, plan, participant, cycle)
        issue_codes = [issue["code"] for issue in evidence["issues"]]
        assert "source_verification_missing" not in issue_codes

        matching_sources = [
            src
            for goal in evidence["bundle"]["progress"]["goals"]
            for src in goal["sources"]
            if src["measurement_id"] == str(measurement.id)
        ]
        assert len(matching_sources) == 1
        assert matching_sources[0]["verification_event_id"] == str(verify_event.id)
        assert matching_sources[0]["verified_at"] == verify_event.created_at.isoformat()
