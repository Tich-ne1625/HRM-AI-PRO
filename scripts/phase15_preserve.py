"""Backup and verify this schema-preserving release without printing business data.

Run before/restore/after sequentially. Restore touches only the labeled disposable
Phase 15 test container; finish tests first. Start reminders AFTER the after check.
"""

import argparse
import hashlib
import json
import re

from phase14_preserve import COMPOSE, ROOT, probe, run

OUT = ROOT / ".superpowers/phase15/release"
TARGET = "insighthr-phase15-tests"
DB = "phase15_restore_test"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["before", "restore", "after"])
    stage = parser.parse_args().stage
    OUT.mkdir(parents=True, exist_ok=True)
    before_path, dump = OUT / "before.json", OUT / "phase15-before.dump"
    if stage == "before":
        assert not before_path.exists() and not dump.exists(), (
            "Keep the original backup"
        )
        data = probe()
        assert data["head"] == "20261206_0014"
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
                'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/phase15-before.dump',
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
                "/tmp/phase15-before.dump",
            ]
        )
        run(["docker", "cp", f"{container}:/tmp/phase15-before.dump", str(dump)])
        assert dump.stat().st_size > 1000
        data.update(
            backup_bytes=dump.stat().st_size,
            backup_sha256=hashlib.sha256(dump.read_bytes()).hexdigest(),
        )
    else:
        before = json.loads(before_path.read_text(encoding="utf-8"))
        if stage == "restore":
            assert (
                run(
                    [
                        "docker",
                        "inspect",
                        TARGET,
                        "--format",
                        '{{ index .Config.Labels "insighthr.purpose" }}',
                    ]
                )
                == "phase15-tests"
            )
            assert (
                hashlib.sha256(dump.read_bytes()).hexdigest() == before["backup_sha256"]
            )
            assert (
                run(
                    [
                        "docker",
                        "exec",
                        TARGET,
                        "psql",
                        "-U",
                        "phase15",
                        "-d",
                        "phase15_test",
                        "-tAc",
                        f"SELECT 1 FROM pg_database WHERE datname='{DB}'",
                    ]
                )
                != "1"
            )
            run(["docker", "cp", str(dump), f"{TARGET}:/tmp/phase15-before.dump"])
            run(["docker", "exec", TARGET, "createdb", "-U", "phase15", DB])
            run(
                [
                    "docker",
                    "exec",
                    TARGET,
                    "pg_restore",
                    "-U",
                    "phase15",
                    "-d",
                    DB,
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "/tmp/phase15-before.dump",
                ]
            )
            data = probe(
                before["columns"],
                f"postgresql+psycopg://phase15:phase15-test-only@127.0.0.1:15492/{DB}",
            )
            data["restore_verified"] = True
        else:
            assert json.loads((OUT / "restore.json").read_text())["restore_verified"]
            data = probe(before["columns"])
            data["all_previous_columns_and_rows_preserved"] = True
        assert data["head"] == before["head"] and data["tables"] == before["tables"]
    (OUT / f"{stage}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "stage": stage,
                "head": data["head"],
                "tables": len(data["tables"]),
                "rows": sum(t["count"] for t in data["tables"].values()),
                "restore_verified": data.get("restore_verified"),
                "preserved": data.get("all_previous_columns_and_rows_preserved"),
            }
        )
    )


if __name__ == "__main__":
    main()
