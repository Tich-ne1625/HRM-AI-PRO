from datetime import datetime, timedelta
from uuid import uuid4

from .test_settlement import advance, path, prepare, publish
from .test_work_management import activate, command, ok
from .test_work_management import flow as flow


def test_hr_queue_is_scoped_filtered_and_contains_only_coordination_metadata(flow, monkeypatch):
    prepare(flow)
    queue = f"/api/v1/settlements/cycles/{flow['cycle']['id']}/queue"
    initial = ok(flow["hr"].get(queue))
    assert initial["total"] == 1 and initial["items"][0]["status"] == "PREPARING"
    assert initial["items"][0]["can_assign_feedback"]
    assert ok(flow["hr"].get(queue + "?q=%25"))["total"] == 0
    assert ok(flow["hr"].get(queue + "?department=nonexistent"))["total"] == 0
    assert flow["manager"].get(queue).status_code == 403
    assert flow["owner"].get(queue).status_code == 403
    advance(flow, monkeypatch)
    published = ok(publish(flow)[0])
    row = ok(flow["hr"].get(queue + "?state=PUBLISHED"))
    assert row["total"] == 1 and not row["items"][0]["can_assign_feedback"]
    hr = flow["hr"].get(path(flow))
    assert "source_key" not in hr.text and "exact_numerator" not in hr.text
    assert "items" not in hr.json()["publication"]["result"]
    assert published["publication"]["evidence"]["progress"]["goals"][0]["sources"][0][
        "verification_event_id"
    ]


def test_acknowledgement_neither_resolves_question_nor_records_agreement(flow, monkeypatch):
    prepare(flow)
    advance(flow, monkeypatch)
    row = ok(publish(flow)[0])
    pub_id = row["publication"]["id"]
    data = command(
        expected_version=row["version"],
        publication_id=pub_id,
        kind="DISSENT",
        body="The result lacks the context I want recorded",
    )
    row = ok(flow["owner"].post(path(flow) + "/discuss", json=data))
    data = command(
        expected_version=row["version"],
        publication_id=pub_id,
        kind="ACKNOWLEDGE",
        body="Read this publication",
    )
    row = ok(flow["owner"].post(path(flow) + "/discuss", json=data))
    assert row["acknowledged"] and row["has_dissent"] and row["pending_questions"] == 1
    assert "acknowledge" not in row["actions"]
    response = flow["owner"].post(
        path(flow) + "/discuss",
        json={**data, "expected_version": row["version"], "client_request_id": str(uuid4())},
    )
    assert response.json()["error"]["code"] == "settlement_already_read"


def test_insufficient_data_finalizes_without_becoming_zero_in_dashboard(flow, monkeypatch):
    activate(flow)
    advance(flow, monkeypatch)
    row = ok(publish(flow, "INSUFFICIENT_DATA")[0])
    instant = datetime.fromisoformat(row["response_due_at"]) + timedelta(seconds=1)
    advance(flow, monkeypatch, when=instant)
    data = command(
        expected_version=row["version"],
        publication_id=row["publication"]["id"],
        expected_hash=row["publication"]["content_hash"],
        body="Not enough verified data; no score assigned",
    )
    row = ok(flow["hr"].post(path(flow) + "/finalize", json=data))
    assert row["publication"]["result"] is None
    metrics = ok(flow["hr"].get(f"/api/v1/dashboard?cycle_id={flow['cycle']['id']}"))["settlement"]
    assert metrics == {"finalized": 1, "scored": 0, "insufficient_data": 1, "average": None}
