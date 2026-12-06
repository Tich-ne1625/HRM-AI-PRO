"""Local backup, actual restore test and all-column preservation checks.

Never print credentials, names, evidence bodies, cookies or the user's .env.
The restore target is an owned disposable _test database, not the main stack.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase14/release"
COMPOSE = ["docker", "compose", "--project-name", "insighthr", "--env-file", ".env"]
RESTORE_CONTAINER = "insighthr-phase14-tests"
RESTORE_DB = "phase14_restore_test"
RESTORE_URL = "postgresql+psycopg://phase14:phase14-test-only@127.0.0.1:15491/phase14_restore_test?connect_timeout=5"
SOURCE = r"""
import hashlib, json
from sqlalchemy import create_engine, inspect, text
manifest = __MANIFEST__
override = __OVERRIDE__
if override:
    engine = create_engine(override)
else:
    from app.core.config import get_settings
    from app.core.database import get_engine
    engine = get_engine(get_settings())
try:
    with engine.connect() as connection:
        connection.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
        schema = inspect(connection)
        names = sorted(set(schema.get_table_names()) - {'alembic_version'})
        quote = lambda name: '"' + name.replace('"', '""') + '"'
        if manifest is None:
            manifest = {table:[c['name'] for c in schema.get_columns(table)] for table in names}
        tables = {}
        for table, columns in manifest.items():
            query = 'SELECT ' + ','.join(quote(c) for c in columns) + ' FROM ' + quote(table)
            rows = sorted(json.dumps(dict(row), sort_keys=True, default=str, separators=(',', ':'))
                          for row in connection.execute(text(query)).mappings())
            digest = hashlib.sha256('\n'.join(rows).encode()).hexdigest()
            tables[table] = {'count':len(rows), 'sha256':digest}
        added = {table:connection.scalar(text('SELECT count(*) FROM ' + quote(table)))
                 for table in names if table.startswith(('settlement_', 'reconciliation_'))}
        print(json.dumps({'head':connection.scalar(text('SELECT version_num FROM alembic_version')),
                          'columns':manifest, 'tables':tables, 'new_tables':added},sort_keys=True))
finally:
    engine.dispose()
"""


def run(args: list[str], body: str | None = None) -> str:
    result = subprocess.run(args, cwd=ROOT, input=body, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(
            "Local preservation operation failed; inspect the target without exposing credentials"
        )
    return result.stdout.strip()


def probe(manifest=None, override=None):
    source = SOURCE.replace("__MANIFEST__", repr(manifest)).replace(
        "__OVERRIDE__", repr(override)
    )
    if override:
        interpreter = ROOT / "apps/api/.venv/Scripts/python.exe"
        return json.loads(run([str(interpreter), "-"], source))
    return json.loads(run([*COMPOSE, "exec", "-T", "api", "python", "-"], source))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["before", "restore", "after"])
    stage = parser.parse_args().stage
    OUT.mkdir(parents=True, exist_ok=True)
    before_path, dump = OUT / "before.json", OUT / "phase14-before.dump"
    if stage == "before":
        assert not before_path.exists() and not dump.exists(), (
            "Do not overwrite the original release backup"
        )
        data = probe()
        assert data["head"] == "20261201_0013", (
            "Expected the current main Phase 13 baseline"
        )
        assert not data["new_tables"], (
            "Main already has settlement data; inspect before continuing"
        )
        container = run([*COMPOSE, "ps", "-q", "postgres"])
        assert re.fullmatch(r"[a-f0-9]{12,64}", container)
        run(
            [
                *COMPOSE,
                "exec",
                "-T",
                "postgres",
                "sh",
                "-c",
                'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/phase14-before.dump',
            ]
        )
        run(
            [
                *COMPOSE,
                "exec",
                "-T",
                "postgres",
                "pg_restore",
                "--list",
                "/tmp/phase14-before.dump",
            ]
        )
        run(["docker", "cp", f"{container}:/tmp/phase14-before.dump", str(dump)])
        assert dump.stat().st_size > 1000
        data.update(
            backup_bytes=dump.stat().st_size,
            backup_sha256=hashlib.sha256(dump.read_bytes()).hexdigest(),
        )
        before_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    else:
        before = json.loads(before_path.read_text(encoding="utf-8"))
        if stage == "restore":
            assert RESTORE_DB.endswith("_test")
            purpose = run(
                [
                    "docker",
                    "inspect",
                    RESTORE_CONTAINER,
                    "--format",
                    '{{ index .Config.Labels "insighthr.purpose" }}',
                ]
            )
            assert purpose == "phase14-tests", (
                "The restore target must be this task's disposable container"
            )
            assert (
                hashlib.sha256(dump.read_bytes()).hexdigest() == before["backup_sha256"]
            )
            exists = run(
                [
                    "docker",
                    "exec",
                    RESTORE_CONTAINER,
                    "psql",
                    "-U",
                    "phase14",
                    "-d",
                    "settlement_test",
                    "-tAc",
                    f"SELECT 1 FROM pg_database WHERE datname='{RESTORE_DB}'",
                ]
            )
            assert exists != "1", (
                "Inspect the existing restore database before retrying"
            )
            run(
                [
                    "docker",
                    "cp",
                    str(dump),
                    f"{RESTORE_CONTAINER}:/tmp/phase14-before.dump",
                ]
            )
            run(
                [
                    "docker",
                    "exec",
                    RESTORE_CONTAINER,
                    "createdb",
                    "-U",
                    "phase14",
                    RESTORE_DB,
                ]
            )
            run(
                [
                    "docker",
                    "exec",
                    RESTORE_CONTAINER,
                    "pg_restore",
                    "-U",
                    "phase14",
                    "-d",
                    RESTORE_DB,
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "/tmp/phase14-before.dump",
                ]
            )
            data = probe(before["columns"], RESTORE_URL)
            assert data["head"] == before["head"] and data["tables"] == before["tables"]
            data["restore_verified"] = True
        else:
            assert json.loads((OUT / "restore.json").read_text())["restore_verified"]
            data = probe(before["columns"])
            assert data["head"] == "20261206_0014"
            assert data["tables"] == before["tables"], (
                "Existing columns or rows differ; inspect before any test login"
            )
            assert len(data["new_tables"]) == 8 and all(
                n == 0 for n in data["new_tables"].values()
            )
            data["all_previous_columns_and_rows_preserved"] = True
        (OUT / f"{stage}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "stage": stage,
                "head": data["head"],
                "tables": len(data["tables"]),
                "rows": sum(table["count"] for table in data["tables"].values()),
                "restore_verified": data.get("restore_verified"),
                "preserved": data.get("all_previous_columns_and_rows_preserved"),
            }
        )
    )


if __name__ == "__main__":
    main()
