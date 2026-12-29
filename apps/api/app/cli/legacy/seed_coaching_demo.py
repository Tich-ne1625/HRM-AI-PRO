"""Isolated fictional coaching context; no AI calls or fabricated AI history."""

import sys

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.cli.legacy.seed_demo import DemoConflict
from app.cli.legacy.seed_progress_demo import ProgressDemo
from app.core.config import get_settings
from app.core.database import get_engine
from app.models import AuditLog, User
from app.modules.audit.service import AuditWriter

DATASET = "continuous-coaching-demo-v1"


def seed_coaching_demo(engine: Engine) -> bool:
    if not (engine.url.database or "").endswith("_test"):
        raise DemoConflict("Coaching demo requires an empty isolated _test database")
    with (
        engine.begin() as connection,
        Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as session,
    ):
        with session.begin():
            if session.scalar(
                select(AuditLog.id).where(
                    AuditLog.action == "user.demo_seed_completed", AuditLog.entity_id == DATASET
                )
            ):
                return False
            if session.scalar(select(User.id).limit(1)):
                raise DemoConflict("Use a fresh isolated database; existing users were not changed")
        builder = ProgressDemo(session)
        builder.foundation()
        builder.story()
        with session.begin():
            AuditWriter().record(
                session, None, "user.demo_seed_completed", "demo_dataset", DATASET, DATASET, {}
            )
    return True


def main() -> int:
    settings = get_settings()
    if settings.app_env not in {"development", "test"}:
        print("Coaching demo is development/test only", file=sys.stderr)
        return 1
    engine = get_engine(settings)
    try:
        print(
            "Coaching demo created"
            if seed_coaching_demo(engine)
            else "Coaching demo already exists"
        )
        return 0
    except DemoConflict as exc:
        print(str(exc), file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
