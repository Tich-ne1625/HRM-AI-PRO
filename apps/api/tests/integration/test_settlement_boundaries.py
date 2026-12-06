from datetime import datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.notifications.models import Notification
from app.modules.review_settlement.models import SettlementCommand, SettlementPublication
from app.modules.settings.models import SystemConfig

from .test_settlement import advance, path, prepare, publish
from .test_work_management import BASE, command, ok, plan_action
from .test_work_management import flow as flow


def test_continuous_lower_goal_requires_finite_cap_before_activation(flow):
    definition = ok(
        flow["hr"].post(
            "/api/v1/kpis",
            json={
                "code": "LOWER-CAP",
                "name": "Resolution time",
                "description": "Elapsed hours per accepted case",
                "unit": "hours",
                "direction": "LOWER_IS_BETTER",
            },
        ),
        201,
    )
    goal = {**flow["draft"]["goals"][0], "definition_id": definition["id"]}
    flow["plan"] = ok(
        flow["manager"].post(
            f"{BASE}/participants/{flow['participant']}/plan",
            json=command(
                expected_version=flow["plan"]["version"],
                objective="Handle cases promptly",
                goals=[goal],
            ),
        )
    )
    with Session(flow["world"].engine) as session, session.begin():
        config = session.scalars(select(SystemConfig)).one()
        config.scoring_policy = {**config.scoring_policy, "kpi_cap": None}
    plan_action(flow, "submit")
    plan_action(flow, "approve")
    plan_action(flow, "acknowledge", "owner")
    response = flow["hr"].post(
        f"/api/v1/review-cycles/{flow['cycle']['id']}/activate", json={"expected_version": 2}
    )
    assert response.status_code == 409
    assert "finite_cap_required" in response.text


def test_failure_while_inserting_notification_rolls_back_every_settlement_write(flow, monkeypatch):
    prepare(flow)
    advance(flow, monkeypatch)
    engine = flow["world"].engine

    def fail_notification(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().startswith("INSERT INTO notifications"):
            raise RuntimeError("Injected failure during notification insert")

    event.listen(engine, "before_cursor_execute", fail_notification)
    try:
        with pytest.raises(RuntimeError, match="Injected"):
            publish(flow)
    finally:
        event.remove(engine, "before_cursor_execute", fail_notification)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(SettlementPublication)) == 0
        assert session.scalar(select(func.count()).select_from(SettlementCommand)) == 0
        assert not session.scalar(
            select(AuditLog.id).where(AuditLog.action == "settlement.published")
        )
        assert not session.scalar(
            select(Notification.id).where(Notification.kind == "settlement.published")
        )


def test_optional_open_feedback_requires_explicit_hr_count_acknowledgement(flow, monkeypatch):
    from app.modules.review_cycles.models import CycleParticipant

    from .test_feedback_workflows import create_assignment

    prepare(flow)
    with Session(flow["world"].engine) as session:
        version = session.get(CycleParticipant, UUID(flow["participant"])).evidence_version
    ok(
        create_assignment(
            flow["world"],
            {"id": flow["participant"], "evidence_version": version},
            "bob",
            "PEER",
            required=False,
        ),
        201,
    )
    advance(flow, monkeypatch)
    row = ok(publish(flow)[0])
    advance(
        flow,
        monkeypatch,
        when=datetime.fromisoformat(row["response_due_at"]) + timedelta(seconds=1),
    )
    data = command(
        expected_version=row["version"],
        publication_id=row["publication"]["id"],
        expected_hash=row["publication"]["content_hash"],
        body="Confirm process and open optional feedback",
    )
    rejected = flow["hr"].post(path(flow) + "/finalize", json=data)
    assert rejected.json()["error"]["code"] == "optional_feedback_acknowledgement_required"
    data["acknowledge_open_optional_count"] = 1
    assert ok(flow["hr"].post(path(flow) + "/finalize", json=data))["status"] == "FINALIZED"
