import hashlib
import json

import pytest
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.cli.legacy.seed_coaching_demo import DATASET, seed_coaching_demo
from app.cli.legacy.seed_demo import DemoConflict
from app.cli.legacy.seed_progress_demo import seed_progress_demo
from app.core.database import Base
from app.models import AuditLog
from app.modules.coaching.models import CoachingThread

from .conftest import ALEMBIC_INI


def test_phase13_upgrade_preserves_phase12_rows_and_schema(auth_engine):
    config = Config(str(ALEMBIC_INI))
    assert seed_progress_demo(auth_engine)
    # Build the fixture with the current service before removing later empty tables.
    command.downgrade(config, "20261125_0012")
    tables = sorted(set(inspect(auth_engine).get_table_names()) - {"alembic_version"})
    columns = {
        table: [column["name"] for column in inspect(auth_engine).get_columns(table)]
        for table in tables
    }

    def fingerprint():
        with auth_engine.connect() as c:
            data = {
                t: sorted(
                    json.dumps(dict(row), sort_keys=True, default=str)
                    for row in c.execute(
                        text(
                            "SELECT "
                            + ",".join('"' + column + '"' for column in columns[t])
                            + ' FROM "'
                            + str(t)
                            + '"'
                        )
                    ).mappings()
                )
                for t in tables
            }
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    before = fingerprint()
    command.upgrade(config, "head")
    assert fingerprint() == before
    with auth_engine.connect() as c:
        assert c.scalar(text("SELECT version_num FROM alembic_version")) == "20261229_0018"
        assert compare_metadata(MigrationContext.configure(c), Base.metadata) == []
        assert c.scalar(text("SELECT count(*) FROM coaching_threads")) == 0
    command.downgrade(config, "20261125_0012")
    assert fingerprint() == before
    command.upgrade(config, "head")
    assert fingerprint() == before


def test_isolated_coaching_demo_is_idempotent_without_fake_ai_history(auth_engine):
    assert seed_coaching_demo(auth_engine)
    assert not seed_coaching_demo(auth_engine)
    with Session(auth_engine) as s:
        assert s.scalar(select(AuditLog.id).where(AuditLog.entity_id == DATASET))
        assert not s.scalar(select(CoachingThread.id))


def test_coaching_demo_refuses_existing_company_data(world):
    with pytest.raises(DemoConflict):
        seed_coaching_demo(world.engine)
