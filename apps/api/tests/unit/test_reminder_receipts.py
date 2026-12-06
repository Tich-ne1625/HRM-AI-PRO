from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.cli.reminder_settings import ReminderSettings
from app.modules.notifications.reminders import receipt


def test_receipt_is_stable_across_processes_timezones_and_irrelevant_versions():
    target, recipient = uuid4(), uuid4()
    due = datetime(2026, 12, 20, 12, tzinfo=UTC)
    now = due - timedelta(hours=1)
    value = receipt("work", target, recipient, due, now, "EMPLOYEE")
    assert receipt("work", target, recipient, due, now + timedelta(minutes=5), "EMPLOYEE") == value
    zone = timezone(timedelta(hours=7))
    assert (
        receipt("work", target, recipient, due.astimezone(zone), now.astimezone(zone), "EMPLOYEE")
        == value
    )
    assert receipt("work", target, recipient, due, due + timedelta(seconds=1), "EMPLOYEE") != value
    assert receipt("work", target, recipient, due, now + timedelta(days=1), "EMPLOYEE") != value
    assert receipt("work", target, recipient, due + timedelta(hours=1), now, "EMPLOYEE") != value
    assert receipt("work", target, recipient, due, now, "MANAGER") != value


@pytest.mark.parametrize(
    "field,value",
    [
        ("reminder_interval_seconds", 0),
        ("reminder_interval_seconds", 3601),
        ("reminder_batch_size", 0),
        ("reminder_batch_size", 201),
        ("reminder_window_hours", 0),
        ("reminder_window_hours", 73),
    ],
)
def test_worker_configuration_is_bounded(field, value):
    with pytest.raises(ValidationError):
        ReminderSettings(
            database_url="postgresql+psycopg://test:private@localhost/test", **{field: value}
        )


def test_heartbeat_fails_closed_and_recovers(tmp_path, monkeypatch):
    import app.cli.send_reminders as cli

    monkeypatch.setattr(cli, "HEARTBEAT", tmp_path / "heartbeat.json")
    monkeypatch.setattr(cli.time, "time", lambda: 1000)
    assert not cli.healthy(300)
    cli.HEARTBEAT.write_text('{"status":"ok","at":999}')
    assert cli.healthy(300)
    cli.HEARTBEAT.write_text('{"status":"error","at":999}')
    assert not cli.healthy(300)
    cli.HEARTBEAT.write_text('{"status":"ok","at":1}')
    assert not cli.healthy(300)


def test_healthcheck_imports_no_database_or_provider_modules():
    import subprocess
    import sys

    source = """
import runpy, sys
sys.argv = ['send_reminders', '--healthcheck']
try:
    runpy.run_module('app.cli.send_reminders', run_name='__main__')
except SystemExit as result:
    assert result.code in (0, 1)
assert not any(name in sys.modules for name in (
    'sqlalchemy', 'pydantic', 'app.models', 'google.genai'
))
"""
    subprocess.run([sys.executable, "-c", source], check=True, timeout=5)
