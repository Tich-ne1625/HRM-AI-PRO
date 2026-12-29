from __future__ import annotations

import pytest
from conftest import ApiWorld

EXPECTED_PATH_PREFIXES = {
    "auth": "/api/v1/auth/",
    "users": "/api/v1/users",
    "organization_departments": "/api/v1/departments",
    "organization_positions": "/api/v1/positions",
    "employees": "/api/v1/employees",
    "kpis": "/api/v1/kpis",
    "review-cycles": "/api/v1/review-cycles",
    "work-management": "/api/v1/work-management/",
    "progress": "/api/v1/progress/",
    "checkins": "/api/v1/checkins",
    "feedback": "/api/v1/feedback",
    "performance": "/api/v1/performance/",
    "ai-reports": "/api/v1/ai-reports",
    "coaching": "/api/v1/coaching/",
    "review-settlement": "/api/v1/settlements/",
    "ingestion": "/api/v1/ingestion/",
    "intelligence": "/api/v1/intelligence/",
    "demo": "/api/v1/demo/",
}

EXPECTED_TAGS = {
    "auth",
    "users",
    "organization",
    "employees",
    "kpis",
    "review-cycles",
    "work-management",
    "progress",
    "feedback",
    "performance",
    "ai-analysis",
    "coaching",
    "continuous settlement",
    "ingestion",
    "intelligence",
    "demo",
}


def test_openapi_schema_exposes_all_domain_paths_and_metadata(api_world: ApiWorld) -> None:
    client = api_world.anon_client()
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()

    assert str(schema["openapi"]).startswith("3.")
    assert schema["info"]["title"]
    assert "schemas" in schema["components"]

    paths = schema["paths"]
    assert "/health/live" in paths
    assert "/health/ready" in paths

    for group_name, prefix in EXPECTED_PATH_PREFIXES.items():
        matching = [path for path in paths if path.startswith(prefix)]
        assert matching, f"Missing OpenAPI routes for domain '{group_name}' ({prefix})"

    found_tags: set[str] = set()
    for path, methods in paths.items():
        for method_name, operation in methods.items():
            if method_name in {"parameters", "servers"}:
                continue
            assert operation.get("responses"), f"Missing responses for {method_name.upper()} {path}"
            if path.startswith("/api/v1/"):
                tags = operation.get("tags") or []
                assert tags, f"Missing OpenAPI tags on {method_name.upper()} {path}"
                found_tags.update(tags)
                assert operation.get("summary") or operation.get("operationId")

    assert EXPECTED_TAGS.issubset(found_tags)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/ingestion/events"),
        ("post", "/api/v1/ingestion/batch-upload"),
        ("post", "/api/v1/ingestion/simulate-sync"),
        ("post", "/api/v1/ingestion/webhooks/github"),
        ("get", "/api/v1/intelligence/risk"),
        ("get", "/api/v1/intelligence/ml/metrics"),
        ("post", "/api/v1/intelligence/rag/reindex"),
        ("post", "/api/v1/intelligence/rag/query"),
        ("get", "/api/v1/demo/status"),
        ("post", "/api/v1/demo/switch"),
    ],
)
def test_digital_tech_and_demo_endpoints_documented_in_openapi(
    api_world: ApiWorld, method: str, path: str
) -> None:
    schema = api_world.app.openapi()
    assert path in schema["paths"]
    assert method in schema["paths"][path]


def test_health_probes_return_200(api_world: ApiWorld) -> None:
    client = api_world.anon_client()
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
