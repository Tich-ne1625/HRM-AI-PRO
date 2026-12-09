"""Bounded real HTTP GET benchmark on ONLY the owned localhost:13119 pilot stack.

No .env, external AI, business writes or production target. Login/warm-up are not
timed. Every concurrency level receives the same requests. Cookies stay in memory.
"""

import argparse
import copy
import hashlib
import json
import math
import platform
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPException
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import (
    HTTPCookieProcessor,
    HTTPHandler,
    ProxyHandler,
    Request,
    build_opener,
)

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://localhost:13119"
COMPOSE = [
    "docker",
    "compose",
    "--project-name",
    "insighthr-phase15d-acceptance",
    "--env-file",
    "infrastructure/docker/phase15d.env.example",
    "-f",
    "infrastructure/docker/phase15d-test.compose.yml",
]


def command(args, body=None):
    result = subprocess.run(
        args, cwd=ROOT, input=body, capture_output=True, text=True, check=False
    )
    if result.returncode:
        raise RuntimeError("Pilot operation failed; inspect the isolated stack")
    return result.stdout.strip()


def probe():
    # Hash business rows inside the container: no data, passwords or settings output.
    source = r"""
import hashlib,json
from sqlalchemy import inspect,text
from app.core.config import get_settings
from app.core.database import get_engine
settings=get_settings()
assert settings.app_env=='test' and not settings.gemini_enabled
engine=get_engine(settings)
assert engine.url.database=='pilot_demo_test'
excluded={'alembic_version','audit_logs','auth_sessions','auth_login_limits','notifications'}
with engine.connect() as c:
    c.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
    names=sorted(set(inspect(c).get_table_names())-excluded)
    tables={}
    for name in names:
        rows=sorted(json.dumps(dict(r),sort_keys=True,default=str) for r in c.execute(text('SELECT * FROM "'+name+'"')).mappings())
        tables[name]={'count':len(rows),'sha256':hashlib.sha256('\n'.join(rows).encode()).hexdigest()}
    assert tables['employees']['count']==60 and tables['departments']['count']==8 and tables['users']['count']==62
    marker=c.scalar(text("SELECT count(*) FROM audit_logs WHERE entity_id='office-process-pilot-v1' AND action='user.demo_seed_completed'"))
    assert marker==1
    print(json.dumps({'head':c.scalar(text('SELECT version_num FROM alembic_version')),'tables':tables},sort_keys=True))
engine.dispose()
"""
    return json.loads(command([*COMPOSE, "exec", "-T", "api", "python", "-"], source))


class PilotConnection(HTTPConnection):
    def connect(self):
        # Docker binds this fixture on IPv4. Keep the real localhost origin/cookie
        # semantics, excluding Windows' failed ::1 connection before IPv4 fallback.
        assert self.host == "localhost" and self.port == 13119
        self.sock = socket.create_connection(("127.0.0.1", 13119), timeout=self.timeout)


class PilotHandler(HTTPHandler):
    def http_open(self, req):
        return self.do_open(PilotConnection, req)


def opener(cookies=()):
    jar = CookieJar()
    for cookie in cookies:
        jar.set_cookie(copy.copy(cookie))
    return build_opener(ProxyHandler({}), PilotHandler(), HTTPCookieProcessor(jar)), jar


def request(client, path, body=None):
    assert path.startswith("/api/v1/")
    headers = {
        "Origin": BASE,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    req = Request(
        BASE + path,
        data=None if body is None else json.dumps(body).encode(),
        headers=headers,
    )
    try:
        with client.open(req, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, None


def percentile(values, fraction):
    return round(sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)], 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=6, choices=range(1, 21))
    args = parser.parse_args()
    container = command([*COMPOSE, "ps", "-q", "api"])
    assert (
        container
        and command(
            [
                "docker",
                "inspect",
                container,
                "--format",
                '{{ index .Config.Labels "com.docker.compose.project" }}',
            ]
        )
        == "insighthr-phase15d-acceptance"
    )
    initial = probe()
    worker = command([*COMPOSE, "ps", "-q", "reminders"])
    assert (
        worker
        and command(
            [
                "docker",
                "inspect",
                worker,
                "--format",
                "{{.State.Status}} {{.State.Health.Status}}",
            ]
        )
        == "running healthy"
    ), "Pilot reminder worker must be healthy for this baseline"
    sessions, clients = {}, {}
    for role, account in (
        ("hr", "hr"),
        ("manager", "care.manager"),
        ("large_manager", "tech.manager"),
        ("employee", "care01"),
        ("other", "tech01"),
        ("admin", "admin"),
    ):
        client, jar = opener()
        status, _ = request(
            client,
            "/api/v1/auth/login",
            {"email": f"{account}.pilot@example.com", "password": "1"},
        )
        assert status == 200, f"Pilot login failed for {role}"
        sessions[role], clients[role] = tuple(jar), client

    def get(role, path, expected=200):
        status, data = request(clients[role], path)
        assert status == expected, (
            f"Pilot scope/request mismatch: {role}, HTTP {status}"
        )
        return data

    work = get("employee", "/api/v1/work-management/items")["items"][0]
    plan_id = work["plan_id"]
    other = get("other", "/api/v1/work-management/items")["items"][0]["plan_id"]
    pages = [get("hr", f"/api/v1/employees?page={page}") for page in (1, 2, 3)]
    assert all(page["total"] == 60 and len(page["items"]) == 20 for page in pages)
    assert len({row["id"] for page in pages for row in page["items"]}) == 60
    for role in ("manager", "employee"):
        get(role, f"/api/v1/work-management/plans/{other}", 404)
    get("hr", f"/api/v1/progress/plans/{plan_id}/goals", 404)
    get("admin", "/api/v1/employees", 403)
    cases = [
        ("hr", "employees/page1", "/api/v1/employees?page=1"),
        ("hr", "employees/page3", "/api/v1/employees?page=3"),
        ("hr", "participants", "/api/v1/work-management/participants"),
        ("hr", "dashboard", "/api/v1/dashboard"),
        ("manager", "items", "/api/v1/work-management/items"),
        ("manager", "participants", "/api/v1/work-management/participants"),
        ("manager", "tasks", "/api/v1/notifications/tasks"),
        ("large_manager", "items", "/api/v1/work-management/items"),
        ("large_manager", "participants", "/api/v1/work-management/participants"),
        ("employee", "items", "/api/v1/work-management/items"),
        ("employee", "goals", f"/api/v1/progress/plans/{plan_id}/goals"),
        ("employee", "checkins", f"/api/v1/checkins?plan_id={plan_id}"),
        ("employee", "notifications", "/api/v1/notifications"),
        ("employee", "tasks", "/api/v1/notifications/tasks"),
    ]
    for role, _, path in cases:
        get(role, path)
    before = probe()
    assert initial["tables"] == before["tables"], "Setup changed business rows"
    runs = []
    for concurrency in (1, 4, 8):
        local = threading.local()

        def measure(case, local=local):
            role, label, path = case
            if not hasattr(local, "clients"):
                local.clients = {}
            if role not in local.clients:
                local.clients[role] = opener(sessions[role])[0]
            started = time.perf_counter()
            try:
                status, _ = request(local.clients[role], path)
                error = None
            except (OSError, ValueError, HTTPException) as exception:
                status, error = 0, type(exception).__name__
            return {
                "role": role,
                "route": label,
                "status": status,
                "error": error,
                "ms": (time.perf_counter() - started) * 1000,
            }

        started = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            samples = list(pool.map(measure, cases * args.rounds))
        elapsed = time.perf_counter() - started
        values = [sample["ms"] for sample in samples]
        groups = {}
        for role, label, _ in cases:
            key = f"{role}/{label}"
            group = [
                s["ms"] for s in samples if s["role"] == role and s["route"] == label
            ]
            groups[key] = {
                "n": len(group),
                "p50_ms": percentile(group, 0.5),
                "p95_ms": percentile(group, 0.95),
            }
        runs.append(
            {
                "concurrency": concurrency,
                "requests": len(samples),
                "p50_ms": percentile(values, 0.5),
                "p95_ms": percentile(values, 0.95),
                "p99_ms": percentile(values, 0.99),
                "max_ms": round(max(values), 2),
                "requests_per_second": round(len(samples) / elapsed, 2),
                "routes": groups,
                "errors": [s for s in samples if s["status"] != 200],
            }
        )
    after = probe()
    assert after == before, "Business data changed during GET load"
    memory = int(command(["docker", "info", "--format", "{{.MemTotal}} "]).strip())
    report = {
        "time_utc": datetime.now(UTC).isoformat(),
        "source_sha": command(["git", "rev-parse", "HEAD"]),
        "benchmark_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "host": platform.platform(),
        "docker_memory_bytes": memory,
        "docker_cpus": int(command(["docker", "info", "--format", "{{.NCPU}}"])),
        "running_containers": len(command(["docker", "ps", "-q"]).splitlines()),
        "schema": before["head"],
        "profiles": 60,
        "departments": 8,
        "participants": 52,
        "scope_denials_passed": 4,
        "method": "real HTTP through Next.js proxy; nearest-rank percentiles; client queue wait excluded",
        "transport": "IPv4 loopback, localhost origin/cookies, no system proxy or IPv6 fallback",
        "warmup_and_login_excluded": True,
        "business_tables_preserved": len(before["tables"]),
        "business_fingerprint": hashlib.sha256(
            json.dumps(before["tables"], sort_keys=True).encode()
        ).hexdigest(),
        "fixture_counts": {
            name: before["tables"][name]["count"]
            for name in (
                "employees",
                "work_plans",
                "work_items",
                "measurements",
                "feedback_assignments",
                "manager_handovers",
            )
        },
        "background_reminders": "running independently; auth/audit/notifications excluded from business fingerprints",
        "provider_calls": 0,
        "runs": runs,
        "target_passed": not any(run["errors"] for run in runs)
        and runs[-1]["p95_ms"] <= 1500,
    }
    out = ROOT / ".superpowers/phase15d"
    out.mkdir(parents=True, exist_ok=True)
    (out / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "target_passed": report["target_passed"],
                "runs": [
                    {
                        k: run[k]
                        for k in (
                            "concurrency",
                            "requests",
                            "p50_ms",
                            "p95_ms",
                            "requests_per_second",
                        )
                    }
                    for run in runs
                ],
            }
        )
    )
    if not report["target_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
