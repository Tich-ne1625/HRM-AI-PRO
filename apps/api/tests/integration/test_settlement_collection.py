from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.modules.progress.models import Measurement, MeasurementRevision, ProgressEvent
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.evidence import collect
from app.modules.work_management.models import WorkPlan

from .test_settlement import prepare
from .test_work_management import flow as flow


def test_collection_is_read_only_and_queries_do_not_scale_per_source(flow, record_property):
    original = prepare(flow)
    engine = flow["world"].engine

    def collect_with_count():
        statements = []

        def observe(connection, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        with Session(engine) as session:
            plan = session.scalar(select(WorkPlan).where(WorkPlan.id == UUID(flow["plan"]["id"])))
            participant = session.get(CycleParticipant, UUID(flow["participant"]))
            cycle = session.get(ReviewCycle, participant.cycle_id)
            event.listen(engine, "before_cursor_execute", observe)
            try:
                result = collect(session, plan, participant, cycle)
            finally:
                event.remove(engine, "before_cursor_execute", observe)
        assert not any(
            s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in statements
        )
        return result, len(statements)

    before, base_queries = collect_with_count()
    with Session(engine) as session, session.begin():
        template = session.get(Measurement, UUID(original["id"]))
        rows, revisions, events = [], [], []
        for index in range(1000):
            identifier = uuid4()
            rows.append(
                Measurement(
                    id=identifier,
                    plan_id=template.plan_id,
                    rule_id=template.rule_id,
                    source_key=f"perf-{index}",
                    source_label=f"PERF-{index}",
                    source_kind="EXTERNAL_REFERENCE",
                    work_item_id=None,
                    occurred_at=template.occurred_at,
                    snapshot_at=None,
                    milestone=None,
                    status="VERIFIED",
                    effective_number=1,
                )
            )
            revisions.append(
                MeasurementRevision(
                    measurement_id=identifier,
                    number=1,
                    kind="VALUE",
                    author_id=UUID(flow["world"].users["alice"]),
                    payload={"value": "1", "body": "PRIVATE_PERFORMANCE_SOURCE_TEXT", "url": None},
                )
            )
            events.append(
                ProgressEvent(
                    plan_id=template.plan_id,
                    measurement_id=identifier,
                    actor_id=UUID(flow["world"].users["manager"]),
                    client_request_id=uuid4(),
                    request_hash="0" * 64,
                    kind="measurement.verify",
                    body="Synthetic scale fixture only",
                    payload={"number": 1},
                    created_at=datetime.now(UTC),
                )
            )
        session.add_all(rows)
        session.flush()
        session.add_all(revisions + events)
    after, large_queries = collect_with_count()
    assert base_queries <= 24 and large_queries <= base_queries + 1
    record_property("base_queries", base_queries)
    record_property("large_queries", large_queries)
    record_property("bundle_bytes", len(json_string(after["bundle"]).encode("utf-8")))
    assert after["bundle"]["progress"]["goals"][0]["source_count"] == 1001
    assert after["bundle"]["progress"]["goals"][0]["actual"] == "1010.0000"
    assert after["result"]["final_score"] == "94.00"
    assert before["result"]["final_score"] == "31.00"
    assert "PRIVATE_PERFORMANCE_SOURCE_TEXT" not in json_string(after["bundle"])


def json_string(value):
    import json

    return json.dumps(value, default=str)
