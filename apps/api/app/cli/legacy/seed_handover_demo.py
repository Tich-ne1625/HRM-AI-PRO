"""Fictional handover demo, restricted to an explicitly disposable _test database."""

import sys

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.cli.legacy.seed_demo import DemoConflict
from app.cli.legacy.seed_progress_demo import DATASET as PROGRESS_DATASET
from app.cli.legacy.seed_progress_demo import seed_progress_demo
from app.core.config import get_settings
from app.core.database import get_engine
from app.core.security import PasswordService
from app.models import AuditLog, Employee, User, UserRole
from app.modules.audit.service import AuditWriter

DATASET = "manager-handover-demo-v1"


def seed_handover_demo(engine: Engine) -> bool:
    if not (engine.url.database or "").endswith("_test"):
        raise DemoConflict("Handover demo requires an isolated _test database")
    seed_progress_demo(engine)
    with Session(engine) as session, session.begin():
        if session.scalar(select(AuditLog.id).where(AuditLog.entity_id == DATASET)):
            return False
        if (
            not session.scalar(select(AuditLog.id).where(AuditLog.entity_id == PROGRESS_DATASET))
            or session.scalar(select(func.count()).select_from(User)) != 4
        ):
            raise DemoConflict("Keep existing company and demo data unchanged")
        original = session.scalar(
            select(Employee)
            .join(User, Employee.user_id == User.id)
            .where(User.email == "care.manager.demo@example.com")
        )
        hr = session.scalar(select(User).where(User.email == "hr.demo@example.com"))
        assert original and hr
        incoming = User(
            email="receiver.manager.demo@example.com",
            role=UserRole.MANAGER,
            is_active=True,
            password_hash=PasswordService().hash("1"),
        )
        session.add(incoming)
        session.flush()
        session.add(
            Employee(
                employee_code="CONT-RECEIVER",
                display_name="Nguyễn Hải Nam",
                department_id=original.department_id,
                position_id=original.position_id,
                user_id=incoming.id,
            )
        )
        AuditWriter().record(
            session, hr.id, "demo.handover_seeded", "demo_dataset", DATASET, DATASET, {}
        )
    return True


def main() -> None:
    engine = get_engine(get_settings())
    try:
        changed = seed_handover_demo(engine)
    except DemoConflict:
        print("Demo not seeded: use a separate empty _test database.", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        engine.dispose()
    print("Handover demo ready." if changed else "Existing handover demo kept unchanged.")


if __name__ == "__main__":
    main()
