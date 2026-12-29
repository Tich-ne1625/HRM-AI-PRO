from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.modules.ai.provider import ProviderError
from app.modules.coaching.models import (
    CoachingHandoff,
    CoachingTurn,
)
from app.modules.coaching.provider import CoachingResult
from app.modules.coaching.schemas import CoachingOutput
from app.modules.notifications.models import Notification
from app.modules.work_management.models import WorkItem

from .test_work_management import BASE, act, activate, command, create_work, ok
from .test_work_management import flow as flow

C = "/api/v1/coaching"


class FakeProvider:
    def __init__(self):
        self.calls = []
        self.error = None
        self.hook = None

    def generate(self, payload):
        self.calls.append(payload)
        if self.hook:
            self.hook()
        if self.error:
            raise ProviderError(self.error)
        return CoachingResult(
            CoachingOutput.model_validate(
                {
                    "answer": "Review the agreed acceptance criteria before submitting evidence.",
                    "observations": [
                        {
                            "text": "Only verified sources contribute to actual.",
                            "source_ids": [payload["context"]["sources"][0]["id"]],
                        }
                    ],
                    "hypotheses": [],
                    "clarifying_questions": ["What support is needed?"],
                    "suggestions": [{"kind": "CREATE_WORK", "text": "Prepare a QA checklist."}],
                    "limitations": ["This is advisory and is not a performance score."],
                }
            ),
            "fake-offline",
        )


@pytest.fixture
def coaching(flow):
    activate(flow)
    app = flow["world"].app
    app.state.settings = app.state.settings.model_copy(
        update={
            "gemini_enabled": True,
            "gemini_model": "offline-test-model",
        }
    )
    provider = FakeProvider()
    app.state.coaching_provider = provider
    flow["provider"] = provider
    return flow


def thread(f, actor="owner", kind="PLAN", identifier=None):
    identifier = identifier or f["plan"]["id"]
    available = ok(
        f[actor].get(f"{C}/availability", params={"anchor_kind": kind, "anchor_id": identifier})
    )
    return ok(
        f[actor].post(
            f"{C}/threads",
            json=command(
                expected_version=available["anchor_version"],
                anchor_kind=kind,
                anchor_id=identifier,
            ),
        )
    )


def ask(f, row, actor="owner", **overrides):
    return f[actor].post(
        f"{C}/threads/{row['id']}/turns",
        json=command(
            expected_version=row["version"],
            question="How should I proceed?",
            **overrides,
        ),
    )


def test_scoped_coaching_replay_sources_and_no_automatic_writes(coaching):
    f = coaching
    row = thread(f)
    data = command(expected_version=row["version"], question="How should I proceed?")
    result = ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data))
    turn = result["turn"]
    assert turn["status"] == "SUCCEEDED" and turn["freshness"] == "CURRENT"
    assert ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data)) == result
    assert len(f["provider"].calls) == 1
    detail = ok(f["owner"].get(f"{C}/turns/{turn['id']}/sources"))
    assert detail["sources"]["total"] > 0
    payload = f["provider"].calls[0]
    assert "href" not in str(payload) and f["plan"]["id"] not in str(payload)
    assert payload["context"]["time_phased_expectations"] is False
    goal = next(s["data"] for s in payload["context"]["sources"] if s["kind"] == "goal")
    assert goal["actual"] is None and goal["data_status"] == "NO_DATA"
    assert goal["direction"] == "HIGHER_IS_BETTER" and goal["baseline"] == "0"
    assert goal["acceptance"] == "QA accepted"
    assert goal["source_rule"] == "Distinct verified case IDs"
    for actor in ["manager", "hr"]:
        assert f[actor].get(f"{C}/threads/{row['id']}").status_code == 404
        assert f[actor].get(f"{C}/turns/{turn['id']}/sources").status_code == 404
    with Session(f["world"].engine) as s:
        assert s.scalar(select(func.count()).select_from(WorkItem)) == 0


@pytest.mark.parametrize("actor", ["admin", "other", "bob", "hr"])
def test_personal_anchor_permission(coaching, actor):
    f = coaching
    assert f["world"].client(actor).get(
        f"{C}/availability",
        params={
            "anchor_kind": "PLAN",
            "anchor_id": f["plan"]["id"],
        },
    ).status_code in {403, 404}
    assert not f["provider"].calls


def test_hr_only_coordination_metadata(coaching):
    f = coaching
    create_work(f)
    row = thread(f, "hr", "CYCLE", f["cycle"]["id"])
    result = ok(ask(f, row, "hr"))
    payload = str(f["provider"].calls[0])
    assert (
        "Resolve support case" not in payload
        and "actual" not in payload
        and "acceptance" not in payload
    )
    assert [s["kind"] for s in f["provider"].calls[0]["context"]["sources"]] == ["coordination"]
    assert f["provider"].calls[0]["context"]["sources"][0]["data"]["overdue_checkins"] == 0
    assert ok(f["hr"].get(f"{C}/threads/{row['id']}"))["can_handoff"] is False
    assert (
        f["hr"]
        .post(
            f"{C}/turns/{result['turn']['id']}/handoffs/preview",
            json=command(
                expected_version=result["version"],
                kind="SHARE_EXCERPT",
                block_ids=["answer"],
                target_id=str(uuid4()),
                target_version=1,
            ),
        )
        .status_code
        == 403
    )


@pytest.mark.parametrize(
    "error", ["provider_timeout", "provider_quota", "provider_invalid_output", "raw secret"]
)
def test_failures_persist_safe_code_and_replay_without_provider(coaching, error):
    f = coaching
    row = thread(f)
    f["provider"].error = error
    data = command(expected_version=row["version"], question="How should I proceed?")
    result = ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data))
    assert result["turn"]["status"] == "FAILED" and result["turn"]["output"] is None
    assert "raw secret" not in str(result)
    assert ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data)) == result
    assert len(f["provider"].calls) == 1


def test_running_replay_and_stale_context_after_business_update(coaching):
    f = coaching
    work = create_work(f)
    row = thread(f, kind="WORK", identifier=work["id"])

    def hook():
        # The provider is called with no DB connection held by the coaching service.
        assert f["world"].app.state.engine.pool.checkedout() == 0
        act(f, work, "start")

    f["provider"].hook = hook
    result = ok(ask(f, row))
    assert result["turn"]["freshness"] == "STALE"
    preview = f["owner"].post(
        f"{C}/turns/{result['turn']['id']}/handoffs/preview",
        json=command(
            expected_version=result["version"],
            kind="SHARE_EXCERPT",
            block_ids=["answer"],
            target_id=work["id"],
            target_version=work["version"],
        ),
    )
    assert preview.status_code == 409


@pytest.mark.parametrize("actor,expected_status", [("owner", "PROPOSED"), ("manager", "TODO")])
def test_confirm_create_work_atomic_and_idempotent(coaching, actor, expected_status):
    f = coaching
    client = f[actor]
    checkin = meeting(f)
    prep_path = f"/api/v1/checkins/{checkin['id']}/preparation"
    ok(f["manager"].post(prep_path, json=command(body="Shared preparation", shared=True)))
    row = thread(f, actor)
    result = ok(ask(f, row, actor))
    work_data = command(
        expected_version=f["plan"]["version"],
        title="QA checklist",
        acceptance="Documented checklist reviewed",
        source_key=str(uuid4()),
        goal_id=f["plan"]["goals"][0]["id"],
        priority="NORMAL",
        due_at=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
    )
    data = command(
        expected_version=result["version"],
        kind="CREATE_WORK",
        block_ids=["suggestion:0"],
        target_version=f["plan"]["version"],
        work=work_data,
    )
    preview = ok(client.post(f"{C}/turns/{result['turn']['id']}/handoffs/preview", json=data))
    assert preview["preview"]["result_status"] == expected_status
    with Session(f["world"].engine) as s:
        assert s.scalar(select(func.count()).select_from(WorkItem)) == 0
    confirm = {"client_request_id": str(uuid4()), "content_hash": preview["content_hash"]}
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda _: client.post(f"{C}/handoffs/{preview['id']}/confirm", json=confirm),
                range(2),
            )
        )
    receipt = ok(responses[0])
    assert ok(responses[1]) == receipt
    assert receipt["result"]["status"] == expected_status
    assert ok(client.post(f"{C}/handoffs/{preview['id']}/confirm", json=confirm)) == receipt
    with Session(f["world"].engine) as s:
        assert s.scalar(select(func.count()).select_from(WorkItem)) == 1
        assert s.scalar(select(func.count()).select_from(CoachingHandoff)) == 1

    ok(f["manager"].post(prep_path, json=command(body="Withdrawn preparation", shared=False)))
    replay = ok(client.post(f"{C}/handoffs/{preview['id']}/confirm", json=confirm))
    assert replay["result"] == receipt["result"] and replay["preview"] is None


def test_get_is_readonly_disabled_provider_still_allows_history(coaching):
    f = coaching
    row = thread(f)
    result = ok(ask(f, row))
    app = f["world"].app
    app.state.settings = app.state.settings.model_copy(
        update={"gemini_enabled": False, "ai_mode": "off"}
    )
    with Session(f["world"].engine) as s:
        before = s.scalar(select(func.count()).select_from(CoachingTurn))
    for _ in range(2):
        assert ok(f["owner"].get(f"{C}/threads/{row['id']}"))["configured"] is False
        ok(f["owner"].get(f"{C}/turns/{result['turn']['id']}"))
    with Session(f["world"].engine) as s:
        assert s.scalar(select(func.count()).select_from(CoachingTurn)) == before
    assert len(f["provider"].calls) == 1


def test_persisted_rate_limit_and_wrong_intent(coaching):
    f = coaching
    row = thread(f)
    data = command(expected_version=row["version"], question="How should I proceed?")
    result = ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data))
    assert (
        f["owner"]
        .post(f"{C}/threads/{row['id']}/turns", json={**data, "question": "Different"})
        .status_code
        == 409
    )
    assert ask(f, {**row, "version": result["version"]}).status_code == 429
    assert len(f["provider"].calls) == 1


def test_context_evidence_is_immutable(coaching):
    from sqlalchemy.exc import IntegrityError

    f = coaching
    row = thread(f)
    result = ok(ask(f, row))
    for sql, identifier in [
        ("UPDATE coaching_threads SET audience='MANAGER_PRIVATE' WHERE id=:id", row["id"]),
        ("UPDATE coaching_contexts SET content_hash='bad' WHERE id=:id", result["turn"]["id"]),
        ("UPDATE coaching_turns SET question='changed' WHERE id=:id", result["turn"]["id"]),
    ]:
        with Session(f["world"].engine) as s, pytest.raises(IntegrityError):
            s.execute(text(sql), {"id": UUID(identifier)})
            s.commit()


def meeting(f):
    return ok(
        f["manager"].post(
            f"/api/v1/progress/plans/{f['plan']['id']}/checkins",
            json=command(
                expected_version=f["plan"]["version"],
                title="Weekly support review",
                scheduled_at=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                period_start=f["cycle"]["start_date"],
                period_end=datetime.now(UTC).date().isoformat(),
            ),
        )
    )


def test_private_preparation_excluded_and_withdrawal_never_revives_old_advice(coaching):
    f = coaching
    checkin = meeting(f)
    path = f"/api/v1/checkins/{checkin['id']}/preparation"
    ok(f["owner"].post(path, json=command(body="PRIVATE SECRET", shared=False)))
    row = thread(f, "manager", "CHECKIN", checkin["id"])
    result = ok(ask(f, row, "manager"))
    assert "PRIVATE SECRET" not in str(f["provider"].calls[0])
    ok(f["owner"].post(path, json=command(body="SHARED TEXT", shared=True)))
    # A new thread avoids the per-thread version changing during setup.
    private = thread(f, kind="CHECKIN", identifier=checkin["id"])
    answer = ok(ask(f, private))["turn"]
    assert "SHARED TEXT" in str(f["provider"].calls[-1])
    ok(f["owner"].post(path, json=command(expected_version=2, body="WITHDRAWN", shared=False)))
    hidden = ok(f["owner"].get(f"{C}/turns/{answer['id']}"))
    assert hidden["freshness"] == "RESTRICTED" and hidden["output"] is None
    assert hidden["sources"]["items"] == []
    ok(f["owner"].post(path, json=command(expected_version=3, body="NEW SHARED", shared=True)))
    assert ok(f["owner"].get(f"{C}/turns/{answer['id']}"))["freshness"] == "RESTRICTED"
    assert result["turn"]["status"] == "SUCCEEDED"


def test_prepare_handoff_appends_private_body_and_uses_preparation_version(coaching):
    from sqlalchemy import event

    f = coaching
    checkin = meeting(f)
    meeting(f)
    path = f"/api/v1/checkins/{checkin['id']}"
    ok(
        f["owner"].post(
            f"{path}/preparation", json=command(body="Keep my private draft", shared=False)
        )
    )
    row = thread(f, kind="CHECKIN", identifier=checkin["id"])
    result = ok(ask(f, row))
    queries = []

    def capture(_connection, _cursor, statement, _parameters, _context, _many):
        if "FROM checkin_preparations" in statement:
            queries.append(statement)

    event.listen(f["world"].engine, "before_cursor_execute", capture)
    try:
        destinations = ok(
            f["owner"].get(f"{C}/threads/{row['id']}/destinations?kind=PREPARE_CHECKIN")
        )
    finally:
        event.remove(f["world"].engine, "before_cursor_execute", capture)
    assert len(queries) == 1 and len(destinations["items"]) == 2
    assert destinations["items"][0]["preparation_version"] == 1
    preview = ok(
        f["owner"].post(
            f"{C}/turns/{result['turn']['id']}/handoffs/preview",
            json=command(
                expected_version=result["version"],
                kind="PREPARE_CHECKIN",
                block_ids=["answer"],
                target_id=checkin["id"],
                target_version=1,
            ),
        )
    )
    assert "Keep my private draft" in preview["preview"]["body"]
    assert preview["preview"]["recipient_ids"] == [] and preview["preview"]["shared"] is False
    ok(
        f["owner"].post(
            f"{C}/handoffs/{preview['id']}/confirm",
            json={
                "client_request_id": str(uuid4()),
                "content_hash": preview["content_hash"],
            },
        )
    )
    detail = ok(f["owner"].get(path))
    assert "Keep my private draft" in detail["preparations"][0]["body"]
    assert detail["preparations"][0]["shared"] is False
    assert ok(f["manager"].get(path))["preparations"] == []


def test_share_excerpt_not_whole_thread_and_notifies_other_party(coaching):
    f = coaching
    work = create_work(f)
    row = thread(f, kind="WORK", identifier=work["id"])
    result = ok(ask(f, row))
    preview = ok(
        f["owner"].post(
            f"{C}/turns/{result['turn']['id']}/handoffs/preview",
            json=command(
                expected_version=result["version"],
                kind="SHARE_EXCERPT",
                block_ids=["suggestion:0"],
                target_id=work["id"],
                target_version=work["version"],
            ),
        )
    )
    assert "Prepare a QA checklist" in preview["preview"]["body"]
    assert "Review the agreed" not in preview["preview"]["body"]
    ok(
        f["owner"].post(
            f"{C}/handoffs/{preview['id']}/confirm",
            json={
                "client_request_id": str(uuid4()),
                "content_hash": preview["content_hash"],
            },
        )
    )
    events = ok(f["manager"].get(f"{BASE}/plans/{f['plan']['id']}/history?work_id={work['id']}"))
    assert any("Prepare a QA checklist" in e["body"] for e in events["items"])
    assert f["manager"].get(f"{C}/threads/{row['id']}").status_code == 404
    with Session(f["world"].engine) as s:
        assert (
            s.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.kind == "work.comment")
            )
            == 1
        )


@pytest.mark.parametrize("failure", ["audit", "notification"])
def test_handoff_failure_rolls_back_domain_receipt_and_notification(coaching, monkeypatch, failure):
    from sqlalchemy import event

    from app.modules.audit.service import AuditWriter

    f = coaching
    work = create_work(f)
    row = thread(f, kind="WORK", identifier=work["id"])
    result = ok(ask(f, row))
    preview = ok(
        f["owner"].post(
            f"{C}/turns/{result['turn']['id']}/handoffs/preview",
            json=command(
                expected_version=result["version"],
                kind="SHARE_EXCERPT",
                block_ids=["answer"],
                target_id=work["id"],
                target_version=work["version"],
            ),
        )
    )
    original = AuditWriter.record

    def fail_audit(self, *args, **kwargs):
        if args[2] == "coaching.handoff_confirmed":
            raise RuntimeError("injected")
        return original(self, *args, **kwargs)

    def fail_notification(*args):
        raise RuntimeError("injected")

    if failure == "audit":
        monkeypatch.setattr(AuditWriter, "record", fail_audit)
    else:
        event.listen(Notification, "before_insert", fail_notification)
    try:
        response = f["owner"].post(
            f"{C}/handoffs/{preview['id']}/confirm",
            json={
                "client_request_id": str(uuid4()),
                "content_hash": preview["content_hash"],
            },
        )
        assert response.status_code == 500
    finally:
        if failure == "notification":
            event.remove(Notification, "before_insert", fail_notification)
    with Session(f["world"].engine) as s:
        receipt = s.get(CoachingHandoff, UUID(preview["id"]))
        assert receipt.confirmed_at is None and receipt.result is None
        assert s.get(WorkItem, UUID(work["id"])).version == work["version"]
        assert (
            s.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.kind == "work.comment")
            )
            == 0
        )


def test_competing_identical_requests_call_provider_once(coaching):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    f = coaching
    row = thread(f)
    started, release = Event(), Event()

    def wait_provider():
        started.set()
        assert release.wait(10)

    f["provider"].hook = wait_provider
    data = command(expected_version=row["version"], question="How should I proceed?")
    path = f"{C}/threads/{row['id']}/turns"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(f["owner"].post, path, json=data)
        assert started.wait(10)
        replay = ok(f["world"].client("alice").post(path, json=data))
        assert replay["turn"]["status"] == "RUNNING"
        release.set()
        assert ok(first.result(timeout=10))["turn"]["status"] == "SUCCEEDED"
    assert len(f["provider"].calls) == 1


@pytest.mark.parametrize("change", ["manager", "session", "role"])
def test_completion_reauthorizes_after_provider_wait(coaching, change):
    from app.models import AuthSession, Employee, User, UserRole

    f = coaching
    row = thread(f, "manager")

    def revoke():
        with Session(f["world"].engine) as s, s.begin():
            if change == "manager":
                s.get(Employee, UUID(f["world"].employees["alice"])).manager_id = UUID(
                    f["world"].employees["other"]
                )
            elif change == "role":
                s.get(User, UUID(f["world"].users["manager"])).role = UserRole.EMPLOYEE
            else:
                for family in s.scalars(
                    select(AuthSession).where(
                        AuthSession.user_id == UUID(f["world"].users["manager"])
                    )
                ):
                    family.revoked_at = datetime.now(UTC)

    f["provider"].hook = revoke
    response = ask(f, row, "manager")
    assert response.status_code in {401, 403, 404}
    with Session(f["world"].engine) as s:
        turn = s.scalars(select(CoachingTurn)).one()
        assert (
            turn.status == "FAILED"
            and turn.error_code == "authority_changed"
            and turn.output is None
        )


def test_origin_csrf_and_disabled_provider_do_not_reserve(coaching):
    f = coaching
    row = thread(f)
    data = command(expected_version=row["version"], question="How should I proceed?")
    for headers in [{"Origin": "https://outside.example"}, {"X-CSRF-Token": "invalid"}]:
        assert (
            f["owner"]
            .post(f"{C}/threads/{row['id']}/turns", json=data, headers=headers)
            .status_code
            == 403
        )
    app = f["world"].app
    app.state.settings = app.state.settings.model_copy(
        update={"gemini_enabled": False, "ai_mode": "off"}
    )
    assert ask(f, row).status_code == 503
    with Session(f["world"].engine) as s:
        assert s.scalar(select(func.count()).select_from(CoachingTurn)) == 0
    assert not f["provider"].calls


def test_expired_lease_replay_and_explicit_new_retry(coaching, monkeypatch):
    from app.modules.coaching.service import CoachingService

    f = coaching
    row = thread(f)
    clock = [datetime.now(UTC)]
    monkeypatch.setattr(CoachingService, "now", staticmethod(lambda: clock[0]))
    f["provider"].hook = lambda: clock.__setitem__(0, clock[0] + timedelta(seconds=60))
    data = command(expected_version=row["version"], question="How should I proceed?")
    first = ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data))
    assert first["turn"]["error_code"] == "generation_expired"
    assert ok(f["owner"].post(f"{C}/threads/{row['id']}/turns", json=data)) == first
    f["provider"].hook = None
    retried = ok(ask(f, {**row, "version": first["version"]}, retry_of=first["turn"]["id"]))
    assert retried["turn"]["status"] == "SUCCEEDED"
    assert len(f["provider"].calls) == 2


def test_persisted_daily_limit(coaching, monkeypatch):
    from app.modules.coaching.service import CoachingService

    f = coaching
    app = f["world"].app
    app.state.settings = app.state.settings.model_copy(update={"coaching_requests_per_day": 1})
    clock = [datetime.now(UTC)]
    monkeypatch.setattr(CoachingService, "now", staticmethod(lambda: clock[0]))
    row = thread(f)
    first = ok(ask(f, row))
    clock[0] += timedelta(seconds=11)
    response = ask(f, {**row, "version": first["version"]})
    assert (
        response.status_code == 429 and response.json()["error"]["code"] == "coaching_daily_limit"
    )
    assert len(f["provider"].calls) == 1


def test_history_is_bounded_and_never_verified_evidence(coaching, monkeypatch):
    from app.modules.coaching.service import CoachingService

    f = coaching
    app = f["world"].app
    app.state.settings = app.state.settings.model_copy(
        update={"coaching_requests_per_10_minutes": 20}
    )
    clock = [datetime.now(UTC)]
    monkeypatch.setattr(CoachingService, "now", staticmethod(lambda: clock[0]))
    row = thread(f)
    for _ in range(8):
        result = ok(ask(f, row))
        row["version"] = result["version"]
        clock[0] += timedelta(seconds=11)
    history = f["provider"].calls[-1]["history"]
    assert len(history) == 6
    assert all(h["historical_not_verified"] is True for h in history)
    assert len(str(f["provider"].calls[-1]).encode()) < 48000


def test_global_capacity_across_actors(coaching):
    f = coaching
    f["world"].app.state.settings = f["world"].app.state.settings.model_copy(
        update={"coaching_max_running": 1}
    )
    owner = thread(f)
    manager = thread(f, "manager")

    def compete():
        response = ask(f, manager, "manager")
        assert (
            response.status_code == 409
            and response.json()["error"]["code"] == "generation_in_progress"
        )

    f["provider"].hook = compete
    assert ok(ask(f, owner))["turn"]["status"] == "SUCCEEDED"
    assert len(f["provider"].calls) == 1


def test_invalid_citation_is_not_saved_as_success(coaching):
    f = coaching
    row = thread(f)
    original = f["provider"].generate

    def malformed(payload):
        result = original(payload)
        result.output.observations[0].source_ids = ["S99"]
        return result

    f["provider"].generate = malformed
    result = ok(ask(f, row))["turn"]
    assert result["status"] == "FAILED" and result["error_code"] == "provider_invalid_output"
    assert result["output"] is None


def test_work_creation_respects_cutoff_in_normal_and_coaching_paths(coaching, monkeypatch):
    import app.modules.work_management.service as domain

    f = coaching
    row = thread(f)
    result = ok(ask(f, row))
    work_data = command(
        expected_version=f["plan"]["version"],
        title="QA checklist",
        acceptance="QA reviewed",
        source_key=str(uuid4()),
        priority="NORMAL",
        due_at=(datetime.now(UTC) + timedelta(days=2)).isoformat(),
    )
    preview = ok(
        f["owner"].post(
            f"{C}/turns/{result['turn']['id']}/handoffs/preview",
            json=command(
                expected_version=result["version"],
                kind="CREATE_WORK",
                block_ids=["answer"],
                target_version=f["plan"]["version"],
                work=work_data,
            ),
        )
    )
    cutoff = datetime.fromisoformat(f["cycle"]["workflow_schedule"]["input_cutoff_at"])

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cutoff + timedelta(seconds=1)

    monkeypatch.setattr(domain, "datetime", Clock)
    normal = f["owner"].post(f"{BASE}/plans/{f['plan']['id']}/items", json=work_data)
    handed = f["owner"].post(
        f"{C}/handoffs/{preview['id']}/confirm",
        json={
            "client_request_id": str(uuid4()),
            "content_hash": preview["content_hash"],
        },
    )
    assert normal.status_code == handed.status_code == 409
    assert normal.json()["error"]["code"] == handed.json()["error"]["code"] == "workflow_cutoff"
    with Session(f["world"].engine) as s:
        assert s.scalar(select(func.count()).select_from(WorkItem)) == 0
        assert s.get(CoachingHandoff, UUID(preview["id"])).confirmed_at is None
