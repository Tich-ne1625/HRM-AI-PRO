from datetime import datetime, timedelta
from uuid import UUID

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.modules.progress.models import ProgressEvent
from app.modules.review_cycles.models import CycleParticipant
from app.modules.review_settlement.models import SettlementPublication, SettlementReview

from .test_feedback_workflows import create_assignment, submit
from .test_progress import create, decide
from .test_work_management import activate, command, ok
from .test_work_management import flow as flow


def path(flow):
    return f"/api/v1/settlements/participants/{flow['participant']}"


def prepare(flow):
    flow["manager"]._transport.raise_server_exceptions = True
    activate(flow)
    row = create(flow)
    row = decide(flow, row, "submit")
    row = decide(flow, row, "verify", "manager")
    world = flow["world"]
    with Session(world.engine) as session:
        version = session.get(CycleParticipant, UUID(flow["participant"])).evidence_version
    participant = {"id": flow["participant"], "evidence_version": version}
    for reviewer, relation in (("alice", "SELF"), ("manager", "MANAGER")):
        assignment = ok(create_assignment(world, participant, reviewer, relation), 201)
        feedback = ok(submit(world, assignment, reviewer), 201)
        participant["evidence_version"] = feedback["evidence_version"]
    return row


def advance(flow, monkeypatch, *, when=None):
    import app.modules.feedback.service as feedback
    import app.modules.progress.service as progress
    import app.modules.review_settlement.guards as guards
    import app.modules.review_settlement.queue as queue_module
    import app.modules.review_settlement.service as settlement
    import app.modules.review_settlement.tasks as task_module

    instant = when or datetime.fromisoformat(
        flow["cycle"]["workflow_schedule"]["verification_due_at"]
    ) + timedelta(seconds=1)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    for module in (feedback, progress, guards, settlement, queue_module, task_module):
        monkeypatch.setattr(module, "datetime", Clock)
    return instant


def publish(flow, outcome="SCORED", **extra):
    preview = ok(flow["manager"].get(path(flow)))
    data = command(
        expected_version=preview["version"],
        body="Published reasoning based on verified sources",
        expected_hash=preview["preview"]["hash"],
        outcome=outcome,
        **extra,
    )
    return flow["manager"].post(path(flow) + "/publish", json=data), data


def test_full_scored_review_questions_finalization_and_close(flow, monkeypatch):
    measurement = prepare(flow)
    first = ok(flow["manager"].get(path(flow)))
    assert first["preview"]["result"]["final_score"] == "31.00"
    assert first["publication"] is None
    assert publish(flow)[0].json()["error"]["code"] == "settlement_not_due"
    instant = advance(flow, monkeypatch)
    response, data = publish(flow)
    published = ok(response)
    assert published["status"] == "PUBLISHED"
    assert published["publication"]["result"]["final_score"] == "31.00"
    assert datetime.fromisoformat(published["response_due_at"]) >= instant + timedelta(hours=72)
    assert (
        ok(flow["manager"].post(path(flow) + "/publish", json=data))["publication"]["id"]
        == published["publication"]["id"]
    )
    question = command(
        expected_version=published["version"],
        publication_id=published["publication"]["id"],
        kind="QUESTION",
        body="Please explain this source's contribution",
    )
    row = ok(flow["owner"].post(path(flow) + "/discuss", json=question))
    assert row["pending_questions"] == 1
    pub = row["publication"]
    premature = command(
        expected_version=row["version"],
        publication_id=pub["id"],
        expected_hash=pub["content_hash"],
        body="HR process checks",
    )
    assert flow["hr"].post(path(flow) + "/finalize", json=premature).status_code == 409
    reply = command(
        expected_version=row["version"],
        publication_id=pub["id"],
        kind="REPLY",
        reply_to_id=row["discussions"][0]["id"],
        body="The verified source contributes ten percent",
    )
    row = ok(flow["manager"].post(path(flow) + "/discuss", json=reply))
    assert row["pending_questions"] == 0
    advance(
        flow,
        monkeypatch,
        when=datetime.fromisoformat(row["response_due_at"]) + timedelta(seconds=1),
    )
    data = command(
        expected_version=row["version"],
        publication_id=pub["id"],
        expected_hash=pub["content_hash"],
        body="Recorded responses; finalizing this version",
    )
    finalized = ok(flow["hr"].post(path(flow) + "/finalize", json=data))
    assert finalized["status"] == "FINALIZED" and finalized["finalized_at"]
    assert ok(flow["hr"].post(path(flow) + "/finalize", json=data))["status"] == "FINALIZED"
    with Session(flow["world"].engine) as session:
        verified = session.scalar(
            select(ProgressEvent).where(
                ProgressEvent.measurement_id == UUID(measurement["id"]),
                ProgressEvent.kind == "measurement.verify",
            )
        )
        verify_request = command(
            expected_version=measurement["version"] - 1,
            action="verify",
            client_request_id=str(verified.client_request_id),
            body="Verified source and business rule",
        )
    replay = flow["manager"].post(
        f"/api/v1/progress/measurements/{measurement['id']}/actions", json=verify_request
    )
    assert replay.status_code == 200, replay.text
    assert (
        flow["owner"]
        .post(
            f"/api/v1/progress/measurements/{measurement['id']}/actions",
            json=command(expected_version=measurement["version"], action="submit"),
        )
        .status_code
        == 409
    )
    cycle_path = f"/api/v1/settlements/cycles/{flow['cycle']['id']}"
    ready = ok(flow["hr"].get(cycle_path))
    assert ready["can_close"] and ready["scored"] == 1
    close = command(expected_version=ready["version"], body="All final versions checked")
    assert ok(flow["hr"].post(cycle_path + "/close", json=close))["status"] == "CLOSED"
    assert ok(flow["hr"].post(cycle_path + "/close", json=close))["status"] == "CLOSED"


def test_missing_data_is_not_zero_and_publication_is_immutable(flow, monkeypatch):
    activate(flow)
    advance(flow, monkeypatch)
    response, data = publish(flow, "INSUFFICIENT_DATA")
    row = ok(response)
    assert row["publication"]["result"] is None
    assert row["publication"]["outcome"] == "INSUFFICIENT_DATA"
    with Session(flow["world"].engine) as session, pytest.raises(IntegrityError):
        session.execute(text("UPDATE settlement_publications SET body='replacement'"))
        session.commit()
    assert (
        flow["manager"]
        .post(path(flow) + "/publish", json={**data, "body": "different"})
        .status_code
        == 409
    )


def test_read_only_preview_scope_and_hr_projection(flow):
    prepare(flow)
    world = flow["world"]
    for actor in ("owner", "manager", "hr"):
        response = flow[actor].get(path(flow))
        assert response.status_code == 200, response.text
        assert "reviewer_id" not in response.text and "Helpful" not in response.text
    assert ok(flow["hr"].get(path(flow)))["preview"] is None
    assert world.client("other").get(path(flow)).status_code == 404
    assert world.client("admin").get(path(flow)).status_code == 404
    with Session(world.engine) as session:
        assert session.scalar(select(func.count()).select_from(SettlementReview)) == 0
        assert session.scalar(select(func.count()).select_from(SettlementPublication)) == 0


def test_schema_matches_and_closure_waits_for_everyone(flow):
    with flow["world"].engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    ready = ok(flow["hr"].get(f"/api/v1/settlements/cycles/{flow['cycle']['id']}"))
    assert not ready["can_close"] and ready["issue_count"] == 1
