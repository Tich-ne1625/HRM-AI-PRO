from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from email.parser import BytesParser
from email.policy import default as email_policy
from typing import Any

from openpyxl import load_workbook  # type: ignore[import-untyped]

EMPLOYEE_CODE_TAG_RE = re.compile(r"\b(NV-[A-Z0-9_-]{1,29})\b", re.IGNORECASE)
REQUIRED_TABULAR_COLUMNS = ("employee_code", "kpi_code", "period_date", "value")


@dataclass(frozen=True)
class GitHubTelemetryEvent:
    event_type: str
    action: str
    repository: str
    source_ref: str
    title: str
    summary: str
    url: str | None
    author_login: str | None
    author_email: str | None
    employee_code_hint: str | None
    kpi_code_hint: str | None
    metric_delta: float


@dataclass(frozen=True)
class BatchMeasurementRow:
    row_index: int
    employee_code: str
    kpi_code: str
    period_date: date
    value: float
    source_key: str
    note: str = ""


@dataclass(frozen=True)
class AnomalyDetection:
    row_index: int
    employee_code: str
    kpi_code: str
    period_date: date
    value: float
    z_score: float
    mean: float
    std: float
    reason: str


def compute_payload_hash(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def verify_github_signature(secret: str, body: bytes, signature_header: str | None) -> bool:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def canonical_source_key(value: str) -> str:
    result = unicodedata.normalize("NFKC", value).strip().casefold()
    if (
        not result
        or len(result) > 120
        or any(unicodedata.category(char).startswith("C") for char in result)
    ):
        raise ValueError("Invalid source key")
    return result


def parse_github_webhook(event_type: str, payload: dict[str, Any]) -> GitHubTelemetryEvent | None:
    repo_obj = payload.get("repository")
    repository = (
        str(repo_obj.get("full_name") or repo_obj.get("name") or "insighthr/repo")
        if isinstance(repo_obj, dict)
        else "insighthr/repo"
    )
    sender = payload.get("sender")
    sender_login = (
        str(sender.get("login"))
        if isinstance(sender, dict) and sender.get("login")
        else None
    )
    action = str(payload.get("action") or event_type)

    if event_type == "pull_request" and isinstance(payload.get("pull_request"), dict):
        pr = payload["pull_request"]
        pr_user = pr.get("user") if isinstance(pr.get("user"), dict) else {}
        login = str(pr_user.get("login") or sender_login or "").strip() or None
        email = str(pr_user.get("email") or "").strip() or None
        number = pr.get("number") or payload.get("number") or "0"
        title = str(pr.get("title") or f"Pull Request #{number}").strip()
        body_text = str(pr.get("body") or "").strip()
        merged = bool(pr.get("merged", False))
        url = str(pr.get("html_url")) if pr.get("html_url") else None
        source_ref = f"github:pr:{repository}:{number}"
        code_hint = _extract_employee_code_hint(
            payload.get("employee_code"), title, body_text
        )
        kpi_hint = _extract_kpi_code_hint(payload.get("kpi_code"))
        metric_delta = 1.0 if (action == "closed" and merged) else 0.0
        summary = f"GitHub PR #{number} ({'merged' if merged else action}): {title}"
        return GitHubTelemetryEvent(
            event_type=event_type,
            action=action,
            repository=repository,
            source_ref=source_ref,
            title=title,
            summary=summary,
            url=url,
            author_login=login,
            author_email=email,
            employee_code_hint=code_hint,
            kpi_code_hint=kpi_hint,
            metric_delta=metric_delta,
        )

    if event_type == "issues" and isinstance(payload.get("issue"), dict):
        issue = payload["issue"]
        issue_user = issue.get("user") if isinstance(issue.get("user"), dict) else {}
        login = str(issue_user.get("login") or sender_login or "").strip() or None
        email = str(issue_user.get("email") or "").strip() or None
        number = issue.get("number") or "0"
        title = str(issue.get("title") or f"Issue #{number}").strip()
        body_text = str(issue.get("body") or "").strip()
        url = str(issue.get("html_url")) if issue.get("html_url") else None
        source_ref = f"github:issue:{repository}:{number}"
        code_hint = _extract_employee_code_hint(
            payload.get("employee_code"), title, body_text
        )
        kpi_hint = _extract_kpi_code_hint(payload.get("kpi_code"))
        metric_delta = 1.0 if action == "closed" else 0.0
        summary = f"GitHub Issue #{number} ({action}): {title}"
        return GitHubTelemetryEvent(
            event_type=event_type,
            action=action,
            repository=repository,
            source_ref=source_ref,
            title=title,
            summary=summary,
            url=url,
            author_login=login,
            author_email=email,
            employee_code_hint=code_hint,
            kpi_code_hint=kpi_hint,
            metric_delta=metric_delta,
        )

    if event_type == "push":
        raw_pusher = payload.get("pusher")
        pusher: dict[str, Any] = raw_pusher if isinstance(raw_pusher, dict) else {}
        raw_head_commit = payload.get("head_commit")
        head_commit: dict[str, Any] = (
            raw_head_commit if isinstance(raw_head_commit, dict) else {}
        )
        raw_head_author = head_commit.get("author")
        head_author: dict[str, Any] = (
            raw_head_author if isinstance(raw_head_author, dict) else {}
        )
        login = (
            str(
                head_author.get("username")
                or pusher.get("name")
                or sender_login
                or ""
            ).strip()
            or None
        )
        email = (
            str(head_author.get("email") or pusher.get("email") or "").strip() or None
        )
        after = str(payload.get("after") or "head")[:12]
        raw_commits = payload.get("commits")
        commits: list[Any] = raw_commits if isinstance(raw_commits, list) else []
        commit_msg = str(head_commit.get("message") or f"Push {after}").splitlines()[0]
        url = str(head_commit.get("url") or payload.get("compare") or "") or None
        source_ref = f"github:push:{repository}:{after}"
        code_hint = _extract_employee_code_hint(payload.get("employee_code"), commit_msg)
        kpi_hint = _extract_kpi_code_hint(payload.get("kpi_code"))
        metric_delta = float(len(commits)) if commits else 1.0
        summary = f"GitHub Push ({len(commits) or 1} commit): {commit_msg}"
        return GitHubTelemetryEvent(
            event_type=event_type,
            action="push",
            repository=repository,
            source_ref=source_ref,
            title=commit_msg,
            summary=summary,
            url=url,
            author_login=login,
            author_email=email,
            employee_code_hint=code_hint,
            kpi_code_hint=kpi_hint,
            metric_delta=metric_delta,
        )

    return None


def _extract_employee_code_hint(*texts: object) -> str | None:
    for item in texts:
        if not isinstance(item, str) or not item.strip():
            continue
        match = EMPLOYEE_CODE_TAG_RE.search(item)
        if match:
            return match.group(1).upper()
    return None


def _extract_kpi_code_hint(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip().upper()
    return None


def extract_upload_payload(
    content_type: str,
    raw_body: bytes,
    filename_header: str | None = None,
) -> tuple[str, bytes, str | None, list[dict[str, Any]] | None]:
    """Extract filename and raw bytes (or structured JSON rows) without python-multipart."""
    lowered = content_type.lower()
    if "multipart/form-data" in lowered:
        raw_message = (
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1")
            + raw_body
        )
        msg = BytesParser(policy=email_policy).parsebytes(raw_message)
        if not msg.is_multipart():
            raise ValueError("Invalid multipart/form-data payload")
        idempotency_key: str | None = None
        file_name: str | None = None
        file_bytes: bytes | None = None
        for part in msg.iter_parts():
            field_name = part.get_param("name", header="content-disposition")
            part_filename = part.get_filename()
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                continue
            if field_name == "idempotency_key" and part_filename is None:
                idempotency_key = payload.decode("utf-8", errors="replace").strip() or None
            elif field_name == "file" or part_filename is not None:
                file_name = part_filename or filename_header or "upload.csv"
                file_bytes = payload
        if file_bytes is None:
            raise ValueError("Multipart upload must include a file field")
        return file_name or "upload.csv", file_bytes, idempotency_key, None

    if "application/json" in lowered:
        parsed = json.loads(raw_body.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON upload body must be an object")
        idempotency_key = (
            str(parsed["idempotency_key"]).strip()
            if parsed.get("idempotency_key")
            else None
        )
        filename = str(parsed.get("filename") or filename_header or "upload.csv")
        if isinstance(parsed.get("rows"), list):
            return filename, raw_body, idempotency_key, parsed["rows"]
        if isinstance(parsed.get("content_base64"), str):
            decoded = base64.b64decode(parsed["content_base64"], validate=True)
            return filename, decoded, idempotency_key, None
        if isinstance(parsed.get("csv_text"), str):
            return filename, parsed["csv_text"].encode("utf-8"), idempotency_key, None
        raise ValueError("JSON upload requires rows, content_base64, or csv_text")

    default_name = "upload.xlsx" if raw_body.startswith(b"PK") else "upload.csv"
    inferred_name = filename_header or default_name
    return inferred_name, raw_body, None, None


def parse_tabular_bytes(filename: str, data: bytes) -> list[tuple[int, dict[str, Any]]]:
    if not data:
        raise ValueError("Uploaded file is empty")
    lower_name = filename.lower()
    if lower_name.endswith(".xlsx") or data.startswith(b"PK"):
        return _parse_xlsx_bytes(data)
    if lower_name.endswith(".csv") or "csv" in lower_name or not lower_name.endswith(".xls"):
        return _parse_csv_bytes(data)
    raise ValueError("Unsupported file format; only CSV and XLSX are supported")


def _normalize_header(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip().lower().replace(" ", "_")


def _validate_headers(headers: list[str]) -> None:
    missing = [col for col in REQUIRED_TABULAR_COLUMNS if col not in headers]
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")


def _parse_csv_bytes(data: bytes) -> list[tuple[int, dict[str, Any]]]:
    try:
        text_content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row")
    normalized_fields = [_normalize_header(name) for name in reader.fieldnames]
    _validate_headers(normalized_fields)
    rows: list[tuple[int, dict[str, Any]]] = []
    for index, raw_row in enumerate(reader, start=2):
        normalized_row = {
            _normalize_header(key): val for key, val in raw_row.items() if key is not None
        }
        if all(
            v is None or (isinstance(v, str) and not v.strip()) for v in normalized_row.values()
        ):
            continue
        rows.append((index, normalized_row))
    if not rows:
        raise ValueError("CSV file contains no data rows")
    return rows


def _parse_xlsx_bytes(data: bytes) -> list[tuple[int, dict[str, Any]]]:
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("Invalid XLSX workbook") from exc
    try:
        sheet = workbook.active
        if sheet is None:
            raise ValueError("XLSX workbook has no active sheet")
        iterator = sheet.iter_rows(values_only=True)
        try:
            header_row = next(iterator)
        except StopIteration as exc:
            raise ValueError("XLSX sheet has no header row") from exc
        headers = [_normalize_header(cell) for cell in header_row]
        _validate_headers(headers)
        rows: list[tuple[int, dict[str, Any]]] = []
        for index, values in enumerate(iterator, start=2):
            if all(cell is None or (isinstance(cell, str) and not cell.strip()) for cell in values):
                continue
            row_dict: dict[str, Any] = {}
            for col_idx, header in enumerate(headers):
                if not header:
                    continue
                cell_val = values[col_idx] if col_idx < len(values) else None
                if isinstance(cell_val, datetime):
                    cell_val = cell_val.date().isoformat()
                elif isinstance(cell_val, date):
                    cell_val = cell_val.isoformat()
                row_dict[header] = cell_val
            rows.append((index, row_dict))
        if not rows:
            raise ValueError("XLSX sheet contains no data rows")
        return rows
    finally:
        workbook.close()


def deduplicate_rows(
    rows: list[BatchMeasurementRow],
) -> tuple[list[BatchMeasurementRow], int]:
    seen: set[tuple[str, str, date]] = set()
    unique: list[BatchMeasurementRow] = []
    skipped = 0
    for row in rows:
        key = (row.employee_code, row.kpi_code, row.period_date)
        if key in seen:
            skipped += 1
            continue
        seen.add(key)
        unique.append(row)
    return unique, skipped


def detect_zscore_anomalies(
    rows: list[BatchMeasurementRow],
    *,
    threshold: float = 2.5,
    baseline_by_kpi: dict[str, list[float]] | None = None,
) -> tuple[list[BatchMeasurementRow], list[AnomalyDetection]]:
    if not rows:
        return [], []
    values_by_kpi: dict[str, list[float]] = {}
    if baseline_by_kpi:
        for kpi_code, vals in baseline_by_kpi.items():
            values_by_kpi[kpi_code] = [float(v) for v in vals]
    for row in rows:
        values_by_kpi.setdefault(row.kpi_code, []).append(row.value)

    stats_by_kpi: dict[str, tuple[float, float, int]] = {}
    for kpi_code, vals in values_by_kpi.items():
        count = len(vals)
        mean = sum(vals) / count
        variance = sum((v - mean) ** 2 for v in vals) / count
        std = math.sqrt(variance)
        stats_by_kpi[kpi_code] = (mean, std, count)

    valid_rows: list[BatchMeasurementRow] = []
    anomalies: list[AnomalyDetection] = []
    for row in rows:
        mean, std, count = stats_by_kpi[row.kpi_code]
        if count >= 3 and std > 0:
            z_score = (row.value - mean) / std
            if abs(z_score) > threshold:
                anomalies.append(
                    AnomalyDetection(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        period_date=row.period_date,
                        value=row.value,
                        z_score=round(z_score, 4),
                        mean=round(mean, 4),
                        std=round(std, 4),
                        reason=(
                            f"Giá trị {row.value:g} lệch chuẩn Z={z_score:.2f} "
                            f"(ngưỡng |z| > {threshold:g}, trung bình {mean:.2f})"
                        ),
                    )
                )
                continue
        valid_rows.append(row)
    return valid_rows, anomalies


def build_simulated_telemetry(
    targets: list[tuple[str, str]],
    *,
    run_tag: str,
    reference_date: date,
    include_anomaly: bool = True,
) -> list[BatchMeasurementRow]:
    if not targets:
        return []
    rows: list[BatchMeasurementRow] = []
    # Emit at least 10 normal points across target pairs so Z-score distribution is well-formed.
    sample_values = [2.0, 3.0, 2.0, 3.0, 4.0, 3.0, 2.0, 3.0, 2.0, 3.0]
    for idx, val in enumerate(sample_values):
        employee_code, kpi_code = targets[idx % len(targets)]
        row_date = reference_date - timedelta(days=idx // len(targets))
        source_key = canonical_source_key(
            f"sim:{run_tag}:{employee_code}:{kpi_code}:{idx + 1}"
        )
        rows.append(
            BatchMeasurementRow(
                row_index=idx + 1,
                employee_code=employee_code,
                kpi_code=kpi_code,
                period_date=row_date,
                value=val,
                source_key=source_key,
                note=f"Simulated Q4 telemetry #{idx + 1}",
            )
        )
    if include_anomaly:
        employee_code, kpi_code = targets[0]
        anomaly_date = reference_date - timedelta(days=(len(sample_values) // len(targets)) + 1)
        rows.append(
            BatchMeasurementRow(
                row_index=len(rows) + 1,
                employee_code=employee_code,
                kpi_code=kpi_code,
                period_date=anomaly_date,
                value=150.0,
                source_key=canonical_source_key(
                    f"sim:{run_tag}:{employee_code}:{kpi_code}:anomaly"
                ),
                note="Simulated anomalous telemetry spike",
            )
        )
    return rows
