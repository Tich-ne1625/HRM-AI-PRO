from __future__ import annotations

from datetime import UTC, datetime

import pytest
from conftest import ApiWorld


@pytest.fixture(scope="module")
def role_clients(api_world: ApiWorld) -> dict[str, object]:
    return {
        "admin": api_world.login_client("admin"),
        "hr": api_world.login_client("hr"),
        "manager": api_world.login_client("manager"),
        "employee": api_world.login_client("employee"),
        "anon": api_world.anon_client(),
    }


@pytest.mark.parametrize(
    ("method", "path", "payload", "expected"),
    [
        # Users management (ADMIN only)
        (
            "get",
            "/api/v1/users",
            None,
            {"admin": 200, "hr": 403, "manager": 403, "employee": 403, "anon": 401},
        ),
        # Review cycles (HR/MANAGER/EMPLOYEE read, ADMIN forbidden)
        (
            "get",
            "/api/v1/review-cycles",
            None,
            {"admin": 403, "hr": 200, "manager": 200, "employee": 200, "anon": 401},
        ),
        # Work management participants (scoped by role: ADMIN sees 0, HR/MGR/EMP see >= 1)
        (
            "get",
            "/api/v1/work-management/participants",
            None,
            {"admin": 200, "hr": 200, "manager": 200, "employee": 200, "anon": 401},
        ),
        # Work management KPI definitions (MANAGER only)
        (
            "get",
            "/api/v1/work-management/definitions",
            None,
            {"admin": 403, "hr": 403, "manager": 200, "employee": 403, "anon": 401},
        ),
        # Ingestion events & simulate-sync (HR & MANAGER only)
        (
            "get",
            "/api/v1/ingestion/events",
            None,
            {"admin": 403, "hr": 200, "manager": 200, "employee": 403, "anon": 401},
        ),
        (
            "post",
            "/api/v1/ingestion/simulate-sync",
            {"include_anomaly": False},
            {"admin": 403, "hr": 200, "manager": 200, "employee": 403, "anon": 401},
        ),
        # Intelligence risk & ML metrics (All 4 authenticated roles)
        (
            "get",
            "/api/v1/intelligence/risk",
            None,
            {"admin": 200, "hr": 200, "manager": 200, "employee": 200, "anon": 401},
        ),
        (
            "get",
            "/api/v1/intelligence/ml/metrics",
            None,
            {"admin": 200, "hr": 200, "manager": 200, "employee": 200, "anon": 401},
        ),
        # Intelligence RAG reindex (HR/MANAGER/ADMIN, EMPLOYEE forbidden)
        (
            "post",
            "/api/v1/intelligence/rag/reindex",
            {},
            {"admin": 200, "hr": 200, "manager": 200, "employee": 403, "anon": 401},
        ),
        # Intelligence RAG query (All 4 authenticated roles)
        (
            "post",
            "/api/v1/intelligence/rag/query",
            {"query": "Delivery QA", "limit": 3},
            {"admin": 200, "hr": 200, "manager": 200, "employee": 200, "anon": 401},
        ),
        # Demo status (public) & reset (forbidden outside development)
        (
            "get",
            "/api/v1/demo/status",
            None,
            {"admin": 200, "hr": 200, "manager": 200, "employee": 200, "anon": 200},
        ),
        (
            "post",
            "/api/v1/demo/reset",
            {},
            {"admin": 403, "hr": 403, "manager": 403, "employee": 403, "anon": 403},
        ),
    ],
)
def test_4_role_rbac_matrix_across_critical_endpoints(
    role_clients: dict[str, object],
    method: str,
    path: str,
    payload: dict[str, object] | None,
    expected: dict[str, int],
) -> None:
    for role, status_code in expected.items():
        client = role_clients[role]
        request_fn = getattr(client, method)
        response = request_fn(path) if payload is None else request_fn(path, json=payload)
        assert response.status_code == status_code, (
            f"{method.upper()} {path} as {role}: expected {status_code}, "
            f"got {response.status_code} ({response.text})"
        )


def test_4_role_rbac_matrix_for_cycle_write_and_demo_endpoints(
    api_world: ApiWorld, role_clients: dict[str, object]
) -> None:
    # Review-cycles POST is HR-only
    cycle_payload = {
        "name": "RBAC Unauthorized Cycle",
        "start_date": "2027-01-01",
        "end_date": "2027-03-31",
    }
    for role in ("admin", "manager", "employee"):
        resp = role_clients[role].post("/api/v1/review-cycles", json=cycle_payload)  # type: ignore[attr-defined]
        assert resp.status_code == 403

    # Work-management participants scoping: ADMIN sees 0, HR/MANAGER/EMPLOYEE see >= 1
    admin_client = role_clients["admin"]
    admin_parts = admin_client.get("/api/v1/work-management/participants")  # type: ignore[attr-defined]
    assert admin_parts.status_code == 200
    assert admin_parts.json()["total"] == 0
    for scoped_role in ("hr", "manager", "employee"):
        scoped_client = role_clients[scoped_role]
        scoped_parts = scoped_client.get(  # type: ignore[attr-defined]
            "/api/v1/work-management/participants"
        )
        assert scoped_parts.status_code == 200
        assert scoped_parts.json()["total"] >= 1

    # Batch upload CSV is HR & MANAGER only
    today = datetime.now(UTC).date().isoformat()
    csv_body = f"employee_code,kpi_code,period_date,value\nNV-EMP-API,KPI-DELIVERY,{today},1\n"
    csv_files = {"file": ("rbac.csv", csv_body.encode("utf-8"), "text/csv")}
    for role, expected_status in (
        ("admin", 403),
        ("employee", 403),
        ("hr", 200),
        ("manager", 200),
    ):
        resp = role_clients[role].post("/api/v1/ingestion/batch-upload", files=csv_files)  # type: ignore[attr-defined]
        assert resp.status_code == expected_status, resp.text

    # Demo advance-cycle is HR & MANAGER only
    for role, expected_status in (
        ("admin", 403),
        ("employee", 403),
        ("hr", 200),
        ("manager", 200),
    ):
        resp = role_clients[role].post(  # type: ignore[attr-defined]
            f"/api/v1/demo/advance-cycle/{api_world.active_cycle_id}",
            json={"stage": "RESET_SCHEDULE"},
        )
        assert resp.status_code == expected_status, resp.text

    # Demo switch works for a valid seeded account
    anon = api_world.anon_client()
    switched = anon.post(
        "/api/v1/demo/switch",
        json={"email": api_world.users["employee"]["email"]},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["role"] == "EMPLOYEE"

    # Intelligence risk enforces role-specific scope_applied
    for role, expected_scope in (
        ("admin", "ALL"),
        ("hr", "ALL"),
        ("manager", "TEAM"),
        ("employee", "SELF"),
    ):
        risk_resp = role_clients[role].get("/api/v1/intelligence/risk")  # type: ignore[attr-defined]
        assert risk_resp.status_code == 200
        assert risk_resp.json()["scope_applied"] == expected_scope
