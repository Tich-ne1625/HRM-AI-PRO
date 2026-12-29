from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
from datetime import date, datetime

import pytest
from openpyxl import Workbook  # type: ignore[import-untyped]
from pydantic import ValidationError

from app.modules.ingestion.engine import (
    BatchMeasurementRow,
    build_simulated_telemetry,
    canonical_source_key,
    compute_payload_hash,
    deduplicate_rows,
    detect_zscore_anomalies,
    extract_upload_payload,
    parse_github_webhook,
    parse_tabular_bytes,
    verify_github_signature,
)
from app.modules.ingestion.schemas import BatchRowInput


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_verify_github_signature_valid_and_invalid() -> None:
    body = b'{"action":"closed"}'
    secret = "test-secret"
    sig = _sign(secret, body)

    assert verify_github_signature(secret, body, sig) is True
    assert verify_github_signature(secret, body, "sha256=deadbeef") is False
    assert verify_github_signature(secret, body, "invalid-prefix") is False
    assert verify_github_signature(secret, body, None) is False
    assert verify_github_signature("", body, sig) is False
    assert verify_github_signature(secret, b'{"action":"opened"}', sig) is False
    assert len(compute_payload_hash(body)) == 64


def test_canonical_source_key_normalizes_and_rejects_invalid() -> None:
    assert canonical_source_key("  GitHub:PR:1  ") == "github:pr:1"
    with pytest.raises(ValueError, match="Invalid source key"):
        canonical_source_key("   ")
    with pytest.raises(ValueError, match="Invalid source key"):
        canonical_source_key("a" * 121)
    with pytest.raises(ValueError, match="Invalid source key"):
        canonical_source_key("bad\x00key")


def test_parse_github_webhook_pull_request_issue_push_and_unsupported() -> None:
    pr_event = parse_github_webhook(
        "pull_request",
        {
            "action": "closed",
            "repository": {"full_name": "insighthr/core"},
            "sender": {"login": "an"},
            "pull_request": {
                "number": 42,
                "title": "[NV-AN] Tối ưu truy vấn",
                "body": "Merged PR",
                "merged": True,
                "html_url": "https://github.com/insighthr/core/pull/42",
                "user": {"login": "an", "email": "an.demo@example.com"},
            },
            "kpi_code": "kpi-delivery",
        },
    )
    assert pr_event is not None
    assert pr_event.employee_code_hint == "NV-AN"
    assert pr_event.kpi_code_hint == "KPI-DELIVERY"
    assert pr_event.metric_delta == 1.0
    assert pr_event.source_ref == "github:pr:insighthr/core:42"

    pr_open = parse_github_webhook(
        "pull_request",
        {
            "action": "opened",
            "pull_request": {"number": 43, "title": "WIP", "merged": False},
        },
    )
    assert pr_open is not None
    assert pr_open.metric_delta == 0.0

    issue_event = parse_github_webhook(
        "issues",
        {
            "action": "closed",
            "repository": {"name": "core"},
            "issue": {
                "number": 7,
                "title": "Fix bug for NV-BINH",
                "html_url": "https://github.com/org/core/issues/7",
                "user": {"login": "binh"},
            },
        },
    )
    assert issue_event is not None
    assert issue_event.employee_code_hint == "NV-BINH"
    assert issue_event.metric_delta == 1.0

    push_event = parse_github_webhook(
        "push",
        {
            "after": "abcdef1234567890",
            "repository": {"full_name": "insighthr/core"},
            "pusher": {"name": "dung", "email": "dung.demo@example.com"},
            "head_commit": {"message": "feat: add tests", "url": "https://github.com/c/1"},
            "commits": [{"id": "1"}, {"id": "2"}],
        },
    )
    assert push_event is not None
    assert push_event.author_login == "dung"
    assert push_event.metric_delta == 2.0

    assert parse_github_webhook("ping", {"zen": "keep it logically awesome"}) is None


def test_extract_upload_payload_multipart_json_and_raw() -> None:
    boundary = "----TestBoundary123"
    multipart_body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="idempotency_key"\r\n\r\n'
        "batch-key-1\r\n"
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="metrics.csv"\r\n'
        "Content-Type: text/csv\r\n\r\n"
        "employee_code,kpi_code,period_date,value\nNV-AN,KPI-DELIVERY,2026-12-01,5\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    name, data, idem, rows = extract_upload_payload(
        f"multipart/form-data; boundary={boundary}", multipart_body
    )
    assert name == "metrics.csv"
    assert b"NV-AN" in data
    assert idem == "batch-key-1"
    assert rows is None

    missing_file_payload = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="foo"\r\n\r\n'
        f"bar\r\n--{boundary}--\r\n"
    ).encode()
    with pytest.raises(ValueError, match="must include a file field"):
        extract_upload_payload(
            f"multipart/form-data; boundary={boundary}",
            missing_file_payload,
        )
    with pytest.raises(ValueError, match="Invalid multipart"):
        extract_upload_payload("multipart/form-data", b"not-multipart")

    raw_sample = b"employee_code,kpi_code,period_date,value\nNV-AN,KPI-DELIVERY,2026-12-01,3"
    csv_b64 = base64.b64encode(raw_sample).decode()
    name_j, data_j, idem_j, rows_j = extract_upload_payload(
        "application/json",
        json.dumps(
            {
                "filename": "b64.csv",
                "content_base64": csv_b64,
                "idempotency_key": "k2",
            }
        ).encode(),
    )
    assert name_j == "b64.csv"
    assert b"NV-AN" in data_j
    assert idem_j == "k2"
    assert rows_j is None

    _, data_text, _, _ = extract_upload_payload(
        "application/json",
        json.dumps({"csv_text": raw_sample.decode()}).encode(),
    )
    assert b"NV-AN" in data_text

    _, _, _, direct_rows = extract_upload_payload(
        "application/json",
        json.dumps({"rows": [{"employee_code": "NV-AN"}]}).encode(),
    )
    assert direct_rows == [{"employee_code": "NV-AN"}]

    with pytest.raises(ValueError, match="must be an object"):
        extract_upload_payload("application/json", b"[]")
    with pytest.raises(ValueError, match="requires rows"):
        extract_upload_payload("application/json", b"{}")

    raw_name, raw_data, _, _ = extract_upload_payload("text/csv", b"a,b\n1,2", "custom.csv")
    assert raw_name == "custom.csv"
    assert raw_data == b"a,b\n1,2"


def test_parse_tabular_bytes_csv_and_xlsx() -> None:
    csv_bytes = (
        "\ufeffEmployee Code,KPI Code,Period Date,Value,Note\n"
        "NV-AN,KPI-DELIVERY,2026-12-01,4,Sprint 1\n"
        ",,,,\n"
    ).encode("utf-8")
    parsed_csv = parse_tabular_bytes("upload.csv", csv_bytes)
    assert len(parsed_csv) == 1
    assert parsed_csv[0][0] == 2
    assert parsed_csv[0][1]["employee_code"] == "NV-AN"

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["employee_code", "kpi_code", "period_date", "value"])
    ws.append(["NV-BINH", "KPI-DELIVERY", date(2026, 12, 2), 6])
    buf = io.BytesIO()
    wb.save(buf)
    parsed_xlsx = parse_tabular_bytes("metrics.xlsx", buf.getvalue())
    assert len(parsed_xlsx) == 1
    assert parsed_xlsx[0][1]["employee_code"] == "NV-BINH"
    assert parsed_xlsx[0][1]["period_date"] == "2026-12-02"
    assert parsed_xlsx[0][1]["value"] == 6

    # Empty CSV header
    with pytest.raises(ValueError, match="no header row"):
        parse_tabular_bytes("noheader.csv", b"\n")

    # XLSX with blank rows, datetime cell, and empty column header
    wb2 = Workbook()
    ws2 = wb2.active
    assert ws2 is not None
    ws2.append(["employee_code", "kpi_code", "period_date", "value", None])
    ws2.append([None, None, None, None, None])
    ws2.append(["NV-AN", "KPI-DELIVERY", date(2026, 12, 3), 7, "ignored"])
    ws2.append(["NV-AN", "KPI-DELIVERY", datetime(2026, 12, 4, 10, 0), 8, ""])
    buf2 = io.BytesIO()
    wb2.save(buf2)
    parsed_xlsx2 = parse_tabular_bytes("metrics2.xlsx", buf2.getvalue())
    assert len(parsed_xlsx2) == 2
    assert parsed_xlsx2[1][1]["period_date"] == "2026-12-04"

    # XLSX with no data rows
    wb_empty = Workbook()
    ws_empty = wb_empty.active
    assert ws_empty is not None
    ws_empty.append(["employee_code", "kpi_code", "period_date", "value"])
    buf_empty = io.BytesIO()
    wb_empty.save(buf_empty)
    with pytest.raises(ValueError, match="no data rows"):
        parse_tabular_bytes("empty_rows.xlsx", buf_empty.getvalue())

    with pytest.raises(ValueError, match="empty"):
        parse_tabular_bytes("empty.csv", b"")
    with pytest.raises(ValueError, match="UTF-8"):
        parse_tabular_bytes("bad.csv", b"\xff\xfe\x00")
    with pytest.raises(ValueError, match="Missing required columns"):
        parse_tabular_bytes("bad.csv", b"employee_code,value\nNV-AN,1")
    with pytest.raises(ValueError, match="no data rows"):
        parse_tabular_bytes("nodata.csv", b"employee_code,kpi_code,period_date,value\n")
    with pytest.raises(ValueError, match="Invalid XLSX"):
        parse_tabular_bytes("bad.xlsx", b"not-a-zip")
    with pytest.raises(ValueError, match="Unsupported file format"):
        parse_tabular_bytes("legacy.xls", b"old-format")


def test_deduplicate_and_zscore_anomaly_detection() -> None:
    d1 = date(2026, 12, 1)
    d2 = date(2026, 12, 2)
    rows = [
        BatchMeasurementRow(1, "NV-AN", "KPI-DELIVERY", d1, 3.0, "k1"),
        BatchMeasurementRow(2, "NV-AN", "KPI-DELIVERY", d1, 9.0, "k2"),  # duplicate key
        BatchMeasurementRow(3, "NV-BINH", "KPI-DELIVERY", d1, 2.0, "k3"),
        BatchMeasurementRow(4, "NV-DUNG", "KPI-DELIVERY", d1, 3.0, "k4"),
        BatchMeasurementRow(5, "NV-HA", "KPI-DELIVERY", d1, 2.0, "k5"),
        BatchMeasurementRow(6, "NV-LINH", "KPI-DELIVERY", d1, 3.0, "k6"),
        BatchMeasurementRow(7, "NV-CHI", "KPI-DELIVERY", d1, 3.0, "k7"),
        BatchMeasurementRow(8, "NV-NAM", "KPI-DELIVERY", d1, 2.0, "k8"),
        BatchMeasurementRow(9, "NV-AN", "KPI-DELIVERY", d2, 3.0, "k9"),
        BatchMeasurementRow(10, "NV-BINH", "KPI-DELIVERY", d2, 150.0, "k10"),  # outlier |z| > 2.5
    ]
    deduped, skipped = deduplicate_rows(rows)
    assert skipped == 1
    assert len(deduped) == 9

    valid, anomalies = detect_zscore_anomalies(deduped, threshold=2.5)
    assert len(anomalies) == 1
    assert anomalies[0].employee_code == "NV-BINH"
    assert anomalies[0].value == 150.0
    assert abs(anomalies[0].z_score) > 2.5
    assert len(valid) == 8

    # Constant values should not raise ZeroDivisionError
    const_rows = [
        BatchMeasurementRow(i, f"NV-{i}", "KPI-SLA", d1, 90.0, f"c{i}") for i in range(1, 5)
    ]
    const_valid, const_anomalies = detect_zscore_anomalies(const_rows)
    assert len(const_valid) == 4
    assert const_anomalies == []
    assert detect_zscore_anomalies([]) == ([], [])


def test_build_simulated_telemetry_and_schema_validation() -> None:
    assert build_simulated_telemetry([], run_tag="r1", reference_date=date(2026, 12, 10)) == []
    sim_rows = build_simulated_telemetry(
        [("NV-AN", "KPI-DELIVERY"), ("NV-BINH", "KPI-DELIVERY")],
        run_tag="r1",
        reference_date=date(2026, 12, 10),
        include_anomaly=True,
    )
    assert len(sim_rows) == 11
    deduped, skipped = deduplicate_rows(sim_rows)
    assert skipped == 0
    valid, anomalies = detect_zscore_anomalies(deduped)
    assert len(valid) == 10
    assert len(anomalies) == 1

    with pytest.raises(ValidationError):
        BatchRowInput(
            employee_code="   ",
            kpi_code="KPI-DELIVERY",
            period_date=date(2026, 12, 1),
            value=1.0,
        )
    with pytest.raises(ValidationError):
        BatchRowInput(
            employee_code="NV-AN",
            kpi_code="KPI-DELIVERY",
            period_date=date(2026, 12, 1),
            value=float("nan"),
        )
