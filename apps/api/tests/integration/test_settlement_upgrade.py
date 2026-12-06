import hashlib
import json

from alembic.config import Config
from sqlalchemy import inspect, text

from alembic import command
from app.cli.seed_coaching_demo import seed_coaching_demo

from .conftest import ALEMBIC_INI


def test_phase14_upgrade_and_downgrade_preserve_all_existing_columns(auth_engine):
    config = Config(str(ALEMBIC_INI))
    command.downgrade(config, "20261201_0013")
    assert seed_coaching_demo(auth_engine)
    tables = sorted(set(inspect(auth_engine).get_table_names()) - {"alembic_version"})

    def fingerprint():
        with auth_engine.connect() as connection:
            data = {
                table: sorted(
                    json.dumps(dict(row), sort_keys=True, default=str)
                    for row in connection.execute(text(f'SELECT * FROM "{table}"')).mappings()
                )
                for table in tables
            }
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    before = fingerprint()
    command.upgrade(config, "head")
    assert fingerprint() == before
    with auth_engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM settlement_reviews")) == 0
        assert connection.scalar(text("SELECT count(*) FROM settlement_publications")) == 0
    command.downgrade(config, "20261201_0013")
    assert fingerprint() == before
    command.upgrade(config, "head")
    assert fingerprint() == before
