from __future__ import annotations

from typing import Any
from uuid import uuid4

from conftest import ApiWorld


def assert_error_envelope(
    response_json: dict[str, Any],
    *,
    expected_code: str | None = None,
    headers: Any = None,
) -> None:
    assert set(response_json.keys()) == {"error", "request_id"}
    assert isinstance(response_json["request_id"], str)
    assert len(response_json["request_id"]) >= 8

    error = response_json["error"]
    assert set(error.keys()) == {"code", "message", "details"}
    assert isinstance(error["code"], str) and error["code"]
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], list)
    if expected_code is not None:
        assert error["code"] == expected_code

    if headers is not None:
        assert headers.get("x-request-id") == response_json["request_id"]
        assert headers.get("cache-control") == "no-store"
        assert headers.get("x-content-type-options") == "nosniff"
        assert headers.get("x-frame-options") == "DENY"


def test_401_error_envelope_unauthenticated_and_bad_webhook_signature(
    api_world: ApiWorld,
) -> None:
    anon = api_world.anon_client()

    r_me = anon.get("/api/v1/auth/me")
    assert r_me.status_code == 401
    assert_error_envelope(
        r_me.json(), expected_code="authentication_required", headers=r_me.headers
    )

    r_risk = anon.get("/api/v1/intelligence/risk")
    assert r_risk.status_code == 401
    assert_error_envelope(
        r_risk.json(), expected_code="authentication_required", headers=r_risk.headers
    )

    r_hook = anon.post(
        "/api/v1/ingestion/webhooks/github",
        content=b"{}",
        headers={"X-Hub-Signature-256": "sha256=invalid"},
    )
    assert r_hook.status_code == 401
    assert_error_envelope(r_hook.json(), headers=r_hook.headers)


def test_403_error_envelope_forbidden_origin_and_csrf(api_world: ApiWorld) -> None:
    emp = api_world.login_client("employee")
    r_forbidden = emp.get("/api/v1/users")
    assert r_forbidden.status_code == 403
    assert_error_envelope(
        r_forbidden.json(), expected_code="forbidden", headers=r_forbidden.headers
    )

    hr = api_world.login_client("hr")
    r_origin = hr.post(
        "/api/v1/ingestion/simulate-sync",
        json={},
        headers={"Origin": "https://evil.example", "X-CSRF-Token": hr.headers["X-CSRF-Token"]},
    )
    assert r_origin.status_code == 403
    assert_error_envelope(
        r_origin.json(), expected_code="origin_not_allowed", headers=r_origin.headers
    )

    r_csrf = hr.post(
        "/api/v1/ingestion/simulate-sync",
        json={},
        headers={"Origin": "http://testserver", "X-CSRF-Token": "wrong-csrf-token"},
    )
    assert r_csrf.status_code == 403
    assert_error_envelope(r_csrf.json(), expected_code="csrf_failed", headers=r_csrf.headers)


def test_404_error_envelope_unknown_route_and_missing_domain_resource(
    api_world: ApiWorld,
) -> None:
    hr = api_world.login_client("hr")

    r_route = hr.get("/api/v1/non-existent-contract-route")
    assert r_route.status_code == 404
    assert_error_envelope(r_route.json(), expected_code="not_found", headers=r_route.headers)

    missing_id = uuid4()
    r_cycle = hr.get(f"/api/v1/review-cycles/{missing_id}")
    assert r_cycle.status_code == 404
    assert_error_envelope(r_cycle.json(), headers=r_cycle.headers)

    r_risk = hr.get(f"/api/v1/intelligence/risk?cycle_id={missing_id}")
    assert r_risk.status_code == 404
    assert_error_envelope(r_risk.json(), headers=r_risk.headers)


def test_422_error_envelope_validation_details(api_world: ApiWorld) -> None:
    hr = api_world.login_client("hr")

    r_rag = hr.post("/api/v1/intelligence/rag/query", json={"query": ""})
    assert r_rag.status_code == 422
    body = r_rag.json()
    assert_error_envelope(body, expected_code="validation_error", headers=r_rag.headers)
    assert len(body["error"]["details"]) >= 1
    assert {"location", "message", "type"}.issubset(body["error"]["details"][0].keys())

    r_login = api_world.anon_client().post("/api/v1/auth/login", json={"email": "bad"})
    assert r_login.status_code == 422
    assert_error_envelope(r_login.json(), expected_code="validation_error", headers=r_login.headers)


def test_409_error_envelope_version_and_uniqueness_conflicts(api_world: ApiWorld) -> None:
    hr = api_world.login_client("hr")

    r_version = hr.patch(
        f"/api/v1/review-cycles/{api_world.draft_cycle_id}",
        json={
            "expected_version": api_world.draft_cycle_version + 99,
            "name": "Conflicting Update",
        },
    )
    assert r_version.status_code == 409
    assert_error_envelope(r_version.json(), headers=r_version.headers)

    r_dup_dept = hr.post(
        "/api/v1/departments",
        json={"code": "TECH-API", "name": "Duplicate Code"},
    )
    assert r_dup_dept.status_code == 409
    assert_error_envelope(r_dup_dept.json(), headers=r_dup_dept.headers)
