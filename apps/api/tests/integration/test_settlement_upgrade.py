import hashlib
import json

from alembic.config import Config
from sqlalchemy import inspect, text

from alembic import command
from app.cli.legacy.seed_coaching_demo import seed_coaching_demo

from .conftest import ALEMBIC_INI


def test_phase14_upgrade_and_downgrade_preserve_all_existing_columns(auth_engine):
    config = Config(str(ALEMBIC_INI))
    assert seed_coaching_demo(auth_engine)
    command.downgrade(config, "20261201_0013")
    tables = sorted(set(inspect(auth_engine).get_table_names()) - {"alembic_version"})
    columns = {
        table: [column["name"] for column in inspect(auth_engine).get_columns(table)]
        for table in tables
    }

    def fingerprint():
        with auth_engine.connect() as connection:
            data = {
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
