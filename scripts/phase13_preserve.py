"""Backup and compare every existing column/row of the user's local Compose database.

No keys, passwords, names or evidence bodies are printed. No seeding, resetting or
business writes. Run before migration, then after migration before test logins.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".superpowers/phase13/release"
COMPOSE = ["docker", "compose", "--env-file", ".env"]
SOURCE = r"""
import hashlib, json
from sqlalchemy import inspect, text
from app.core.config import get_settings
from app.core.database import get_engine
manifest = __MANIFEST__
engine = get_engine(get_settings())
try:
    with engine.connect() as c:
        c.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        schema = inspect(c)
        if manifest is None:
            manifest = {t:[r['name'] for r in schema.get_columns(t)]
                        for t in schema.get_table_names() if t != 'alembic_version'}
        tables = {}
        quote = c.dialect.identifier_preparer.quote
        for name, columns in sorted(manifest.items()):
            sql = 'SELECT '+','.join(quote(n) for n in columns)+' FROM '+quote(name)
            rows = sorted(json.dumps(dict(r),sort_keys=True,default=str,separators=(',',':'))
                          for r in c.execute(text(sql)).mappings())
            tables[name] = {'count':len(rows),
                           'sha256':hashlib.sha256('\n'.join(rows).encode()).hexdigest()}
        head = c.scalar(text('SELECT version_num FROM alembic_version'))
        added = {t:c.scalar(text('SELECT count(*) FROM '+quote(t)))
                 for t in schema.get_table_names() if t.startswith('coaching_')}
    print(json.dumps({'head':head,'columns':manifest,'tables':tables,'new_tables':added},sort_keys=True))
finally:
    engine.dispose()
"""


def run(args: list[str], body: str | None = None) -> str:
    result = subprocess.run(args, cwd=ROOT, input=body, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError("Local preservation operation failed; no credentials were printed")
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["before", "after"])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    before_path = OUT / "before.json"
    before = json.loads(before_path.read_text()) if args.stage == "after" else None
    manifest = before["columns"] if before else None
    data = json.loads(
        run(
            [*COMPOSE, "run", "--rm", "--no-deps", "-T", "api", "python", "-"],
            SOURCE.replace("__MANIFEST__", repr(manifest)),
        )
    )
    if args.stage == "before":
        assert data["head"] == "20261125_0012", "Expected the preserved Phase 12 baseline"
        assert not before_path.exists(), "A release snapshot already exists; do not overwrite it"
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
                'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/phase13-before.dump',
            ]
        )
        run(
            [*COMPOSE, "exec", "-T", "postgres", "pg_restore", "--list", "/tmp/phase13-before.dump"]
        )
        backup = OUT / "phase13-before.dump"
        run(["docker", "cp", f"{container}:/tmp/phase13-before.dump", str(backup)])
        assert backup.stat().st_size > 1000
        data["backup_bytes"] = backup.stat().st_size
        before_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    else:
        assert data["head"] == "20261201_0013"
        assert data["tables"] == before["tables"], (
            "Existing data differs; inspect before further writes"
        )
        assert len(data["new_tables"]) == 5 and all(n == 0 for n in data["new_tables"].values())
        data["all_previous_columns_and_rows_preserved"] = True
        (OUT / "after.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "stage": args.stage,
                "head": data["head"],
                "tables": len(data["tables"]),
                "rows": sum(t["count"] for t in data["tables"].values()),
                "backup_bytes": data.get("backup_bytes"),
                "preserved": data.get("all_previous_columns_and_rows_preserved"),
            }
        )
    )


if __name__ == "__main__":
    main()
