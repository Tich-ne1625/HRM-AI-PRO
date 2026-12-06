from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.audit.service import AuditWriter
from app.modules.notifications.models import Notification
from app.modules.review_settlement.models import SettlementPublication, SettlementReview

from .test_feedback_workflows import create_assignment
from .test_progress import decide, edit, goals
from .test_settlement import advance, path, prepare, publish
from .test_work_management import command, ok
from .test_work_management import flow as flow


def test_scoped_late_correction_preserves_publication_and_requires_republication(flow, monkeypatch):
    measurement = prepare(flow)
    instant = advance(flow, monkeypatch)
    published = ok(publish(flow)[0])
    case_data = command(
        expected_version=published["version"],
        body="Correct a transcribed value in this source only",
        measurement_ids=[measurement["id"]],
        input_due_at=(instant + timedelta(hours=4)).isoformat(),
        verification_due_at=(instant + timedelta(hours=8)).isoformat(),
    )
    requested = ok(flow["manager"].post(path(flow) + "/cases", json=case_data))
    case = requested["cases"][0]
    decision = command(
        expected_version=requested["version"],
        expected_case_version=case["version"],
        action="approve",
        body="Permit this window; the manager verifies the value",
    )
    assert (
        flow["manager"].post(path(flow) + f"/cases/{case['id']}", json=decision).status_code == 403
    )
    approved = ok(flow["hr"].post(path(flow) + f"/cases/{case['id']}", json=decision))
    assert approved["status"] == "STALE"
    queued = ok(
        flow["hr"].get(f"/api/v1/settlements/cycles/{flow['cycle']['id']}/queue?state=STALE")
    )
    assert queued["total"] == 1
    measurement = edit(flow, measurement, value="20")
    measurement = decide(flow, measurement, "submit")
    measurement = decide(flow, measurement, "verify", "manager")
    assert goals(flow)["goals"][0]["actual"] == "20.0000"
    assert (
        flow["owner"]
        .post(
            f"/api/v1/progress/goals/{flow['plan']['goals'][0]['id']}/measurements",
            json=command(
                source_key="NEW-LATE",
                value="50",
                occurred_at=measurement["occurred_at"],
                body="late new source",
            ),
        )
        .status_code
        == 409
    )
    current = ok(flow["hr"].get(path(flow)))
    close = command(
        expected_version=current["version"],
        expected_case_version=current["cases"][0]["version"],
        action="close",
        body="Window closed after source verification",
    )
    ok(flow["hr"].post(path(flow) + f"/cases/{case['id']}", json=close))
    republished = ok(publish(flow)[0])
    assert republished["publication"]["result"]["final_score"] == "38.00"
    assert republished["history"][1]["result"]["final_score"] == "31.00"
    stale_ack = command(
        expected_version=republished["version"],
        publication_id=published["publication"]["id"],
        kind="ACKNOWLEDGE",
        body="Read the earlier version",
    )
    assert flow["owner"].post(path(flow) + "/discuss", json=stale_ack).status_code == 409


def test_pending_correction_is_disclosed_without_replacing_verified_actual(flow, monkeypatch):
    measurement = prepare(flow)
    measurement = edit(flow, measurement, value="90")
    measurement = decide(flow, measurement, "submit")
    assert goals(flow)["goals"][0]["actual"] == "10.0000"
    advance(flow, monkeypatch)
    assert publish(flow)[0].json()["error"]["code"] == "settlement_not_ready"
    current = ok(flow["manager"].get(path(flow)))
    source = current["preview"]["evidence"]["excluded_sources"][0]
    data = command(
        expected_version=current["version"],
        measurement_id=source["measurement_id"],
        revision_id=source["revision_id"],
        body="Correction lacks proof; retain and disclose the last verified value",
    )
    ok(flow["manager"].post(path(flow) + "/dispositions", json=data))
    published = ok(publish(flow)[0])
    assert published["publication"]["result"]["final_score"] == "31.00"
    assert (
        published["publication"]["evidence"]["excluded_sources"][0]["disposition"] == data["body"]
    )


@pytest.mark.parametrize("same_id", [False, True])
def test_competing_publications_and_exactly_once_notices(flow, monkeypatch, same_id):
    prepare(flow)
    advance(flow, monkeypatch)
    preview = ok(flow["manager"].get(path(flow)))
    first = command(
        expected_version=0,
        body="Manager final comments",
        outcome="SCORED",
        expected_hash=preview["preview"]["hash"],
    )
    second = first if same_id else {**first, "client_request_id": str(uuid4())}
    clients = [flow["world"].client("manager"), flow["world"].client("manager")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(client.post, path(flow) + "/publish", json=data)
            for client, data in zip(clients, (first, second), strict=True)
        ]
        statuses = sorted(f.result(timeout=60).status_code for f in futures)
    assert statuses == ([200, 200] if same_id else [200, 409])
    with Session(flow["world"].engine) as session:
        assert session.scalar(select(func.count()).select_from(SettlementPublication)) == 1
        assert (
            session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.kind == "settlement.published")
            )
            == 2
        )


def test_audit_failure_rolls_back_publication_receipt_and_notifications(flow, monkeypatch):
    prepare(flow)
    advance(flow, monkeypatch)
    original = AuditWriter.record

    def broken(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("Injected failure after audit persistence")

    monkeypatch.setattr(AuditWriter, "record", broken)
    with pytest.raises(RuntimeError, match="Injected"):
        publish(flow)
    with Session(flow["world"].engine) as session:
        assert session.scalar(select(func.count()).select_from(SettlementReview)) == 0
        assert session.scalar(select(func.count()).select_from(SettlementPublication)) == 0
        assert not session.scalar(
            select(Notification.id).where(Notification.kind == "settlement.published")
        )


def test_write_roles_csrf_and_cutoff_cannot_be_bypassed(flow, monkeypatch):
    prepare(flow)
    advance(flow, monkeypatch)
    preview = ok(flow["manager"].get(path(flow)))
    data = command(
        expected_version=0,
        body="Attempted publication",
        outcome="SCORED",
        expected_hash=preview["preview"]["hash"],
    )
    for actor in ("hr", "owner"):
        assert flow[actor].post(path(flow) + "/publish", json=data).status_code == 403
    client = flow["world"].client("manager")
    del client.headers["X-CSRF-Token"]
    assert client.post(path(flow) + "/publish", json=data).status_code == 403
    participant = {"id": flow["participant"], "evidence_version": 6}
    response = create_assignment(flow["world"], participant, "bob", "PEER")
    assert response.json()["error"]["code"] == "workflow_cutoff"


def test_finalize_competing_with_reconciliation_never_leaves_partial_state(flow, monkeypatch):
    measurement = prepare(flow)
    advance(flow, monkeypatch)
    published = ok(publish(flow)[0])
    from datetime import datetime

    instant = datetime.fromisoformat(published["response_due_at"]) + timedelta(seconds=1)
    advance(flow, monkeypatch, when=instant)
    final = command(
        expected_version=published["version"],
        body="HR checks complete",
        publication_id=published["publication"]["id"],
        expected_hash=published["publication"]["content_hash"],
    )
    case = command(
        expected_version=published["version"],
        body="A source transcription needs a scoped correction",
        measurement_ids=[measurement["id"]],
        input_due_at=(instant + timedelta(hours=4)).isoformat(),
        verification_due_at=(instant + timedelta(hours=8)).isoformat(),
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(flow["hr"].post, path(flow) + "/finalize", json=final),
            pool.submit(flow["manager"].post, path(flow) + "/cases", json=case),
        ]
        statuses = sorted(f.result(timeout=60).status_code for f in futures)
    assert statuses == [200, 409]
    row = ok(flow["hr"].get(path(flow)))
    assert (row["status"] == "FINALIZED" and not row["cases"]) or (
        row["status"] == "STALE" and len(row["cases"]) == 1
    )
