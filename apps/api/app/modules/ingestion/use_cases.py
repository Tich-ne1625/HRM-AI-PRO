from __future__ import annotations

import json
from datetime import UTC, datetime, time, tzinfo
from typing import Any, Literal, cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.domain_writes import CsrfCheck, authorize_domain_write
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.audit.service import AuditWriter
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
from app.modules.ingestion.models import IngestionEvent
from app.modules.ingestion.repository import IngestionRepository
from app.modules.ingestion.schemas import (
    AnomalyItem,
    BatchRejectedRow,
    BatchRowInput,
    IngestionEventItem,
    IngestionEventListResponse,
    IngestionResultResponse,
    SimulateSyncRequest,
)
from app.modules.progress.service import ProgressService
from app.modules.review_cycles.models import ReviewCycle
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import WorkPlan


def _github_webhook_secret(settings: Settings) -> str:
    return settings.effective_github_webhook_secret or ""


def _to_result(
    event: IngestionEvent,
    *,
    duplicate: bool = False,
    records_received: int = 0,
    duplicates_skipped: int = 0,
    anomalies: list[AnomalyItem] | None = None,
    rejected_rows: list[BatchRejectedRow] | None = None,
) -> IngestionResultResponse:
    source_type = cast(
        Literal["github_webhook", "csv_batch", "demo_sim"],
        event.source_type,
    )
    status = cast(Literal["PROCESSED", "PARTIAL", "REJECTED"], event.status)
    return IngestionResultResponse(
        event_id=event.id,
        source_type=source_type,
        idempotency_key=event.idempotency_key,
        status=status,
        duplicate=duplicate,
        records_received=records_received,
        records_processed=event.records_processed,
        duplicates_skipped=duplicates_skipped,
        anomalies_detected=event.anomalies_detected,
        anomalies=anomalies or [],
        rejected_rows=rejected_rows or [],
        error_summary=event.error_summary,
        created_at=event.created_at,
    )


def _within_cycle(occurred_at: datetime, cycle: ReviewCycle) -> bool:
    zone: tzinfo = (
        ZoneInfo(str(cycle.workflow_schedule["timezone"]))
        if cycle.workflow_schedule and cycle.workflow_schedule.get("timezone")
        else UTC
    )
    start_dt = datetime.combine(cycle.start_date, time.min, zone)
    end_dt = datetime.combine(cycle.end_date, time.max, zone)
    return start_dt <= occurred_at.astimezone(zone) <= end_dt


class IngestionService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = IngestionRepository(session)

    def handle_github_webhook(
        self,
        *,
        settings: Settings,
        raw_body: bytes,
        signature_header: str | None,
        delivery_id: str | None,
        event_type: str,
        request_id: str,
    ) -> IngestionResultResponse:
        secret = _github_webhook_secret(settings)
        if not verify_github_signature(secret, raw_body, signature_header):
            raise ApiError(
                401,
                "invalid_webhook_signature",
                "Invalid or missing GitHub webhook signature",
            )

        payload_hash = compute_payload_hash(raw_body)
        cleaned_delivery = (delivery_id or "").strip()
        idempotency_key = (
            f"github:{cleaned_delivery}" if cleaned_delivery else f"github:{payload_hash}"
        )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(422, "invalid_webhook_payload", "Invalid JSON payload") from exc
        if not isinstance(payload, dict):
            raise ApiError(422, "invalid_webhook_payload", "Webhook payload must be a JSON object")

        with self.session.begin():
            existing = self.repo.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return _to_result(existing, duplicate=True, records_received=1)

            telemetry = parse_github_webhook(event_type, payload)
            if telemetry is None:
                event = self.repo.create_event(
                    source_type="github_webhook",
                    idempotency_key=idempotency_key,
                    actor_user_id=None,
                    payload_hash=payload_hash,
                    records_processed=0,
                    anomalies_detected=0,
                    status="PROCESSED",
                    error_summary=f"Ignored unsupported GitHub event '{event_type}'",
                )
                self._audit(
                    actor_id=None,
                    action="ingestion.github_webhook",
                    event=event,
                    request_id=request_id,
                )
                return _to_result(event, records_received=0)

            employee = self.repo.find_employee_for_github(
                login=telemetry.author_login,
                email=telemetry.author_email,
                code_hint=telemetry.employee_code_hint,
            )
            records_processed = 0
            error_summary: str | None = None
            actor_user_id = employee.user_id if employee is not None else None

            if employee is None:
                login_label = telemetry.author_login or "unknown"
                error_summary = f"No active employee matched GitHub author '{login_label}'"
            else:
                plan_bundle = self.repo.resolve_active_plan_for_employee(employee.id)
                if plan_bundle is None:
                    error_summary = (
                        f"Employee {employee.employee_code} has no active approved continuous plan"
                    )
                else:
                    plan, _, cycle = plan_bundle
                    author_id = employee.user_id
                    work_item = self.repo.find_target_work_item(plan.id, telemetry.source_ref)
                    if work_item is not None and author_id is not None:
                        self.repo.add_evidence_submission(
                            work_item=work_item,
                            author_id=author_id,
                            body=telemetry.summary,
                            url=telemetry.url,
                        )
                        records_processed += 1

                    if telemetry.metric_delta > 0 and author_id is not None:
                        goal_pair = self.repo.resolve_goal_for_kpi(
                            plan_id=plan.id,
                            plan_revision=plan.revision,
                            kpi_code=telemetry.kpi_code_hint,
                        )
                        if goal_pair is not None:
                            goal, _ = goal_pair
                            occurred_at = datetime.now(UTC)
                            if not _within_cycle(occurred_at, cycle):
                                occurred_at = datetime.combine(
                                    cycle.end_date, time(12, 0), UTC
                                )
                            measurement = self.repo.record_verified_measurement(
                                plan=plan,
                                goal=goal,
                                author_id=author_id,
                                source_key=idempotency_key,
                                source_label=telemetry.source_ref[:120],
                                value=telemetry.metric_delta,
                                occurred_at=occurred_at,
                                note=telemetry.summary,
                                request_hash=payload_hash,
                                url=telemetry.url,
                            )
                            if measurement is not None:
                                ProgressService(self.session).snapshot(plan, changed=True)
                                if records_processed == 0:
                                    records_processed = 1

            event = self.repo.create_event(
                source_type="github_webhook",
                idempotency_key=idempotency_key,
                actor_user_id=actor_user_id,
                payload_hash=payload_hash,
                records_processed=records_processed,
                anomalies_detected=0,
                status="PROCESSED" if records_processed > 0 or employee is None else "PARTIAL",
                error_summary=error_summary,
            )
            self._audit(
                actor_id=actor_user_id,
                action="ingestion.github_webhook",
                event=event,
                request_id=request_id,
            )
            return _to_result(event, records_received=1)

    def handle_batch_upload(
        self,
        *,
        context: AuthContext,
        csrf: CsrfCheck,
        content_type: str,
        raw_body: bytes,
        filename_header: str | None,
        idempotency_header: str | None,
        request_id: str,
    ) -> IngestionResultResponse:
        try:
            filename, payload_bytes, form_idem_key, json_rows = extract_upload_payload(
                content_type, raw_body, filename_header
            )
        except ValueError as exc:
            raise ApiError(422, "invalid_batch_payload", str(exc)) from exc

        payload_hash = compute_payload_hash(payload_bytes)
        idem_raw = (idempotency_header or form_idem_key or "").strip()
        idempotency_key = (
            f"batch:{idem_raw}" if idem_raw else f"batch:{payload_hash}"
        )[:160]

        raw_entries: list[tuple[int, dict[str, Any]]]
        if json_rows is not None:
            raw_entries = [
                (idx + 1, item if isinstance(item, dict) else {})
                for idx, item in enumerate(json_rows)
            ]
        else:
            try:
                raw_entries = parse_tabular_bytes(filename, payload_bytes)
            except ValueError as exc:
                raise ApiError(422, "invalid_batch_file", str(exc)) from exc

        validated_rows: list[BatchMeasurementRow] = []
        rejected_rows: list[BatchRejectedRow] = []
        for row_index, raw_row in raw_entries:
            try:
                parsed = BatchRowInput.model_validate(
                    {
                        "employee_code": str(raw_row.get("employee_code") or ""),
                        "kpi_code": str(raw_row.get("kpi_code") or ""),
                        "period_date": raw_row.get("period_date"),
                        "value": raw_row.get("value"),
                        "source_key": (
                            str(raw_row["source_key"]).strip()
                            if raw_row.get("source_key") not in (None, "")
                            else None
                        ),
                        "note": str(raw_row.get("note") or ""),
                    }
                )
            except ValidationError as exc:
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row_index,
                        employee_code=(
                            str(raw_row.get("employee_code"))
                            if raw_row.get("employee_code") is not None
                            else None
                        ),
                        kpi_code=(
                            str(raw_row.get("kpi_code"))
                            if raw_row.get("kpi_code") is not None
                            else None
                        ),
                        reason=exc.errors()[0]["msg"],
                    )
                )
                continue

            default_key = (
                f"batch:{parsed.employee_code}:{parsed.kpi_code}:{parsed.period_date.isoformat()}"
            )
            raw_source = parsed.source_key or default_key
            validated_rows.append(
                BatchMeasurementRow(
                    row_index=row_index,
                    employee_code=parsed.employee_code,
                    kpi_code=parsed.kpi_code,
                    period_date=parsed.period_date,
                    value=parsed.value,
                    source_key=canonical_source_key(raw_source),
                    note=parsed.note or f"Batch upload ({filename})",
                )
            )

        deduped_rows, duplicates_skipped = deduplicate_rows(validated_rows)

        with self.session.begin():
            actor = authorize_domain_write(
                self.session, context, csrf, (UserRole.HR, UserRole.MANAGER)
            )
            existing = self.repo.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return _to_result(
                    existing,
                    duplicate=True,
                    records_received=len(raw_entries),
                )

            return self._ingest_batch_rows(
                actor=actor,
                source_type="csv_batch",
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
                records_received=len(raw_entries),
                deduped_rows=deduped_rows,
                duplicates_skipped=duplicates_skipped,
                rejected_rows=rejected_rows,
                request_id=request_id,
            )

    def simulate_sync(
        self,
        *,
        context: AuthContext,
        csrf: CsrfCheck,
        body: SimulateSyncRequest,
        request_id: str,
    ) -> IngestionResultResponse:
        with self.session.begin():
            actor = authorize_domain_write(
                self.session, context, csrf, (UserRole.HR, UserRole.MANAGER)
            )
            raw_key = (body.idempotency_key or "").strip()
            run_tag = raw_key if raw_key else uuid4().hex[:12]
            idempotency_key = (
                f"sim:{raw_key}" if raw_key else f"sim:{run_tag}"
            )[:160]
            payload_hash = compute_payload_hash(
                json.dumps(
                    {"idempotency_key": idempotency_key, "include_anomaly": body.include_anomaly},
                    sort_keys=True,
                ).encode("utf-8")
            )

            existing = self.repo.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return _to_result(existing, duplicate=True)

            targets = self.repo.active_simulation_targets(actor, limit=5)
            if not targets:
                raise ApiError(
                    409,
                    "no_active_continuous_plans",
                    "No active approved continuous work plans available to simulate telemetry",
                )

            sim_rows = build_simulated_telemetry(
                [(emp_code, kpi_code) for emp_code, kpi_code, _ in targets],
                run_tag=run_tag,
                reference_date=targets[0][2],
                include_anomaly=body.include_anomaly,
            )
            deduped_rows, duplicates_skipped = deduplicate_rows(sim_rows)
            return self._ingest_batch_rows(
                actor=actor,
                source_type="demo_sim",
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
                records_received=len(sim_rows),
                deduped_rows=deduped_rows,
                duplicates_skipped=duplicates_skipped,
                rejected_rows=[],
                request_id=request_id,
            )

    def list_events(
        self,
        *,
        actor: User,
        page: int = 1,
        page_size: int = 20,
    ) -> IngestionEventListResponse:
        if actor.role not in {UserRole.HR, UserRole.MANAGER}:
            raise ApiError(403, "forbidden", "Access is forbidden")
        with self.session.begin():
            items, total, total_anomalies, total_processed = self.repo.list_events(
                actor, page=page, page_size=page_size
            )
            return IngestionEventListResponse(
                items=[
                    IngestionEventItem(
                        id=item.id,
                        source_type=cast(
                            Literal["github_webhook", "csv_batch", "demo_sim"],
                            item.source_type,
                        ),
                        idempotency_key=item.idempotency_key,
                        actor_user_id=item.actor_user_id,
                        payload_hash=item.payload_hash,
                        records_processed=item.records_processed,
                        anomalies_detected=item.anomalies_detected,
                        status=cast(
                            Literal["PROCESSED", "PARTIAL", "REJECTED"],
                            item.status,
                        ),
                        error_summary=item.error_summary,
                        created_at=item.created_at,
                    )
                    for item in items
                ],
                total=total,
                page=page,
                page_size=page_size,
                total_anomalies=total_anomalies,
                total_records_processed=total_processed,
            )

    def _ingest_batch_rows(
        self,
        *,
        actor: User,
        source_type: str,
        idempotency_key: str,
        payload_hash: str,
        records_received: int,
        deduped_rows: list[BatchMeasurementRow],
        duplicates_skipped: int,
        rejected_rows: list[BatchRejectedRow],
        request_id: str,
    ) -> IngestionResultResponse:
        kpi_codes = sorted({row.kpi_code for row in deduped_rows})
        baseline_by_kpi = self.repo.get_kpi_baseline_values(kpi_codes)
        clean_rows, detected_anomalies = detect_zscore_anomalies(
            deduped_rows,
            threshold=2.5,
            baseline_by_kpi=baseline_by_kpi,
        )

        anomalies = [
            AnomalyItem(
                row_index=item.row_index,
                employee_code=item.employee_code,
                kpi_code=item.kpi_code,
                period_date=item.period_date,
                value=item.value,
                z_score=item.z_score,
                mean=item.mean,
                std=item.std,
                reason=item.reason,
            )
            for item in detected_anomalies
        ]

        touched_plans: dict[UUID, WorkPlan] = {}
        records_processed = 0
        progress = ProgressService(self.session)

        for row in clean_rows:
            emp = self.repo.find_employee_by_code(row.employee_code)
            if emp is None:
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        reason=f"Employee '{row.employee_code}' not found or inactive",
                    )
                )
                continue
            if not self.repo.can_access_employee(actor, emp):
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        reason=f"Not authorized to ingest metrics for '{row.employee_code}'",
                    )
                )
                continue
            plan_bundle = self.repo.resolve_active_plan_for_employee(emp.id)
            if plan_bundle is None:
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        reason=(
                            f"Employee '{row.employee_code}' has no active approved continuous plan"
                        ),
                    )
                )
                continue
            plan, _, cycle = plan_bundle
            goal_pair = self.repo.resolve_goal_for_kpi(
                plan_id=plan.id,
                plan_revision=plan.revision,
                kpi_code=row.kpi_code,
            )
            if goal_pair is None:
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        reason=f"KPI '{row.kpi_code}' is not configured in employee's active plan",
                    )
                )
                continue
            goal, _ = goal_pair
            occurred_at = datetime.combine(row.period_date, time(12, 0), UTC)
            if not _within_cycle(occurred_at, cycle):
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        reason=(
                            f"Date {row.period_date.isoformat()} is outside active cycle "
                            f"({cycle.start_date}..{cycle.end_date})"
                        ),
                    )
                )
                continue

            try:
                measurement = self.repo.record_verified_measurement(
                    plan=plan,
                    goal=goal,
                    author_id=actor.id,
                    source_key=row.source_key,
                    source_label=row.source_key,
                    value=row.value,
                    occurred_at=occurred_at,
                    note=row.note,
                    request_hash=payload_hash,
                )
            except ValueError as exc:
                rejected_rows.append(
                    BatchRejectedRow(
                        row_index=row.row_index,
                        employee_code=row.employee_code,
                        kpi_code=row.kpi_code,
                        reason=str(exc),
                    )
                )
                continue

            if measurement is None:
                duplicates_skipped += 1
            else:
                records_processed += 1
                touched_plans[plan.id] = plan

        for plan in touched_plans.values():
            progress.snapshot(plan, changed=True)

        if records_processed == 0 and (rejected_rows or anomalies):
            status = "REJECTED"
        elif rejected_rows or anomalies:
            status = "PARTIAL"
        else:
            status = "PROCESSED"

        summary_parts: list[str] = []
        if anomalies:
            summary_parts.append(f"{len(anomalies)} Z-score anomaly(ies) flagged")
        if rejected_rows:
            summary_parts.append(f"{len(rejected_rows)} row(s) rejected")
        error_summary = "; ".join(summary_parts) if summary_parts else None

        event = self.repo.create_event(
            source_type=source_type,
            idempotency_key=idempotency_key,
            actor_user_id=actor.id,
            payload_hash=payload_hash,
            records_processed=records_processed,
            anomalies_detected=len(anomalies),
            status=status,
            error_summary=error_summary,
        )
        self._audit(
            actor_id=actor.id,
            action=f"ingestion.{source_type}",
            event=event,
            request_id=request_id,
        )
        return _to_result(
            event,
            records_received=records_received,
            duplicates_skipped=duplicates_skipped,
            anomalies=anomalies,
            rejected_rows=rejected_rows,
        )

    def _audit(
        self,
        *,
        actor_id: UUID | None,
        action: str,
        event: IngestionEvent,
        request_id: str,
    ) -> None:
        AuditWriter().record(
            self.session,
            actor_id,
            action,
            "ingestion_event",
            str(event.id),
            request_id,
            {
                "source_type": event.source_type,
                "idempotency_key": event.idempotency_key,
                "status": event.status,
                "records_processed": event.records_processed,
                "anomalies_detected": event.anomalies_detected,
            },
        )
