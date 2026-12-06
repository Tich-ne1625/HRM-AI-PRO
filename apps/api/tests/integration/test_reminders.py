from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, CycleParticipant, Employee, Notification, ReviewCycle, User
from app.modules.notifications import reminders
from app.modules.organization.repository import ORGANIZATION_WRITE_LOCK
from app.modules.work_management.models import WorkItem

from .test_feedback_workflows import create_assignment, submit
from .test_settlement import advance, prepare, publish
from .test_work_management import activate, create_work, ok
from .test_work_management import flow as flow


def run(flow, now, **kwargs):
    with Session(flow["world"].engine) as session:
        return reminders.run_once(session, now=now, **kwargs)


def due_work(flow):
    activate(flow)
    item = create_work(flow)
    due = datetime.fromisoformat(item["due_at"])
    return item, due


def notices(flow):
    with Session(flow["world"].engine) as session:
        return list(
            session.scalars(select(Notification).where(Notification.kind.like("reminder.%")))
        )


def test_durable_reminders_without_reading_web_and_no_duplicate_after_read(flow):
    item, due = due_work(flow)
    now = due - timedelta(hours=1)
    assert run(flow, now)["sent"] == 1
    row = notices(flow)[0]
    assert str(row.recipient_id) == flow["world"].users["alice"]
    assert row.work_item_id == UUID(item["id"])
    inbox = ok(flow["owner"].get("/api/v1/notifications"))
    notice = next(n for n in inbox["items"] if n["title"].startswith("Nhắc hạn"))
    assert item["id"] in notice["href"]
    assert flow["owner"].post(f"/api/v1/notifications/{row.id}/read").status_code == 204
    assert run(flow, now + timedelta(minutes=1))["sent"] == 0
    assert run(flow, due + timedelta(seconds=1))["sent"] == 1
    with Session(flow["world"].engine) as session:
        current = session.get(WorkItem, UUID(item["id"]))
        assert current.status == "TODO" and current.version == 1
        assert (
            session.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "reminder.sent")
            )
            == 2
        )


@pytest.mark.parametrize(
    "change",
    [
        "inactive",
        "role",
        "closed",
        "finalized",
        "done",
        "cutoff",
        "manager_inactive",
        "manager_role",
        "unassigned",
        "cancelled",
        "legacy",
    ],
)
def test_no_delivery_when_authority_or_action_has_ended(flow, change):
    item, due = due_work(flow)
    now = due - timedelta(hours=1)
    with Session(flow["world"].engine) as session, session.begin():
        if change in {"inactive", "role"}:
            user = session.get(User, UUID(flow["world"].users["alice"]))
            if change == "inactive":
                user.is_active = False
            else:
                user.role = "HR"
        if change == "closed":
            session.get(ReviewCycle, UUID(flow["cycle"]["id"])).status = "CLOSED"
        if change == "legacy":
            cycle = session.get(ReviewCycle, UUID(flow["cycle"]["id"]))
            cycle.workflow_mode = "LEGACY"
            cycle.workflow_schedule = None
        if change in {"manager_inactive", "manager_role"}:
            manager = session.get(User, UUID(flow["world"].users["manager"]))
            if change == "manager_inactive":
                manager.is_active = False
            else:
                manager.role = "HR"
        if change == "unassigned":
            participant = session.get(CycleParticipant, UUID(flow["participant"]))
            session.get(Employee, participant.employee_id).manager_id = None
        if change == "finalized":
            session.get(CycleParticipant, UUID(flow["participant"])).finalized_at = datetime.now(
                UTC
            )
        if change == "done":
            session.get(WorkItem, UUID(item["id"])).status = "ACCEPTED"
        if change == "cancelled":
            session.get(WorkItem, UUID(item["id"])).status = "CANCELLED"
        if change == "cutoff":
            now = datetime.fromisoformat(
                flow["cycle"]["workflow_schedule"]["input_cutoff_at"]
            ) + timedelta(seconds=1)
    assert run(flow, now)["sent"] == 0


def test_pending_review_goes_only_to_current_manager(flow):
    item, due = due_work(flow)
    with Session(flow["world"].engine) as session, session.begin():
        session.get(WorkItem, UUID(item["id"])).status = "SUBMITTED"
    assert run(flow, due - timedelta(hours=1))["sent"] == 1
    assert str(notices(flow)[0].recipient_id) == flow["world"].users["manager"]


def test_two_workers_do_not_duplicate_or_deadlock(flow):
    _, due = due_work(flow)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(flow, due - timedelta(hours=1)), range(2)))
    assert sum(r["sent"] for r in results) == 1
    assert len(notices(flow)) == 1
    with Session(flow["world"].engine) as session, session.begin():
        session.execute(select(func.pg_advisory_xact_lock(ORGANIZATION_WRITE_LOCK)))
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(run, flow, due).result(timeout=5) == {"status": "busy", "sent": 0}


@pytest.mark.parametrize("failure", ["insert", "write_notifications", "signal"])
def test_failed_delivery_rolls_back_receipt_and_can_retry(flow, monkeypatch, failure):
    _, due = due_work(flow)

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic failure")

    with monkeypatch.context() as patch:
        patch.setattr(reminders, failure, fail)
        with pytest.raises(RuntimeError):
            run(flow, due)
    assert not notices(flow)
    with Session(flow["world"].engine) as session:
        assert (
            session.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "reminder.sent")
            )
            == 0
        )
    assert run(flow, due)["sent"] == 1


def test_batch_excludes_delivered_targets_before_limit_and_does_not_starve(flow):
    item, due = due_work(flow)
    with Session(flow["world"].engine) as session, session.begin():
        source = session.get(WorkItem, UUID(item["id"]))
        for _ in range(3):
            session.add(
                WorkItem(
                    plan_id=source.plan_id,
                    plan_revision=source.plan_revision,
                    goal_id=source.goal_id,
                    source_key=str(uuid4()),
                    reviewer_id=source.reviewer_id,
                    title="Fictional task",
                    acceptance="Verified result",
                    priority="NORMAL",
                    due_at=source.due_at,
                    status="TODO",
                )
            )
    for _ in range(4):
        assert run(flow, due, limit=1)["sent"] == 1
    assert run(flow, due, limit=1)["sent"] == 0
    assert len(notices(flow)) == 4


def test_feedback_stops_after_submission_and_hr_only_receives_coordination(flow):
    activate(flow)
    with Session(flow["world"].engine) as session:
        version = session.get(CycleParticipant, UUID(flow["participant"])).evidence_version
    assignment = ok(
        create_assignment(flow["world"], {"id": flow["participant"], "evidence_version": version}),
        201,
    )
    cutoff = datetime.fromisoformat(flow["cycle"]["workflow_schedule"]["input_cutoff_at"])
    assert run(flow, cutoff - timedelta(hours=1))["sent"] == 1
    assert notices(flow)[0].assignment_id == UUID(assignment["id"])
    ok(submit(flow["world"], assignment), 201)
    assert run(flow, cutoff - timedelta(minutes=30))["sent"] == 0
    verification = datetime.fromisoformat(flow["cycle"]["workflow_schedule"]["verification_due_at"])
    assert run(flow, verification + timedelta(seconds=1))["sent"] == 1
    inbox = ok(flow["hr"].get("/api/v1/notifications"))
    reminder = next(n for n in inbox["items"] if n["title"].startswith("Nhắc điều phối"))
    assert reminder["href"] == f"/review-cycles/{flow['cycle']['id']}"
    assert "alice" not in reminder["message"].lower()
    assert not any(
        n["title"].startswith("Nhắc điều phối")
        for n in ok(flow["world"].client("admin").get("/api/v1/notifications"))["items"]
    )


def test_current_publication_receipt_controls_response_reminder(flow, monkeypatch):
    prepare(flow)
    advance(flow, monkeypatch)
    published = ok(publish(flow)[0])
    due = datetime.fromisoformat(published["response_due_at"])
    # HR coordination is a separate daily notice; inspect the employee response specifically.
    run(flow, due - timedelta(hours=1))
    assert len([r for r in notices(flow) if r.kind == "reminder.response"]) == 1
    flow["owner"].post(
        f"/api/v1/settlements/participants/{flow['participant']}/discuss",
        json={
            "expected_version": published["version"],
            "client_request_id": str(uuid4()),
            "publication_id": published["publication"]["id"],
            "kind": "ACKNOWLEDGE",
            "body": "Read",
        },
    ).raise_for_status()
    run(flow, due - timedelta(minutes=30))
    assert len([r for r in notices(flow) if r.kind == "reminder.response"]) == 1


def test_support_switches_to_reviewer_and_filters_private_body(flow):
    from app.modules.progress.models import Checkin, CheckinAction

    activate(flow)
    due = datetime.now(UTC) + timedelta(hours=2)
    with Session(flow["world"].engine) as session, session.begin():
        meeting = Checkin(
            plan_id=UUID(flow["plan"]["id"]),
            title="Fictional check-in",
            scheduled_at=due,
            period_start=due.date(),
            period_end=due.date(),
            status="OPEN",
        )
        session.add(meeting)
        session.flush()
        action = CheckinAction(
            plan_id=meeting.plan_id,
            checkin_id=meeting.id,
            owner_id=UUID(flow["world"].users["manager"]),
            reviewer_id=UUID(flow["world"].users["alice"]),
            body="PRIVATE SUPPORT BODY",
            due_at=due,
            status="OPEN",
        )
        session.add(action)
        session.flush()
        action_id = action.id
    assert run(flow, due - timedelta(hours=1))["sent"] == 1
    assert str(notices(flow)[0].recipient_id) == flow["world"].users["manager"]
    with Session(flow["world"].engine) as session, session.begin():
        session.get(CheckinAction, action_id).status = "SUBMITTED"
    assert run(flow, due - timedelta(minutes=30))["sent"] == 1
    inbox = ok(flow["owner"].get("/api/v1/notifications"))
    assert any(n["title"].startswith("Nhắc hạn") for n in inbox["items"])
    assert "PRIVATE SUPPORT BODY" not in str(inbox)


def test_set_based_batch_query_budget(flow):
    from sqlalchemy import event

    item, due = due_work(flow)
    with Session(flow["world"].engine) as session, session.begin():
        source = session.get(WorkItem, UUID(item["id"]))
        for _ in range(99):
            session.add(
                WorkItem(
                    plan_id=source.plan_id,
                    plan_revision=source.plan_revision,
                    goal_id=source.goal_id,
                    source_key=str(uuid4()),
                    reviewer_id=source.reviewer_id,
                    title="Fictional batch task",
                    acceptance="Verified result",
                    priority="NORMAL",
                    due_at=source.due_at,
                    status="TODO",
                )
            )
    queries = []

    def track(*args):
        queries.append(args[2])

    engine = flow["world"].engine
    event.listen(engine, "before_cursor_execute", track)
    try:
        assert run(flow, due)["sent"] == 100
    finally:
        event.remove(engine, "before_cursor_execute", track)
    assert len(queries) <= 11, queries
    assert run(flow, due)["sent"] == 0


def test_next_utc_day_and_changed_deadline_have_independent_receipts(flow):
    item, due = due_work(flow)
    now = due - timedelta(hours=1)
    assert run(flow, now)["sent"] == 1
    assert run(flow, now)["sent"] == 0
    changed = due - timedelta(minutes=15)
    with Session(flow["world"].engine) as session, session.begin():
        session.get(WorkItem, UUID(item["id"])).due_at = changed
    assert run(flow, now)["sent"] == 1
    tomorrow = now + timedelta(days=1)
    assert run(flow, tomorrow)["sent"] == 1
    assert run(flow, tomorrow + timedelta(minutes=1))["sent"] == 0
