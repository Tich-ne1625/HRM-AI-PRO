from __future__ import annotations

import hashlib
import hmac
import json

from conftest import TEST_PASSWORD, ApiWorld


def _sign_github(secret: str, raw_body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def test_same_origin_and_referer_enforcement_on_state_changing_endpoints(
    api_world: ApiWorld,
) -> None:
    anon = api_world.anon_client()
    login_body = {"email": api_world.users["employee"]["email"], "password": TEST_PASSWORD}

    # Missing Origin (even with matching Referer) must fail closed with 403 origin_not_allowed
    no_origin = anon.post(
        "/api/v1/auth/login",
        json=login_body,
        headers={"Origin": "", "Referer": "http://testserver/login"},
    )
    assert no_origin.status_code == 403
    assert no_origin.json()["error"]["code"] == "origin_not_allowed"

    # Cross-site Origin must fail with 403 origin_not_allowed
    bad_origin = anon.post(
        "/api/v1/auth/login",
        json=login_body,
        headers={"Origin": "https://attacker.example", "Referer": "http://testserver/login"},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["error"]["code"] == "origin_not_allowed"

    # Exact WEB_ORIGIN succeeds
    ok = anon.post("/api/v1/auth/login", json=login_body, headers={"Origin": "http://testserver"})
    assert ok.status_code == 200


def test_csrf_double_submit_and_session_binding_enforcement(api_world: ApiWorld) -> None:
    hr = api_world.login_client("hr")
    valid_csrf = hr.headers["X-CSRF-Token"]

    # Missing X-CSRF-Token header -> 403 csrf_failed
    hr.headers.pop("X-CSRF-Token", None)
    missing_hdr = hr.post("/api/v1/intelligence/rag/query", json={"query": "KPI"})
    assert missing_hdr.status_code == 403
    assert missing_hdr.json()["error"]["code"] == "csrf_failed"

    # Mismatched X-CSRF-Token header -> 403 csrf_failed
    hr.headers["X-CSRF-Token"] = "tampered-csrf-value"
    bad_hdr = hr.post("/api/v1/intelligence/rag/query", json={"query": "KPI"})
    assert bad_hdr.status_code == 403
    assert bad_hdr.json()["error"]["code"] == "csrf_failed"

    # Missing CSRF cookie even when header is set -> 403 csrf_failed
    saved_csrf_cookie = hr.cookies.get("insighthr_csrf")
    hr.cookies.delete("insighthr_csrf")
    hr.headers["X-CSRF-Token"] = valid_csrf
    no_cookie = hr.post("/api/v1/intelligence/rag/query", json={"query": "KPI"})
    assert no_cookie.status_code == 403
    assert no_cookie.json()["error"]["code"] == "csrf_failed"

    # Restoring both matching cookie + header -> 200
    assert saved_csrf_cookie is not None
    hr.cookies.set("insighthr_csrf", saved_csrf_cookie)
    valid_req = hr.post("/api/v1/intelligence/rag/query", json={"query": "KPI"})
    assert valid_req.status_code == 200


def test_github_webhook_hmac_sha256_enforcement_and_idempotency(
    api_world: ApiWorld,
) -> None:
    anon = api_world.anon_client()
    payload = {
        "action": "closed",
        "repository": {"full_name": "insighthr/hrm-ai"},
        "sender": {"login": "employee.api"},
        "pull_request": {
            "number": 108,
            "title": "API Contract Webhook Delivery",
            "merged": True,
            "html_url": "https://github.com/insighthr/hrm-ai/pull/108",
            "user": {"login": "employee.api", "email": api_world.users["employee"]["email"]},
        },
        "kpi_code": "KPI-DELIVERY",
    }
    raw_body = json.dumps(payload).encode("utf-8")

    # Missing signature -> 401
    r_missing = anon.post("/api/v1/ingestion/webhooks/github", content=raw_body)
    assert r_missing.status_code == 401

    # Invalid algorithm prefix -> 401
    r_prefix = anon.post(
        "/api/v1/ingestion/webhooks/github",
        content=raw_body,
        headers={"X-Hub-Signature-256": "md5=deadbeef"},
    )
    assert r_prefix.status_code == 401

    # Tampered body with signature computed over original body -> 401
    tampered_body = json.dumps({**payload, "kpi_code": "KPI-TAMPERED"}).encode("utf-8")
    r_tampered = anon.post(
        "/api/v1/ingestion/webhooks/github",
        content=tampered_body,
        headers={"X-Hub-Signature-256": _sign_github(api_world.webhook_secret, raw_body)},
    )
    assert r_tampered.status_code == 401

    # Valid HMAC-SHA256 signature -> 200 Processed
    valid_headers = {
        "X-Hub-Signature-256": _sign_github(api_world.webhook_secret, raw_body),
        "X-GitHub-Delivery": "api-contract-delivery-108",
        "X-GitHub-Event": "pull_request",
        "Content-Type": "application/json",
    }
    r_valid = anon.post(
        "/api/v1/ingestion/webhooks/github", content=raw_body, headers=valid_headers
    )
    assert r_valid.status_code == 200, r_valid.text
    first = r_valid.json()
    assert first["source_type"] == "github_webhook"
    assert first["duplicate"] is False
    assert first["status"] == "PROCESSED"
    assert first["records_processed"] >= 1

    # Replay with same X-GitHub-Delivery -> idempotent 200
    r_replay = anon.post(
        "/api/v1/ingestion/webhooks/github", content=raw_body, headers=valid_headers
    )
    assert r_replay.status_code == 200
    assert r_replay.json()["duplicate"] is True
    assert r_replay.json()["event_id"] == first["event_id"]
