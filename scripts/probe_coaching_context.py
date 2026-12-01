"""Read-only context measurements, stdin-run inside the isolated Phase 13 API."""

import json
from time import perf_counter

from sqlalchemy import event, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_engine
from app.models import CycleParticipant, ReviewCycle, User, WorkPlan
from app.modules.ai.input_builder import canonical
from app.modules.coaching.context import ContextBuilder
from app.modules.coaching.provider import SYSTEM_PROMPT
from app.modules.coaching.service import CoachingService
from app.modules.progress.service import ProgressService

settings = get_settings()
assert settings.app_env == "test"
assert make_url(settings.database_url.get_secret_value()).database == "coaching_demo_test"
engine = get_engine(settings)
results = []
try:
    for name, kind in [("care01", "PLAN"), ("care.manager", "PLAN"), ("hr", "CYCLE")]:
        with Session(engine, autoflush=False) as session:
            with session.begin():
                actor = session.scalar(select(User).where(User.email == f"{name}.demo@example.com"))
                plan = session.scalars(
                    select(WorkPlan)
                    .join(CycleParticipant)
                    .join(ReviewCycle)
                    .where(ReviewCycle.workflow_mode == "CONTINUOUS")
                ).first()
                assert actor is not None and plan is not None
                participant = session.get(CycleParticipant, plan.participant_id)
                identifier = participant.cycle_id if kind == "CYCLE" else plan.id
                expected = ProgressService(session).snapshot_data(plan)
                expected_values = {g["method"]: g["actual"] for g in expected["goals"]}
            count = [0]
            statements = []

            def query(
                _connection,
                _cursor,
                statement,
                _parameters,
                _context,
                _many,
                count=count,
                statements=statements,
            ):
                count[0] += 1
                statements.append(statement.lstrip().split()[0].upper())

            event.listen(engine, "before_cursor_execute", query)
            started = perf_counter()
            try:
                with session.begin():
                    session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
                    anchor, _, _ = CoachingService(session, settings).anchor(
                        actor, kind, identifier
                    )
                    data = ContextBuilder(session).build(anchor, actor)
                    payload = ContextBuilder.payload(data)
                    assert not session.new and not session.dirty and not session.deleted
                    assert len(data["sources"]) <= 40 and count[0] < 120
                    assert not {"INSERT", "UPDATE", "DELETE"} & set(statements)
                    assert len(canonical(payload).encode()) + len(SYSTEM_PROMPT.encode()) < 48000
                    if kind == "PLAN":
                        assert {
                            s["data"]["method"]: s["data"]["actual"]
                            for s in data["sources"]
                            if s["kind"] == "goal"
                        } == expected_values
                    else:
                        assert {s["kind"] for s in data["sources"]} == {"coordination"}
            finally:
                event.remove(engine, "before_cursor_execute", query)
            results.append(
                {
                    "role": actor.role.value,
                    "sql_statements": count[0],
                    "context_bytes": len(canonical(payload).encode()),
                    "sources": len(data["sources"]),
                    "db_context_ms": round((perf_counter() - started) * 1000, 2),
                }
            )
    print(
        json.dumps(
            {
                "read_only": True,
                "exact_phase12_aggregates": True,
                "provider_requests": 0,
                "measurements": results,
            }
        )
    )
finally:
    engine.dispose()
