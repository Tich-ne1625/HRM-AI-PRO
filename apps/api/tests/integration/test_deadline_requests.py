from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import CycleParticipant, ReviewCycle, WorkDeadlineRequest, WorkItem
from app.modules.notifications.reminders import run_once

from .test_work_management import BASE, activate, command, create_work, ok
from .test_work_management import flow as flow


def setup(flow):
    activate(flow)
    return create_work(flow)


def request(flow, item, actor="owner", **changes):
    body = command(
        expected_version=item["version"],
        proposed_due_at=(datetime.fromisoformat(item["due_at"]) + timedelta(days=1)).isoformat(),
        reason="Waiting for customer confirmation",
    )
    body.update(changes)
    return flow[actor].post(f"{BASE}/items/{item['id']}/deadline-requests", json=body), body


def listing(flow, item, actor="owner"):
    return ok(flow[actor].get(f"{BASE}/items/{item['id']}/deadline-requests"))


def decision(flow, item, row, action="approve", actor="manager", **changes):
    body = command(
        expected_version=item["version"],
        request_id=row["id"],
        action=action,
        reason="Customer dependency reviewed",
    )
    body.update(changes)
    return flow[actor].post(f"{BASE}/items/{item['id']}/deadline-decisions", json=body), body


def pending(flow):
    original = setup(flow)
    response, body = request(flow, original)
    updated = ok(response)
    return original, updated, listing(flow, updated)["items"][0], body


def test_end_to_end_original_current_history_and_notifications(flow):
    original, item, row, body = pending(flow)
    assert item["due_at"] == original["due_at"]
    assert row["actions"] == ["withdraw"]
    assert listing(flow, item, "manager")["items"][0]["actions"] == ["approve", "reject"]
    assert not listing(flow, item)["can_request"]
    duplicate, _ = request(flow, item)
    assert (
        duplicate.status_code == 409
        and duplicate.json()["error"]["code"] == "deadline_request_pending"
    )
    tasks = ok(flow["manager"].get("/api/v1/notifications/tasks"))["items"]
    assert any(task["id"] == f"deadline:{row['id']}" and not task["waiting"] for task in tasks)
    approved = ok(decision(flow, item, row)[0])
    assert datetime.fromisoformat(approved["due_at"]) == datetime.fromisoformat(
        body["proposed_due_at"]
    )
    data = listing(flow, approved)
    assert data["original_due_at"] == original["due_at"]
    assert data["effective_due_at"] == approved["due_at"]
    assert data["items"][0]["status"] == "APPROVED" and data["can_request"]
    assert approved["status"] == original["status"] and approved["goal_id"] == original["goal_id"]
    notices = ok(flow["owner"].get("/api/v1/notifications"))["items"]
    assert any(n["title"] == "Đề nghị gia hạn đã được duyệt" for n in notices)
    tasks = ok(flow["manager"].get("/api/v1/notifications/tasks"))["items"]
    assert not any(task["id"] == f"deadline:{row['id']}" for task in tasks)


@pytest.mark.parametrize("action,actor", [("reject", "manager"), ("withdraw", "owner")])
def test_reject_or_withdraw_retains_deadline_and_allows_new_request(flow, action, actor):
    original, item, row, _ = pending(flow)
    result = ok(decision(flow, item, row, action, actor)[0])
    assert result["due_at"] == original["due_at"]
    assert listing(flow, result)["can_request"]
    ok(request(flow, result)[0])
    assert listing(flow, result)["total"] == 2


@pytest.mark.parametrize("actor", ["hr", "manager"])
def test_only_owner_can_request(flow, actor):
    item = setup(flow)
    assert request(flow, item, actor)[0].status_code in {403, 404}


@pytest.mark.parametrize("role", ["admin", "other", "bob", "hr"])
def test_private_scope_is_rechecked_for_read_write(flow, role):
    _, item, row, _ = pending(flow)
    client = flow["world"].client(role)
    assert client.get(f"{BASE}/items/{item['id']}/deadline-requests").status_code == 404
    response = client.post(
        f"{BASE}/items/{item['id']}/deadline-decisions",
        json=command(request_id=row["id"], action="approve", reason="Invalid"),
    )
    assert response.status_code in {403, 404}


def test_request_and_decision_replays_and_changed_payload_conflict(flow):
    original, item, row, body = pending(flow)
    url = f"{BASE}/items/{item['id']}/deadline-requests"
    assert flow["owner"].post(url, json=body).status_code == 200
    assert listing(flow, item)["total"] == 1
    assert flow["owner"].post(url, json={**body, "reason": "Changed"}).status_code == 409
    response, decision_body = decision(flow, item, row)
    approved = ok(response)
    url = f"{BASE}/items/{item['id']}/deadline-decisions"
    assert flow["manager"].post(url, json=decision_body).status_code == 200
    assert flow["manager"].post(url, json={**decision_body, "action": "reject"}).status_code == 409
    assert listing(flow, approved)["total"] == 1
    assert original["due_at"] != approved["due_at"]


@pytest.mark.parametrize("delta", [timedelta(0), timedelta(days=-3), timedelta(days=100)])
def test_deadline_must_extend_and_remain_inside_cycle(flow, delta):
    item = setup(flow)
    proposed = (datetime.fromisoformat(item["due_at"]) + delta).isoformat()
    assert request(flow, item, proposed_due_at=proposed)[0].status_code == 422


@pytest.mark.parametrize("change", ["submitted", "cancelled", "closed", "finalized", "cutoff"])
def test_request_becomes_non_actionable_and_cannot_change_due(flow, change, monkeypatch):
    original, item, row, _ = pending(flow)
    with Session(flow["world"].engine) as session, session.begin():
        if change == "closed":
            session.get(ReviewCycle, UUID(flow["cycle"]["id"])).status = "CLOSED"
        elif change == "finalized":
            session.get(CycleParticipant, UUID(flow["participant"])).finalized_at = datetime.now(
                UTC
            )
        elif change != "cutoff":
            session.get(WorkItem, UUID(item["id"])).status = change.upper()
    if change == "cutoff":
        import app.modules.work_management.deadlines as module

        cutoff = datetime.fromisoformat(flow["cycle"]["workflow_schedule"]["input_cutoff_at"])

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cutoff

        monkeypatch.setattr(module, "datetime", Clock)
    assert not listing(flow, item)["actionable"]
    assert decision(flow, item, row)[0].status_code == 409
    current = ok(flow["owner"].get(f"{BASE}/items/{item['id']}"))
    assert current["due_at"] == original["due_at"]


def test_stale_versions_self_approval_and_cross_work_request_rejected(flow):
    original, item, row, _ = pending(flow)
    assert decision(flow, original, row)[0].status_code == 409
    assert decision(flow, item, row, actor="owner")[0].status_code == 403
    assert decision(flow, item, row, "withdraw", "manager")[0].status_code == 403
    other = create_work(flow)
    assert decision(flow, other, row)[0].status_code == 404


def test_competing_requests_and_decisions_have_one_winner(flow):
    item = setup(flow)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: request(flow, item)[0], range(2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    item = ok(flow["owner"].get(f"{BASE}/items/{item['id']}"))
    row = listing(flow, item)["items"][0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(lambda action: decision(flow, item, row, action)[0], ["approve", "reject"])
        )
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert listing(flow, item)["total"] == 1


def test_signal_failure_rolls_back_due_decision_and_receipt(flow, monkeypatch):
    import app.modules.work_management.service as module

    original, item, row, _ = pending(flow)

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic signal failure")

    with monkeypatch.context() as patch:
        patch.setattr(module, "signal", fail)
        failed, body = decision(flow, item, row)
        assert failed.status_code == 500
    assert listing(flow, item)["items"][0]["status"] == "PENDING"
    assert ok(flow["owner"].get(f"{BASE}/items/{item['id']}"))["due_at"] == original["due_at"]
    with flow["world"].engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT count(*) FROM work_events WHERE kind='deadline_approve'")
            )
            == 0
        )
    ok(flow["manager"].post(f"{BASE}/items/{item['id']}/deadline-decisions", json=body))


def test_immutable_history_and_schema_parity(flow):
    _, item, row, _ = pending(flow)
    with flow["world"].engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    with flow["world"].engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text("UPDATE work_deadline_requests SET reason='tampered'"))
    ok(decision(flow, item, row)[0])
    with flow["world"].engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text("DELETE FROM work_deadline_requests"))
    with Session(flow["world"].engine) as session:
        assert session.scalar(select(WorkDeadlineRequest)).status == "APPROVED"


@pytest.mark.parametrize(
    "header,value", [("Origin", "https://evil.example"), ("X-CSRF-Token", "bad")]
)
def test_csrf_for_request_and_decision(flow, header, value):
    _, item, row, _ = pending(flow)
    flow["owner"].headers[header] = value
    assert request(flow, item)[0].status_code == 403
    flow["manager"].headers[header] = value
    assert decision(flow, item, row)[0].status_code == 403


def test_reminder_uses_approved_effective_deadline_without_touching_original(flow):
    original, item, row, _ = pending(flow)
    approved = ok(decision(flow, item, row)[0])
    due = datetime.fromisoformat(original["due_at"])
    with Session(flow["world"].engine) as session:
        assert run_once(session, now=due - timedelta(hours=1))["sent"] == 0
    assert listing(flow, approved)["original_due_at"] == original["due_at"]


def test_approval_revalidates_future_deadline_and_ui_hides_expired_approval(flow, monkeypatch):
    import app.modules.work_management.deadlines as module

    original, item, row, _ = pending(flow)
    after = datetime.fromisoformat(row["to_due_at"]) + timedelta(seconds=1)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return after

    monkeypatch.setattr(module, "datetime", Clock)
    assert listing(flow, item, "manager")["items"][0]["actions"] == ["reject"]
    assert decision(flow, item, row)[0].status_code == 422
    assert ok(flow["owner"].get(f"{BASE}/items/{item['id']}"))["due_at"] == original["due_at"]


def test_inactive_requester_prevents_manager_decision(flow):
    from app.models import User

    _, item, row, _ = pending(flow)
    with Session(flow["world"].engine) as session, session.begin():
        session.get(User, UUID(flow["world"].users["alice"])).is_active = False
    assert not listing(flow, item, "manager")["actionable"]
    assert decision(flow, item, row)[0].status_code == 403
    assert listing(flow, item, "manager")["items"][0]["status"] == "PENDING"


def test_request_signal_failure_leaves_no_request_and_can_replay(flow, monkeypatch):
    import app.modules.work_management.service as module

    original = setup(flow)

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic request signal failure")

    with monkeypatch.context() as patch:
        patch.setattr(module, "signal", fail)
        response, body = request(flow, original)
        assert response.status_code == 500
    assert listing(flow, original)["total"] == 0
    current = ok(flow["owner"].get(f"{BASE}/items/{original['id']}"))
    assert current["version"] == original["version"]
    assert current["due_at"] == original["due_at"]
    with flow["world"].engine.connect() as connection:
        assert (
            connection.scalar(
                text("SELECT count(*) FROM work_events WHERE kind='deadline_request'")
            )
            == 0
        )
    ok(flow["owner"].post(f"{BASE}/items/{original['id']}/deadline-requests", json=body))
    assert listing(flow, original)["total"] == 1


def test_phase15b_upgrade_preserves_all_previous_rows(auth_engine):
    import hashlib
    import json

    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command as migration
    from app.cli.legacy.seed_progress_demo import seed_progress_demo

    from .conftest import ALEMBIC_INI

    config = Config(str(ALEMBIC_INI))
    assert seed_progress_demo(auth_engine)
    migration.downgrade(config, "20261206_0014")
    tables = sorted(set(inspect(auth_engine).get_table_names()) - {"alembic_version"})
    columns = {
        table: [column["name"] for column in inspect(auth_engine).get_columns(table)]
        for table in tables
    }

    def fingerprint():
        with auth_engine.connect() as connection:
            rows = {
                table: sorted(
                    json.dumps(dict(row), sort_keys=True, default=str)
                    for row in connection.execute(
                        text(
                            "SELECT "
                            + ",".join('"' + column + '"' for column in columns[table])
                            + ' FROM "'
                            + str(table)
                            + '"'
                        )
                    ).mappings()
                )
                for table in tables
            }
        return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    before = fingerprint()
    migration.upgrade(config, "head")
    assert fingerprint() == before
    with auth_engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        assert connection.scalar(text("SELECT count(*) FROM work_deadline_requests")) == 0
    migration.downgrade(config, "20261206_0014")
    assert fingerprint() == before
    migration.upgrade(config, "head")
    assert fingerprint() == before


def test_downgrade_refuses_to_erase_deadline_history(flow):
    from alembic.config import Config

    from alembic import command as migration

    from .conftest import ALEMBIC_INI

    pending(flow)
    with pytest.raises(RuntimeError, match="Keep deadline history"):
        migration.downgrade(Config(str(ALEMBIC_INI)), "20261206_0014")
    with flow["world"].engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "20261229_0018"
        assert connection.scalar(text("SELECT count(*) FROM work_deadline_requests")) == 1
