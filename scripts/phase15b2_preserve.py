"""Backup and verify this schema-preserving release without printing business data.

Run before/restore/after sequentially. Restore touches only the labeled disposable
Phase 15B2 test container; finish tests first. Start reminders AFTER the after check.
"""

import argparse
import hashlib
import json
import re

from phase14_preserve import COMPOSE, ROOT, probe, run

OUT = ROOT / ".superpowers/phase15b2/release"
TARGET = "insighthr-phase15b2-tests"
DB = "phase15b2_restore_test"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["before", "restore", "after"])
    stage = parser.parse_args().stage
    OUT.mkdir(parents=True, exist_ok=True)
    before_path, dump = OUT / "before.json", OUT / "phase15b2-before.dump"
    if stage == "before":
        assert not before_path.exists() and not dump.exists(), (
            "Keep the original backup"
        )
        data = probe()
        assert data["head"] == "20261206_0015"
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
                'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /tmp/phase15b2-before.dump',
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
                "/tmp/phase15b2-before.dump",
            ]
        )
        run(["docker", "cp", f"{container}:/tmp/phase15b2-before.dump", str(dump)])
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
                == "phase15b2-tests"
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
                        "phase15b2",
                        "-d",
                        "goalchanges_test",
                        "-tAc",
                        f"SELECT 1 FROM pg_database WHERE datname='{DB}'",
                    ]
                )
                != "1"
            )
            run(["docker", "cp", str(dump), f"{TARGET}:/tmp/phase15b2-before.dump"])
            run(["docker", "exec", TARGET, "createdb", "-U", "phase15b2", DB])
            run(
                [
                    "docker",
                    "exec",
                    TARGET,
                    "pg_restore",
                    "-U",
                    "phase15b2",
                    "-d",
                    DB,
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "/tmp/phase15b2-before.dump",
                ]
            )
            data = probe(
                before["columns"],
                f"postgresql+psycopg://phase15b2:phase15b2-test-only@127.0.0.1:15494/{DB}",
            )
            data["restore_verified"] = True
        else:
            assert json.loads((OUT / "restore.json").read_text())["restore_verified"]
            data = probe(before["columns"])
            data["all_previous_columns_and_rows_preserved"] = True
        assert data["tables"] == before["tables"]
        if stage == "restore":
            assert data["head"] == before["head"]
        else:
            assert data["head"] == "20261209_0016"
            full = probe()
            added = set(full["tables"]) - set(before["tables"])
            assert added == {"work_goal_amendments"}
            assert full["tables"]["work_goal_amendments"]["count"] == 0
            assert all(
                full["columns"][key] == columns
                for key, columns in before["columns"].items()
            )
            data["new_goal_amendments"] = 0
            data["total_tables"] = len(full["tables"])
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
