import hashlib
import json

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from app.cli.legacy.seed_demo import DemoConflict
from app.cli.legacy.seed_handover_demo import seed_handover_demo
from app.core.security import PasswordService
from app.models import User


def fingerprint(engine):
    with engine.connect() as connection:
        rows = {
            table: sorted(
                json.dumps(dict(row), sort_keys=True, default=str)
                for row in connection.execute(text(f'SELECT * FROM "{table}"')).mappings()
            )
            for table in inspect(connection).get_table_names()
        }
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def test_handover_demo_adds_receiver_once_and_preserves_existing_demo(auth_engine):
    assert seed_handover_demo(auth_engine)
    with Session(auth_engine) as session:
        receiver = session.scalar(
            select(User).where(User.email == "receiver.manager.demo@example.com")
        )
        assert receiver.role == "MANAGER"
        assert PasswordService().verify("1", receiver.password_hash)
    before = fingerprint(auth_engine)
    assert not seed_handover_demo(auth_engine)
    assert fingerprint(auth_engine) == before


def test_handover_demo_refuses_company_data(world):
    before = fingerprint(world.engine)
    with pytest.raises(DemoConflict):
        seed_handover_demo(world.engine)
    assert fingerprint(world.engine) == before


def test_handover_demo_requires_explicit_test_database(auth_engine):
    other = create_engine(auth_engine.url.set(database="company"))
    try:
        with pytest.raises(DemoConflict, match="isolated _test"):
            seed_handover_demo(other)
    finally:
        other.dispose()
