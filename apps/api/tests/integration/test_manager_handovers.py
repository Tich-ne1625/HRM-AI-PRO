from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import (
    CycleParticipant,
    Employee,
    FeedbackAssignment,
    GoalAmendment,
    ManagerHandover,
    ReviewCycle,
    User,
    WorkDeadlineRequest,
    WorkPlan,
)

from .test_coaching import coaching as coaching
from .test_feedback_workflows import create_assignment
from .test_goal_amendments import pending, verified
from .test_progress import goals as progress_goals
from .test_work_management import BASE, activate, command, create_work, ok
from .test_work_management import flow as flow


def route(f):
    return f"/api/v1/employees/{f['world'].employees['alice']}/manager-handovers"


def preview(f, **changes):
    employee = ok(f["hr"].get(f"/api/v1/employees/{f['world'].employees['alice']}"))
    body = {
        "new_manager_id": f["world"].employees["other"],
        "expected_updated_at": employee["updated_at"],
        "reason": "Documented continuity of support responsibilities",
        **changes,
    }
    return body, f["hr"].post(route(f) + "/preview", json=body)


def handover(f, **changes):
    body, response = preview(f, **changes)
    impact = ok(response)
    request = {**body, "preview_hash": impact["preview_hash"], "client_request_id": str(uuid4())}
    return f["hr"].post(route(f), json=request), request


def test_hr_handover_transfers_management_and_feedback_without_changing_sources(flow):
    flow["hr"]._transport.raise_server_exceptions = True
    activate(flow)
    with Session(flow["world"].engine) as session:
        participant = session.get(CycleParticipant, UUID(flow["participant"]))
        version = participant.evidence_version
    ok(
        create_assignment(
            flow["world"],
            {"id": flow["participant"], "evidence_version": version},
            "manager",
            "MANAGER",
        ),
        201,
    )
    work = create_work(flow)
    verified(flow)
    before = progress_goals(flow)
    _, response = preview(flow)
    impact = ok(response)
    assert impact["counts"]["work"] == 1 and impact["counts"]["feedback"] == 1
    assert not impact["blockers"]
    receipt = ok(handover(flow)[0])
    path = f"{BASE}/plans/{flow['plan']['id']}"
    assert flow["manager"].get(path).status_code == 404
    new = flow["world"].client("other")
    assert ok(new.get(path))["is_manager"]
    assert ok(new.get(f"{BASE}/items/{work['id']}"))["version"] == work["version"] + 1
    after = progress_goals(flow)
    assert before["goals"] == after["goals"]
    with Session(flow["world"].engine) as session:
        assignments = session.scalars(
            select(FeedbackAssignment).where(FeedbackAssignment.relationship == "MANAGER")
        ).all()
        assert sorted(a.status.value for a in assignments) == ["CANCELLED", "OPEN"]
        assert next(a for a in assignments if a.status == "OPEN").reviewer_id == UUID(
            flow["world"].users["other"]
        )
    for actor in [flow["owner"], flow["manager"], new, flow["hr"]]:
        assert (
            ok(actor.get(f"/api/v1/employees/manager-handovers/{receipt['id']}"))["id"]
            == receipt["id"]
        )
    notices = ok(flow["manager"].get("/api/v1/notifications"))["items"]
    assert any(n["href"] == f"/manager-handovers/{receipt['id']}" for n in notices)
    assert "manifest" not in receipt


def test_pending_consents_are_superseded_without_applying_their_terms(flow):
    activate(flow)
    work = create_work(flow)
    pending(flow)
    deadline = ok(
        flow["owner"].post(
            f"{BASE}/items/{work['id']}/deadline-requests",
            json=command(
                expected_version=work["version"],
                proposed_due_at=(
                    datetime.fromisoformat(work["due_at"]) + timedelta(hours=1)
                ).isoformat(),
                reason="Waiting on partner",
            ),
        )
    )
    ok(handover(flow)[0])
    new = flow["world"].client("other")
    plan = ok(new.get(f"{BASE}/plans/{flow['plan']['id']}"))
    assert plan["goals"][0]["target"] == "100"
    assert ok(new.get(f"{BASE}/items/{work['id']}"))["due_at"] == work["due_at"]
    with Session(flow["world"].engine) as session:
        assert session.scalar(select(GoalAmendment)).status == "SUPERSEDED"
        request = session.scalar(select(WorkDeadlineRequest))
        assert request.status == "SUPERSEDED" and request.handover_id is not None
        assert request.resolved_by == UUID(flow["world"].users["hr"])
    assert ok(new.get(f"{BASE}/plans/{flow['plan']['id']}/goal-amendments"))["can_propose"]
    assert deadline


@pytest.mark.parametrize("actor", ["manager", "other", "alice", "admin", "bob"])
def test_only_hr_can_preview_or_confirm(flow, actor):
    activate(flow)
    body, response = preview(flow)
    impact = ok(response)
    client = flow["world"].client(actor)
    assert client.post(route(flow) + "/preview", json=body).status_code == 403
    assert (
        client.post(
            route(flow),
            json={
                **body,
                "preview_hash": impact["preview_hash"],
                "client_request_id": str(uuid4()),
            },
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "change", ["same", "self", "descendant", "inactive", "wrong_role", "unlinked"]
)
def test_invalid_receiver_cannot_change_organization(flow, change):
    activate(flow)
    target = flow["world"].employees["other"]
    if change in {"same", "self", "descendant"}:
        target = flow["world"].employees[
            {"same": "manager", "self": "alice", "descendant": "indirect"}[change]
        ]
    else:
        with Session(flow["world"].engine) as session, session.begin():
            receiver = session.get(Employee, UUID(target))
            if change == "inactive":
                receiver.employment_status = "INACTIVE"
            elif change == "wrong_role":
                session.get(User, receiver.user_id).role = "EMPLOYEE"
            else:
                receiver.user_id = None
    assert preview(flow, new_manager_id=target)[1].status_code == 409


def test_stale_measurement_preview_and_replay_are_safe(flow):
    activate(flow)
    body, response = preview(flow)
    impact = ok(response)
    request = {**body, "preview_hash": impact["preview_hash"], "client_request_id": str(uuid4())}
    verified(flow)
    assert flow["hr"].post(route(flow), json=request).status_code == 409
    result, request = handover(flow)
    receipt = ok(result)
    assert ok(flow["hr"].post(route(flow), json=request))["id"] == receipt["id"]
    assert flow["hr"].post(route(flow), json={**request, "reason": "different"}).status_code == 409
    assert ok(flow["hr"].get(route(flow)))["total"] == 1


@pytest.mark.parametrize("failure", ["audit", "signal"])
def test_failure_rolls_back_organization_pending_requests_and_receipt(flow, monkeypatch, failure):
    import app.modules.employees.handovers as module

    activate(flow)
    pending(flow)
    body, response = preview(flow)
    request = {
        **body,
        "preview_hash": ok(response)["preview_hash"],
        "client_request_id": str(uuid4()),
    }

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic handover failure")

    with monkeypatch.context() as patch:
        patch.setattr(
            module.AuditWriter if failure == "audit" else module,
            "record" if failure == "audit" else "signal",
            fail,
        )
        assert flow["hr"].post(route(flow), json=request).status_code == 500
    with Session(flow["world"].engine) as session:
        assert session.get(Employee, UUID(flow["world"].employees["alice"])).manager_id == UUID(
            flow["world"].employees["manager"]
        )
        assert session.scalar(select(GoalAmendment)).status == "PENDING"
        assert session.scalar(select(func.count()).select_from(ManagerHandover)) == 0
    ok(flow["hr"].post(route(flow), json=request))


def test_concurrent_handover_has_one_winner_and_immutable_schema(flow):
    activate(flow)
    body, response = preview(flow)
    impact = ok(response)

    def send(_):
        return (
            flow["world"]
            .client("hr")
            .post(
                route(flow),
                json={
                    **body,
                    "preview_hash": impact["preview_hash"],
                    "client_request_id": str(uuid4()),
                },
            )
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(r.status_code for r in pool.map(send, range(2))) == [200, 409]
    with flow["world"].engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    with flow["world"].engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text("UPDATE manager_handovers SET reason='tampered'"))


@pytest.mark.parametrize(
    "header,value", [("Origin", "https://evil.example"), ("X-CSRF-Token", "bad")]
)
def test_csrf_on_preview_and_confirm(flow, header, value):
    activate(flow)
    body, response = preview(flow)
    impact = ok(response)
    flow["hr"].headers[header] = value
    assert flow["hr"].post(route(flow) + "/preview", json=body).status_code == 403
    assert (
        flow["hr"]
        .post(
            route(flow),
            json={
                **body,
                "preview_hash": impact["preview_hash"],
                "client_request_id": str(uuid4()),
            },
        )
        .status_code
        == 403
    )


def assign_manager(f):
    with Session(f["world"].engine) as session:
        version = session.get(CycleParticipant, UUID(f["participant"])).evidence_version
    return ok(
        create_assignment(
            f["world"], {"id": f["participant"], "evidence_version": version}, "manager", "MANAGER"
        ),
        201,
    )


@pytest.mark.parametrize("blocker", ["deadline", "cutoff", "duplicate"])
def test_feedback_blockers_do_not_relabel_or_extend_assignments(flow, blocker):
    activate(flow)
    assignment = assign_manager(flow)
    if blocker == "duplicate":
        ok(
            create_assignment(
                flow["world"],
                {"id": flow["participant"], "evidence_version": assignment["evidence_version"]},
                "other",
                "PEER",
            ),
            201,
        )
    else:
        with Session(flow["world"].engine) as session, session.begin():
            if blocker == "deadline":
                session.get(FeedbackAssignment, UUID(assignment["id"])).due_at = datetime.now(
                    UTC
                ) - timedelta(hours=1)
            else:
                cycle = session.get(ReviewCycle, UUID(flow["cycle"]["id"]))
                cycle.workflow_schedule = {
                    **cycle.workflow_schedule,
                    "input_cutoff_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                }
    data, response = preview(flow)
    impact = ok(response)
    assert impact["blockers"]
    assert (
        flow["hr"]
        .post(
            route(flow),
            json={
                **data,
                "preview_hash": impact["preview_hash"],
                "client_request_id": str(uuid4()),
            },
        )
        .status_code
        == 409
    )
    with Session(flow["world"].engine) as session:
        assert session.get(FeedbackAssignment, UUID(assignment["id"])).status == "OPEN"


def checkin(f):
    row = ok(
        f["manager"].post(
            f"/api/v1/progress/plans/{f['plan']['id']}/checkins",
            json=command(
                expected_version=f["plan"]["version"],
                title="Weekly support",
                scheduled_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                period_start=f["cycle"]["start_date"],
                period_end=datetime.now(UTC).date().isoformat(),
            ),
        )
    )
    return row


def test_private_coaching_and_preparation_do_not_transfer(coaching):
    from .test_coaching import thread

    f = coaching
    old_thread = thread(f, actor="manager")
    employee_thread = thread(f)
    meeting = checkin(f)
    preparation = ok(
        f["manager"].post(
            f"/api/v1/checkins/{meeting['id']}/preparation",
            json=command(body="PRIVATE_MANAGER_PREPARATION", shared=False),
        )
    )
    assert preparation
    receipt = ok(handover(f)[0])
    new = f["world"].client("other")
    assert new.get(f"/api/v1/coaching/threads/{old_thread['id']}").status_code == 404
    assert f["manager"].get(f"/api/v1/coaching/threads/{old_thread['id']}").status_code == 404
    assert f["owner"].get(f"/api/v1/coaching/threads/{employee_thread['id']}").status_code == 200
    meeting_data = ok(new.get(f"/api/v1/checkins/{meeting['id']}"))
    assert "PRIVATE_MANAGER_PREPARATION" not in str(meeting_data)
    assert "PRIVATE_MANAGER_PREPARATION" not in str(receipt)
    assert f["provider"].calls == []


def test_support_owner_and_reviewer_follow_the_receiving_manager(flow):
    from app.models import CheckinAction

    activate(flow)
    meeting = checkin(flow)
    path = f"/api/v1/checkins/{meeting['id']}/actions"
    for action in ["open", "publish"]:
        meeting = ok(
            flow["manager"].post(
                path,
                json=command(
                    expected_version=meeting["version"],
                    publication=meeting["publication"],
                    action=action,
                    body="Shared support commitments",
                ),
            )
        )
    actions = []
    for owner in ["manager", "alice"]:
        action = ok(
            flow["manager"].post(
                f"/api/v1/checkins/{meeting['id']}/follow-ups",
                json=command(
                    expected_version=meeting["version"],
                    body="Obtain QA evidence",
                    owner_id=flow["world"].users[owner],
                    due_at=(datetime.now(UTC) + timedelta(days=1)).isoformat(),
                ),
            )
        )
        actions.append(action)
        meeting = ok(flow["manager"].get(f"/api/v1/checkins/{meeting['id']}"))
    ok(handover(flow)[0])
    with Session(flow["world"].engine) as session:
        for row in session.scalars(select(CheckinAction)):
            assert {str(row.owner_id), str(row.reviewer_id)} == {
                flow["world"].users["other"],
                flow["world"].users["alice"],
            }
    # A valid handover is not a reusable permission to rewrite shared history.
    for statement in (
        "UPDATE checkin_actions SET body='rewritten', version=version+1",
        "UPDATE checkin_actions SET owner_id=reviewer_id, reviewer_id=owner_id, version=version+1",
    ):
        with flow["world"].engine.begin() as connection, pytest.raises(IntegrityError):
            connection.execute(text(statement))


def test_inactive_outgoing_manager_can_be_replaced_without_rewriting_finalized_rows(flow):
    from app.models import WorkItem

    activate(flow)
    work = create_work(flow)
    with Session(flow["world"].engine) as session, session.begin():
        session.get(User, UUID(flow["world"].users["manager"])).is_active = False
        session.get(CycleParticipant, UUID(flow["participant"])).finalized_at = datetime.now(UTC)
        before_plan = session.get(WorkPlan, UUID(flow["plan"]["id"])).version
    ok(handover(flow)[0])
    with Session(flow["world"].engine) as session:
        assert session.get(WorkItem, UUID(work["id"])).reviewer_id == UUID(
            flow["world"].users["manager"]
        )
        assert session.get(WorkPlan, UUID(flow["plan"]["id"])).version == before_plan
    new = flow["world"].client("other")
    assert new.get(f"{BASE}/plans/{flow['plan']['id']}").status_code == 200
    assert (
        new.post(
            f"{BASE}/items/{work['id']}/actions",
            json=command(
                expected_version=work["version"],
                action="comment",
                body="Cannot modify finalized work",
            ),
        ).status_code
        == 409
    )


def test_receipt_is_not_a_permission_for_unrelated_users(flow):
    activate(flow)
    receipt = ok(handover(flow)[0])
    for actor in ["bob", "admin"]:
        assert flow["world"].client(actor).get(
            f"/api/v1/employees/manager-handovers/{receipt['id']}"
        ).status_code in {403, 404}


@pytest.mark.parametrize("change", ["demoted", "inactive_employee"])
def test_manager_history_requires_current_operational_role(flow, change):
    activate(flow)
    receipt = ok(handover(flow)[0])
    with Session(flow["world"].engine) as session, session.begin():
        if change == "demoted":
            session.get(User, UUID(flow["world"].users["other"])).role = "EMPLOYEE"
        else:
            session.get(
                Employee, UUID(flow["world"].employees["other"])
            ).employment_status = "INACTIVE"
    current = flow["world"].client("other")
    assert current.get(route(flow)).status_code == 404
    # A personal receipt remains readable, but grants no organization-history scope.
    assert current.get(f"/api/v1/employees/manager-handovers/{receipt['id']}").status_code == 200


def test_empty_migration_roundtrip_preserves_old_rows_and_guard_keeps_handover(flow):
    from alembic.config import Config

    from alembic import command as migration

    from .conftest import ALEMBIC_INI

    activate(flow)
    before = progress_goals(flow)
    config = Config(str(ALEMBIC_INI))
    migration.downgrade(config, "20261209_0016")
    migration.upgrade(config, "head")
    assert progress_goals(flow) == before
    ok(handover(flow)[0])
    with pytest.raises(RuntimeError, match="Keep manager handover history"):
        migration.downgrade(config, "20261209_0016")


def test_receiving_manager_can_read_previous_handover_receipts(flow):
    activate(flow)
    first = ok(handover(flow)[0])
    with Session(flow["world"].engine) as session, session.begin():
        third = session.get(Employee, UUID(flow["world"].employees["indirect"]))
        third.manager_id = None
        session.get(User, third.user_id).role = "MANAGER"
    ok(handover(flow, new_manager_id=flow["world"].employees["indirect"])[0])
    current = flow["world"].client("indirect")
    assert ok(current.get(route(flow)))["total"] == 2
    assert current.get(f"/api/v1/employees/manager-handovers/{first['id']}").status_code == 200


def test_submitted_manager_feedback_keeps_original_author_and_is_not_duplicated(flow):
    from .test_feedback_workflows import submit

    activate(flow)
    assignment = assign_manager(flow)
    ok(submit(flow["world"], assignment, "manager"), 201)
    receipt = ok(handover(flow)[0])
    assert receipt["counts"]["feedback"] == 0
    with Session(flow["world"].engine) as session:
        rows = session.scalars(
            select(FeedbackAssignment).where(FeedbackAssignment.relationship == "MANAGER")
        ).all()
        assert len(rows) == 1 and rows[0].status == "SUBMITTED"
        assert str(rows[0].reviewer_id) == flow["world"].users["manager"]


def test_receiving_manager_can_accept_work_already_submitted_to_previous_manager(flow):
    from .test_work_management import act

    activate(flow)
    work = create_work(flow)
    work = act(flow, work, "start")
    work = act(flow, work, "submit", body="QA evidence attached")
    ok(handover(flow)[0])
    flow["other"] = flow["world"].client("other")
    current = ok(flow["other"].get(f"{BASE}/items/{work['id']}"))
    assert "accept" in current["actions"]
    assert (
        act(flow, current, "accept", "other", body="Reviewed handover and verified QA")["status"]
        == "ACCEPTED"
    )
