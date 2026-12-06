"""Run durable reminders independently of API replicas; never invoke an AI provider."""

import argparse
import json
import os
import signal
import time
from pathlib import Path
from threading import Event

HEARTBEAT = Path("/tmp/insighthr-reminders-heartbeat.json")


def healthy(interval: int) -> bool:
    try:
        data = json.loads(HEARTBEAT.read_text(encoding="utf-8"))
        return (
            data["status"] in {"ok", "busy"} and 0 <= time.time() - data["at"] < interval * 2 + 30
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--once", action="store_true")
    options.add_argument("--loop", action="store_true")
    options.add_argument("--healthcheck", action="store_true")
    args = parser.parse_args()
    if args.healthcheck:
        # Keep container probes cheap even under a half-core CPU quota. No ORM,
        # application settings, database connection or provider imports here.
        try:
            interval = int(os.environ.get("REMINDER_INTERVAL_SECONDS", "300"))
        except ValueError:
            return 1
        return 0 if 10 <= interval <= 3600 and healthy(interval) else 1

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.cli.reminder_settings import ReminderSettings
    from app.modules.notifications.reminders import run_once

    try:
        settings = ReminderSettings()
    except Exception:
        print('{"status":"error","code":"invalid_reminder_configuration"}', flush=True)
        return 1
    # Import the mapped tables before constructing SQL joins; no application/provider startup.
    import app.models  # noqa: F401

    engine = create_engine(
        settings.database_url.get_secret_value(),
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )
    stop = Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    try:
        while not stop.is_set():
            try:
                with Session(engine) as session:
                    result = run_once(
                        session,
                        hours=settings.reminder_window_hours,
                        limit=settings.reminder_batch_size,
                    )
                exit_code = 0
            except Exception:
                # Credentials, evidence, SQL parameters and raw exceptions never enter worker logs.
                result = {"status": "error", "code": "reminder_tick_failed"}
                exit_code = 1
            print(json.dumps(result), flush=True)
            if args.loop:
                HEARTBEAT.write_text(
                    json.dumps({"status": result["status"], "at": time.time()}),
                    encoding="utf-8",
                )
            else:
                return exit_code
            stop.wait(settings.reminder_interval_seconds)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
