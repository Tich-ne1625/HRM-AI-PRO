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
    GoalAmendment,
    MetricRule,
    ProgressSnapshot,
    ReviewCycle,
    WorkGoal,
    WorkPlan,
)
from app.modules.review_settlement.engine import compute
from app.modules.review_settlement.evidence import collect

from .test_coaching import coaching as coaching
from .test_progress import create, draft, measurement_method
from .test_progress import decide as measurement_decision
from .test_progress import goals as progress_goals
from .test_work_management import BASE, activate, command, ok
from .test_work_management import flow as flow


def endpoint(flow):
    return f"{BASE}/plans/{flow['plan']['id']}"


def current(flow):
    return ok(flow["manager"].get(endpoint(flow) + "/goal-amendments"))


def verified(flow, value="40"):
    row = create(flow, draft(flow, value=value))
    row = measurement_decision(flow, row, "submit")
    return measurement_decision(flow, row, "verify", "manager")


def proposal(flow, **changes):
    state = current(flow)
    data = {
        "expected_version": state["version"],
        "expected_measurement_version": state["measurement_version"],
        "goals": [{"goal_id": flow["plan"]["goals"][0]["id"], "target": "80", "weight": "100"}],
        "reason": "Customer scope decreased; keep all verified results",
        **changes,
    }
    response = flow["manager"].post(endpoint(flow) + "/goal-amendments/preview", json=data)
    return data, response


def pending(flow):
    body, response = proposal(flow)
    preview = ok(response)
    request = command(**body, preview_hash=preview["preview_hash"])
    ok(flow["manager"].post(endpoint(flow) + "/goal-amendments", json=request))
    return current(flow)["items"][0], request


def review(flow, row):
    state = current(flow)
    body = {
        "expected_version": state["version"],
        "expected_measurement_version": state["measurement_version"],
        "request_id": row["id"],
    }
    return body, ok(flow["owner"].post(endpoint(flow) + "/goal-amendments/preview", json=body))


def decision(flow, row, action="accept", actor="owner", **changes):
    body, preview = review(flow, row)
    body = command(
        **body, action=action, reason="Reviewed current sources and agreed terms", **changes
    )
    if action == "accept":
        body["preview_hash"] = preview["preview_hash"]
    return flow[actor].post(endpoint(flow) + "/goal-decisions", json=body), body


def test_whole_cycle_consent_keeps_sources_old_snapshots_and_uses_new_targets_everywhere(flow):
    activate(flow)
    verified(flow)
    snapshots = ok(flow["owner"].get(f"/api/v1/progress/plans/{flow['plan']['id']}/snapshots"))[
        "items"
    ]
    old = ok(flow["owner"].get(f"/api/v1/progress/snapshots/{snapshots[0]['id']}"))
    row, _ = pending(flow)
    assert row["proposed_impact"]["before_kpi_score"] == "40.00"
    assert row["proposed_impact"]["after_kpi_score"] == "50.00"
    assert ok(flow["owner"].get(endpoint(flow)))["goals"][0]["target"] == "100"
    tasks = ok(flow["owner"].get("/api/v1/notifications/tasks"))["items"]
    assert any(t["id"] == f"goal-change:{row['id']}" and not t["waiting"] for t in tasks)
    updated = ok(decision(flow, row)[0])
    assert updated["goals"][0]["target"] == "80.0000"
    actuals = progress_goals(flow)
    assert actuals["goals"][0]["actual"] == "40.0000"
    assert actuals["goals"][0]["target"] == "80.0000"
    assert actuals["goals"][0]["specification"]["target"] == "80.0000"
    assert ok(flow["owner"].get(f"/api/v1/progress/snapshots/{snapshots[0]['id']}")) == old
    with Session(flow["world"].engine) as session:
        plan = session.get(WorkPlan, UUID(flow["plan"]["id"]))
        cycle = session.get(ReviewCycle, UUID(flow["cycle"]["id"]))
        participant = session.get(CycleParticipant, plan.participant_id)
        evidence = collect(session, plan, participant, cycle)
        item = evidence["bundle"]["progress"]["goals"][0]
        assert item["target"] == "80.0000" and item["source_count"] == 1
        assert compute([item], [5], cycle.scoring_policy_snapshot)["final_score"] == "65.00"
        assert session.scalar(select(WorkGoal)).specification["target"] == "100"
        assert session.scalar(select(MetricRule)).specification["target"] == "100"
    notice = ok(flow["manager"].get("/api/v1/notifications"))["items"]
    assert any(n["title"] == "Nhân viên đã chấp nhận mục tiêu điều chỉnh" for n in notice)
    assert not any(
        t["id"] == f"goal-change:{row['id']}"
        for t in ok(flow["owner"].get("/api/v1/notifications/tasks"))["items"]
    )


@pytest.mark.parametrize("action,actor", [("reject", "owner"), ("withdraw", "manager")])
def test_reject_withdraw_do_not_change_targets_and_allow_new_proposal(flow, action, actor):
    activate(flow)
    row, _ = pending(flow)
    ok(decision(flow, row, action, actor)[0])
    assert ok(flow["owner"].get(endpoint(flow)))["goals"][0]["target"] == "100"
    assert current(flow)["can_propose"]
    pending(flow)
    assert current(flow)["total"] == 2


def test_missing_data_is_not_zero_and_request_has_no_automatic_effect(flow):
    activate(flow)
    _, response = proposal(flow)
    result = ok(response)
    assert result["before_kpi_score"] is None and result["after_kpi_score"] is None
    assert result["goals"][0]["actual"] is None
    row, _ = pending(flow)
    ok(decision(flow, row)[0])
    assert progress_goals(flow)["goals"][0]["actual"] is None


def test_employee_cannot_propose_manager_cannot_accept(flow):
    activate(flow)
    data, _ = proposal(flow)
    assert (
        flow["owner"].post(endpoint(flow) + "/goal-amendments/preview", json=data).status_code
        == 403
    )
    row, _ = pending(flow)
    assert decision(flow, row, actor="manager")[0].status_code == 403
    assert current(flow)["items"][0]["status"] == "PENDING"


@pytest.mark.parametrize("role", ["hr", "admin", "bob", "other"])
def test_private_scope_for_preview_history_and_decision(flow, role):
    activate(flow)
    row, _ = pending(flow)
    client = flow["world"].client(role)
    assert client.get(endpoint(flow) + "/goal-amendments").status_code == 404
    body, _ = review(flow, row)
    assert client.post(endpoint(flow) + "/goal-amendments/preview", json=body).status_code in {
        403,
        404,
    }
    assert client.post(
        endpoint(flow) + "/goal-decisions",
        json=command(**body, action="reject", reason="invalid scope"),
    ).status_code in {403, 404}


def test_new_verified_source_invalidates_preview_but_allows_fresh_consent(flow):
    activate(flow)
    verified(flow)
    row, _ = pending(flow)
    data, preview = review(flow, row)
    flow["plan"] = ok(flow["owner"].get(endpoint(flow)))
    verified(flow, "20")
    response = flow["owner"].post(
        endpoint(flow) + "/goal-decisions",
        json=command(**data, action="accept", reason="stale", preview_hash=preview["preview_hash"]),
    )
    assert response.status_code == 409
    assert current(flow)["items"][0]["status"] == "PENDING"
    _, fresh = review(flow, row)
    assert fresh["after_kpi_score"] == "75.00"
    ok(decision(flow, row)[0])


def test_replay_and_changed_payload_do_not_duplicate_requests_or_decisions(flow):
    activate(flow)
    row, body = pending(flow)
    assert flow["manager"].post(endpoint(flow) + "/goal-amendments", json=body).status_code == 200
    assert (
        flow["manager"]
        .post(endpoint(flow) + "/goal-amendments", json={**body, "reason": "different"})
        .status_code
        == 409
    )
    _, preview = proposal(flow)
    assert preview.status_code == 409
    response, decision_body = decision(flow, row)
    ok(response)
    assert (
        flow["owner"].post(endpoint(flow) + "/goal-decisions", json=decision_body).status_code
        == 200
    )
    assert (
        flow["owner"]
        .post(endpoint(flow) + "/goal-decisions", json={**decision_body, "action": "reject"})
        .status_code
        == 409
    )
    assert current(flow)["total"] == 1


@pytest.mark.parametrize(
    "change", ["zero", "float", "weight", "duplicate", "unknown", "method", "noop"]
)
def test_invalid_terms_cannot_change_plan(flow, change):
    activate(flow)
    data, _ = proposal(flow)
    goal = data["goals"][0]
    if change == "zero":
        goal["target"] = "0"
    elif change == "float":
        goal["target"] = 80.0
    elif change == "weight":
        goal["weight"] = "99"
    elif change == "duplicate":
        data["goals"].append(dict(goal))
    elif change == "unknown":
        goal["goal_id"] = str(uuid4())
    elif change == "method":
        goal["method"] = "LAST"
    else:
        goal["target"] = "100"
    assert (
        flow["manager"].post(endpoint(flow) + "/goal-amendments/preview", json=data).status_code
        == 422
    )
    assert current(flow)["total"] == 0


@pytest.mark.parametrize("state", ["closed", "cutoff", "finalized", "no_ack"])
def test_locked_lifecycle_disables_pending_decision(flow, state):
    activate(flow)
    row, _ = pending(flow)
    data, preview = review(flow, row)
    with Session(flow["world"].engine) as session, session.begin():
        plan = session.get(WorkPlan, UUID(flow["plan"]["id"]))
        cycle = session.get(ReviewCycle, UUID(flow["cycle"]["id"]))
        if state == "closed":
            cycle.status = "CLOSED"
        elif state == "cutoff":
            cycle.workflow_schedule = dict(
                cycle.workflow_schedule,
                input_cutoff_at=(datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
            )
        elif state == "finalized":
            session.get(CycleParticipant, plan.participant_id).finalized_at = datetime.now(UTC)
        else:
            plan.acknowledged_revision = None
    assert current(flow)["items"][0]["actions"] == []
    assert (
        flow["owner"]
        .post(
            endpoint(flow) + "/goal-decisions",
            json=command(
                **data,
                action="accept",
                reason="window closed",
                preview_hash=preview["preview_hash"],
            ),
        )
        .status_code
        == 409
    )


def test_competing_requests_and_decisions_only_apply_once(flow):
    activate(flow)
    body, preview_response = proposal(flow)
    preview = ok(preview_response)

    def send(_):
        return flow["manager"].post(
            endpoint(flow) + "/goal-amendments",
            json=command(**body, preview_hash=preview["preview_hash"]),
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(r.status_code for r in pool.map(send, range(2))) == [200, 409]
    row = current(flow)["items"][0]
    data, preview = review(flow, row)

    def resolve(action):
        return flow["owner"].post(
            endpoint(flow) + "/goal-decisions",
            json=command(
                **data, action=action, reason="concurrent", preview_hash=preview["preview_hash"]
            ),
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(r.status_code for r in pool.map(resolve, ["accept", "reject"])) == [200, 409]
    assert current(flow)["total"] == 1


@pytest.mark.parametrize("failure", ["snapshot", "signal"])
def test_acceptance_failure_rolls_back_goal_overlay_snapshot_and_receipt(
    flow, monkeypatch, failure
):
    import app.modules.work_management.service as module
    from app.modules.progress.service import ProgressService

    activate(flow)
    row, _ = pending(flow)
    data, preview = review(flow, row)
    with Session(flow["world"].engine) as session:
        before = session.scalar(select(func.count()).select_from(ProgressSnapshot))

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic atomicity failure")

    with monkeypatch.context() as patch:
        patch.setattr(
            module if failure == "signal" else ProgressService,
            "signal" if failure == "signal" else "snapshot",
            fail,
        )
        response = flow["owner"].post(
            endpoint(flow) + "/goal-decisions",
            json=command(
                **data, action="accept", reason="rollback", preview_hash=preview["preview_hash"]
            ),
        )
        assert response.status_code == 500
    assert current(flow)["items"][0]["status"] == "PENDING"
    assert ok(flow["owner"].get(endpoint(flow)))["goals"][0]["target"] == "100"
    with Session(flow["world"].engine) as session:
        assert session.scalar(select(func.count()).select_from(ProgressSnapshot)) == before
    ok(decision(flow, row)[0])


def test_immutable_history_schema_parity_and_safe_downgrade(flow):
    from alembic.config import Config

    from alembic import command as migration

    from .conftest import ALEMBIC_INI

    activate(flow)
    row, _ = pending(flow)
    with flow["world"].engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    with flow["world"].engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text("UPDATE work_goal_amendments SET reason='tampered'"))
    ok(decision(flow, row)[0])
    with flow["world"].engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(text("DELETE FROM work_goal_amendments"))
    with pytest.raises(RuntimeError, match="Keep goal amendment history"):
        migration.downgrade(Config(str(ALEMBIC_INI)), "20261206_0015")
    with Session(flow["world"].engine) as session:
        assert session.scalar(select(GoalAmendment)).status == "ACCEPTED"


@pytest.mark.parametrize(
    "header,value", [("Origin", "https://evil.example"), ("X-CSRF-Token", "bad")]
)
def test_csrf_on_preview_request_and_decision(flow, header, value):
    activate(flow)
    body, response = proposal(flow)
    preview = ok(response)
    row, _ = pending(flow)
    data, impact = review(flow, row)
    flow["manager"].headers[header] = value
    assert (
        flow["manager"].post(endpoint(flow) + "/goal-amendments/preview", json=body).status_code
        == 403
    )

    assert (
        flow["manager"]
        .post(
            endpoint(flow) + "/goal-amendments",
            json=command(**body, preview_hash=preview["preview_hash"]),
        )
        .status_code
        == 403
    )
    flow["owner"].headers[header] = value
    assert (
        flow["owner"]
        .post(
            endpoint(flow) + "/goal-decisions",
            json=command(
                **data, action="accept", reason="bad csrf", preview_hash=impact["preview_hash"]
            ),
        )
        .status_code
        == 403
    )


@pytest.mark.parametrize(
    "method,expected",
    [("SUM", "50.00"), ("LAST", "50.00"), ("RATIO", "41.67"), ("MILESTONE", "37.50")],
)
def test_amendment_preserves_exact_verified_actual_and_original_rule(flow, method, expected):
    measurement_method(flow, method)
    values = {"value": "40"}
    if method == "RATIO":
        values = {"value": None, "numerator": "1", "denominator": "3"}
    elif method == "MILESTONE":
        values = {"value": None, "milestone": 0}
    row = create(flow, draft(flow, **values))
    measurement_decision(flow, measurement_decision(flow, row, "submit"), "verify", "manager")
    before = progress_goals(flow)["goals"][0]
    request, _ = pending(flow)
    assert request["proposed_impact"]["after_kpi_score"] == expected
    ok(decision(flow, request)[0])
    after = progress_goals(flow)["goals"][0]
    for key in (
        "actual",
        "source_count",
        "rule_hash",
        "rule_revision_id",
        "exact_numerator",
        "exact_denominator",
    ):
        assert after[key] == before[key]
    assert after["target"] == "80.0000"


def test_coaching_uses_current_terms_and_a_new_version_even_after_reverting_target(coaching):
    from app.models import CoachingThread, User
    from app.modules.coaching.context import ContextBuilder

    from .test_coaching import thread

    f = coaching
    verified(f)
    row = thread(f)

    def context_goal():
        with Session(f["world"].engine) as session:
            stored = session.get(CoachingThread, UUID(row["id"]))
            actor = session.get(User, stored.owner_id)
            context = ContextBuilder(session).build(stored, actor)
            return next(source for source in context["sources"] if source["kind"] == "goal")

    original = context_goal()
    request, _ = pending(f)
    ok(decision(f, request)[0])
    amended = context_goal()
    assert amended["data"]["target"] == "80.0000"
    assert amended["data"]["weight"] == "100.00"
    data, response = proposal(
        f, goals=[{"goal_id": f["plan"]["goals"][0]["id"], "target": "100", "weight": "100"}]
    )
    ok(
        f["manager"].post(
            endpoint(f) + "/goal-amendments",
            json=command(**data, preview_hash=ok(response)["preview_hash"]),
        )
    )
    ok(decision(f, current(f)["items"][0])[0])
    reverted = context_goal()
    assert reverted["data"]["target"] == "100.0000"
    assert len({original["version"], amended["version"], reverted["version"]}) == 3
    assert f["provider"].calls == []


def test_tampered_preview_hash_cannot_create_or_accept(flow):
    activate(flow)
    data, response = proposal(flow)
    ok(response)
    assert (
        flow["manager"]
        .post(endpoint(flow) + "/goal-amendments", json=command(**data, preview_hash="0" * 64))
        .status_code
        == 409
    )
    assert current(flow)["total"] == 0
    request, _ = pending(flow)
    data, _ = review(flow, request)
    assert (
        flow["owner"]
        .post(
            endpoint(flow) + "/goal-decisions",
            json=command(**data, action="accept", reason="tampered", preview_hash="0" * 64),
        )
        .status_code
        == 409
    )
    assert current(flow)["items"][0]["status"] == "PENDING"


def test_request_signal_failure_rolls_back_pending_history_and_event(flow, monkeypatch):
    import app.modules.work_management.service as module

    activate(flow)
    data, response = proposal(flow)
    body = command(**data, preview_hash=ok(response)["preview_hash"])

    def fail(*args, **kwargs):
        raise RuntimeError("Synthetic request signal failure")

    with monkeypatch.context() as patch:
        patch.setattr(module, "signal", fail)
        assert (
            flow["manager"].post(endpoint(flow) + "/goal-amendments", json=body).status_code == 500
        )
    assert current(flow)["total"] == 0
    ok(flow["manager"].post(endpoint(flow) + "/goal-amendments", json=body))


def test_target_and_weights_are_applied_together_to_all_goals(flow):
    data = {
        **flow["draft"],
        "client_request_id": str(uuid4()),
        "expected_version": flow["plan"]["version"],
    }
    first = {**data["goals"][0], "weight": "50"}
    definition = ok(
        flow["hr"].post(
            "/api/v1/kpis",
            json={
                "code": "OTHER",
                "name": "Other verified cases",
                "description": "Independent register",
                "unit": "cases",
                "direction": "HIGHER_IS_BETTER",
            },
        ),
        201,
    )
    second = {**first, "definition_id": definition["id"], "target": "200"}
    data["goals"] = [first, second]
    flow["plan"] = ok(
        flow["manager"].post(f"{BASE}/participants/{flow['participant']}/plan", json=data)
    )
    activate(flow)
    original_plan = {
        **flow["plan"],
        "goals": sorted(flow["plan"]["goals"], key=lambda goal: int(goal["target"])),
    }
    flow["plan"] = original_plan
    verified(flow, "40")
    flow["plan"] = {**original_plan, "goals": [original_plan["goals"][1]]}
    verified(flow, "160")
    flow["plan"] = original_plan
    terms = [
        {"goal_id": goal["id"], "target": goal["target"], "weight": weight}
        for goal, weight in zip(original_plan["goals"], ["25", "75"], strict=True)
    ]
    data, response = proposal(flow, goals=terms)
    preview = ok(response)
    assert preview["before_kpi_score"] == "60.00"
    assert preview["after_kpi_score"] == "70.00"
    ok(
        flow["manager"].post(
            endpoint(flow) + "/goal-amendments",
            json=command(**data, preview_hash=preview["preview_hash"]),
        )
    )
    ok(decision(flow, current(flow)["items"][0])[0])
    with Session(flow["world"].engine) as session:
        plan = session.get(WorkPlan, UUID(original_plan["id"]))
        cycle = session.get(ReviewCycle, UUID(flow["cycle"]["id"]))
        evidence = collect(session, plan, session.get(CycleParticipant, plan.participant_id), cycle)
        assert (
            compute(evidence["bundle"]["progress"]["goals"], [5], cycle.scoring_policy_snapshot)[
                "kpi_score"
            ]
            == "70.00"
        )


def test_empty_upgrade_and_downgrade_preserve_all_previous_rows(auth_engine):
    import hashlib
    import json

    from alembic.config import Config
    from sqlalchemy import inspect

    from alembic import command as migration
    from app.cli.legacy.seed_progress_demo import seed_progress_demo

    from .conftest import ALEMBIC_INI

    config = Config(str(ALEMBIC_INI))
    assert seed_progress_demo(auth_engine)
    migration.downgrade(config, "20261206_0015")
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
        assert connection.scalar(text("SELECT count(*) FROM work_goal_amendments")) == 0
    migration.downgrade(config, "20261206_0015")
    assert fingerprint() == before
    migration.upgrade(config, "head")
    assert fingerprint() == before
