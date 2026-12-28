from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.orm import Session

from app.modules.employees.models import Employee, EmploymentStatus
from app.modules.ingestion.engine import canonical_source_key
from app.modules.ingestion.models import IngestionEvent
from app.modules.kpis.models import KPIDefinition
from app.modules.progress.models import (
    Measurement,
    MeasurementRevision,
    MetricRule,
    ProgressEvent,
)
from app.modules.review_cycles.models import (
    CycleParticipant,
    CycleStatus,
    ReviewCycle,
    WorkflowMode,
)
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import (
    EvidenceSubmission,
    WorkGoal,
    WorkItem,
    WorkPlan,
)


def _format_decimal(value: float) -> str:
    return format(Decimal(str(value)), "f")


class IngestionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_idempotency_key(self, idempotency_key: str) -> IngestionEvent | None:
        return self.session.scalar(
            select(IngestionEvent).where(IngestionEvent.idempotency_key == idempotency_key)
        )

    def create_event(
        self,
        *,
        source_type: str,
        idempotency_key: str,
        actor_user_id: UUID | None,
        payload_hash: str,
        records_processed: int,
        anomalies_detected: int,
        status: str,
        error_summary: str | None = None,
    ) -> IngestionEvent:
        event = IngestionEvent(
            source_type=source_type,
            idempotency_key=idempotency_key,
            actor_user_id=actor_user_id,
            payload_hash=payload_hash,
            records_processed=records_processed,
            anomalies_detected=anomalies_detected,
            status=status,
            error_summary=error_summary,
        )
        self.session.add(event)
        self.session.flush()
        return event

    def list_events(
        self,
        actor: User,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[IngestionEvent], int, int, int]:
        query = select(IngestionEvent)
        if actor.role == UserRole.MANAGER:
            scoped_user_ids = self._manager_scope_user_ids(actor.id)
            query = query.where(IngestionEvent.actor_user_id.in_(scoped_user_ids))

        subquery = query.subquery()
        total = self.session.scalar(select(func.count()).select_from(subquery)) or 0
        total_anomalies = (
            self.session.scalar(
                select(func.coalesce(func.sum(subquery.c.anomalies_detected), 0))
            )
            or 0
        )
        total_processed = (
            self.session.scalar(
                select(func.coalesce(func.sum(subquery.c.records_processed), 0))
            )
            or 0
        )
        items = list(
            self.session.scalars(
                query.order_by(IngestionEvent.created_at.desc(), IngestionEvent.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, int(total), int(total_anomalies), int(total_processed)

    def _manager_scope_user_ids(self, manager_user_id: UUID) -> set[UUID]:
        manager_emp = self.session.scalar(
            select(Employee).where(
                Employee.user_id == manager_user_id,
                Employee.employment_status == EmploymentStatus.ACTIVE,
            )
        )
        user_ids: set[UUID] = {manager_user_id}
        if manager_emp is not None:
            report_user_ids = self.session.scalars(
                select(Employee.user_id).where(
                    Employee.manager_id == manager_emp.id,
                    Employee.user_id.is_not(None),
                )
            )
            user_ids.update(uid for uid in report_user_ids if uid is not None)
        return user_ids

    def can_access_employee(self, actor: User, employee: Employee) -> bool:
        if actor.role == UserRole.HR:
            return True
        if actor.role == UserRole.MANAGER:
            if employee.user_id == actor.id:
                return True
            manager_emp = self.session.scalar(
                select(Employee).where(
                    Employee.user_id == actor.id,
                    Employee.employment_status == EmploymentStatus.ACTIVE,
                )
            )
            return bool(manager_emp is not None and employee.manager_id == manager_emp.id)
        return False

    def find_employee_by_code(self, employee_code: str) -> Employee | None:
        return self.session.scalar(
            select(Employee).where(
                func.upper(Employee.employee_code) == employee_code.strip().upper(),
                Employee.employment_status == EmploymentStatus.ACTIVE,
            )
        )

    def find_employee_for_github(
        self,
        *,
        login: str | None,
        email: str | None,
        code_hint: str | None,
    ) -> Employee | None:
        if code_hint:
            emp = self.find_employee_by_code(code_hint)
            if emp is not None:
                return emp
        if email:
            row = self.session.scalar(
                select(Employee)
                .join(User, Employee.user_id == User.id)
                .where(
                    func.lower(User.email) == email.strip().lower(),
                    User.is_active.is_(True),
                    Employee.employment_status == EmploymentStatus.ACTIVE,
                )
            )
            if row is not None:
                return row
        if login:
            normalized = login.strip().lower()
            by_code = self.session.scalar(
                select(Employee).where(
                    func.lower(Employee.employee_code) == normalized,
                    Employee.employment_status == EmploymentStatus.ACTIVE,
                )
            )
            if by_code is not None:
                return by_code
            candidates = list(
                self.session.execute(
                    select(Employee, User.email)
                    .join(User, Employee.user_id == User.id)
                    .where(
                        User.is_active.is_(True),
                        Employee.employment_status == EmploymentStatus.ACTIVE,
                    )
                ).all()
            )
            for emp, user_email in candidates:
                local_part = user_email.split("@", 1)[0].lower()
                if local_part == normalized or local_part == f"{normalized}.demo":
                    return emp
        return None

    def resolve_active_plan_for_employee(
        self, employee_id: UUID
    ) -> tuple[WorkPlan, CycleParticipant, ReviewCycle] | None:
        row = self.session.execute(
            select(WorkPlan, CycleParticipant, ReviewCycle)
            .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
            .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
            .where(
                CycleParticipant.employee_id == employee_id,
                CycleParticipant.finalized_at.is_(None),
                ReviewCycle.status == CycleStatus.ACTIVE,
                ReviewCycle.workflow_mode == WorkflowMode.CONTINUOUS,
                WorkPlan.status == "APPROVED",
                WorkPlan.acknowledged_revision == WorkPlan.revision,
            )
            .order_by(ReviewCycle.start_date.desc())
            .limit(1)
        ).one_or_none()
        if row is None:
            return None
        return row[0], row[1], row[2]

    def find_target_work_item(self, plan_id: UUID, source_ref: str) -> WorkItem | None:
        exact = self.session.scalar(
            select(WorkItem).where(
                WorkItem.plan_id == plan_id,
                WorkItem.source_key == source_ref[:120],
            )
        )
        if exact is not None:
            return exact
        return self.session.scalar(
            select(WorkItem)
            .where(
                WorkItem.plan_id == plan_id,
                WorkItem.status.in_(["IN_PROGRESS", "TODO", "SUBMITTED", "CHANGES_REQUESTED"]),
            )
            .order_by(WorkItem.created_at.desc(), WorkItem.id.desc())
            .limit(1)
        )

    def add_evidence_submission(
        self,
        *,
        work_item: WorkItem,
        author_id: UUID,
        body: str,
        url: str | None,
    ) -> EvidenceSubmission:
        self.session.scalar(
            select(WorkItem.id).where(WorkItem.id == work_item.id).with_for_update()
        )
        max_num = (
            self.session.scalar(
                select(func.coalesce(func.max(EvidenceSubmission.number), 0)).where(
                    EvidenceSubmission.work_item_id == work_item.id
                )
            )
            or 0
        )
        submission = EvidenceSubmission(
            work_item_id=work_item.id,
            number=int(max_num) + 1,
            author_id=author_id,
            body=body,
            url=url,
        )
        self.session.add(submission)
        self.session.flush()
        return submission

    def resolve_goal_for_kpi(
        self,
        *,
        plan_id: UUID,
        plan_revision: int,
        kpi_code: str | None,
    ) -> tuple[WorkGoal, KPIDefinition] | None:
        query = (
            select(WorkGoal, KPIDefinition)
            .join(KPIDefinition, WorkGoal.definition_id == KPIDefinition.id)
            .where(
                WorkGoal.plan_id == plan_id,
                WorkGoal.revision == plan_revision,
            )
        )
        if kpi_code:
            row = self.session.execute(
                query.where(func.upper(KPIDefinition.code) == kpi_code.strip().upper()).limit(1)
            ).one_or_none()
            return (row[0], row[1]) if row is not None else None

        rows = list(self.session.execute(query.order_by(WorkGoal.id)).all())
        for goal, definition in rows:
            if goal.specification.get("method") == "SUM":
                return goal, definition
        if rows:
            return rows[0][0], rows[0][1]
        return None

    def ensure_metric_rule(self, goal: WorkGoal, plan: WorkPlan) -> MetricRule:
        rule = self.session.scalar(select(MetricRule).where(MetricRule.goal_id == goal.id))
        if rule is None:
            rule = MetricRule(
                goal_id=goal.id,
                plan_id=plan.id,
                plan_revision=plan.revision,
                algorithm="measurements-v1",
                specification=goal.specification,
            )
            self.session.add(rule)
            self.session.flush()
        return rule

    def get_kpi_baseline_values(self, kpi_codes: list[str]) -> dict[str, list[float]]:
        if not kpi_codes:
            return {}
        normalized = [code.strip().upper() for code in kpi_codes]
        rows = self.session.execute(
            select(KPIDefinition.code, MeasurementRevision.payload)
            .select_from(Measurement)
            .join(MetricRule, Measurement.rule_id == MetricRule.id)
            .join(WorkGoal, MetricRule.goal_id == WorkGoal.id)
            .join(KPIDefinition, WorkGoal.definition_id == KPIDefinition.id)
            .join(
                MeasurementRevision,
                and_(
                    MeasurementRevision.measurement_id == Measurement.id,
                    MeasurementRevision.number == Measurement.effective_number,
                ),
            )
            .where(
                func.upper(KPIDefinition.code).in_(normalized),
                Measurement.status == "VERIFIED",
                ~Measurement.retired,
                ~Measurement.suspended,
                MeasurementRevision.kind == "VALUE",
            )
        ).all()
        baseline: dict[str, list[float]] = {}
        for code, payload in rows:
            if not isinstance(payload, dict):
                continue
            raw_val = payload.get("value")
            if isinstance(raw_val, int | float | str):
                try:
                    baseline.setdefault(code.upper(), []).append(float(raw_val))
                    continue
                except ValueError:
                    pass
            num = payload.get("numerator")
            den = payload.get("denominator")
            if isinstance(num, int | float | str) and isinstance(den, int | float | str):
                try:
                    den_f = float(den)
                    if den_f > 0:
                        baseline.setdefault(code.upper(), []).append((float(num) / den_f) * 100.0)
                except ValueError:
                    pass
        return baseline

    def record_verified_measurement(
        self,
        *,
        plan: WorkPlan,
        goal: WorkGoal,
        author_id: UUID,
        source_key: str,
        source_label: str,
        value: float,
        occurred_at: datetime,
        note: str,
        request_hash: str,
        url: str | None = None,
    ) -> Measurement | None:
        rule = self.ensure_metric_rule(goal, plan)
        key = canonical_source_key(source_key)
        method = str(goal.specification.get("method", "SUM"))
        snapshot_at = occurred_at if method == "LAST" else None

        existing = self.session.scalar(
            select(Measurement.id).where(
                Measurement.rule_id == rule.id,
                or_(
                    Measurement.source_key == key,
                    and_(~Measurement.retired, Measurement.snapshot_at == snapshot_at)
                    if snapshot_at is not None
                    else false(),
                ),
            )
        )
        if existing is not None:
            return None

        milestone: int | None = None
        if method in {"SUM", "LAST"}:
            payload: dict[str, Any] = {
                "value": _format_decimal(value),
                "numerator": None,
                "denominator": None,
                "body": note,
                "url": url,
            }
        elif method == "RATIO":
            if value > 100:
                raise ValueError("RATIO measurement value must be <= 100")
            payload = {
                "value": None,
                "numerator": _format_decimal(value),
                "denominator": "100",
                "body": note,
                "url": url,
            }
        else:
            milestones = goal.specification.get("milestones")
            milestone_idx = int(value)
            if (
                not isinstance(milestones, list)
                or milestone_idx < 0
                or milestone_idx >= len(milestones)
            ):
                raise ValueError("MILESTONE value must be a valid milestone index")
            occupied = self.session.scalar(
                select(Measurement.id).where(
                    Measurement.rule_id == rule.id,
                    ~Measurement.retired,
                    Measurement.milestone == milestone_idx,
                )
            )
            if occupied is not None:
                return None
            milestone = milestone_idx
            payload = {
                "value": None,
                "numerator": None,
                "denominator": None,
                "body": note,
                "url": url,
            }

        measurement = Measurement(
            plan_id=plan.id,
            rule_id=rule.id,
            source_key=key,
            source_label=source_label[:120],
            source_kind="EXTERNAL_REFERENCE",
            work_item_id=None,
            occurred_at=occurred_at.astimezone(UTC),
            snapshot_at=snapshot_at,
            milestone=milestone,
            version=1,
            number=1,
            status="VERIFIED",
            effective_number=1,
        )
        self.session.add(measurement)
        self.session.flush()

        revision = MeasurementRevision(
            measurement_id=measurement.id,
            number=1,
            kind="VALUE",
            author_id=author_id,
            payload=payload,
        )
        self.session.add(revision)

        progress_event = ProgressEvent(
            plan_id=plan.id,
            measurement_id=measurement.id,
            actor_id=author_id,
            client_request_id=uuid4(),
            request_hash=request_hash,
            kind="ingestion.measurement",
            body=note,
            payload={
                "target_id": str(measurement.id),
                "source_key": key,
                "number": 1,
                "private": False,
            },
            created_at=datetime.now(UTC),
        )
        self.session.add(progress_event)
        self.session.flush()
        return measurement

    def active_simulation_targets(
        self, actor: User, *, limit: int = 5
    ) -> list[tuple[str, str, date]]:
        query = (
            select(Employee, KPIDefinition.code, ReviewCycle.end_date)
            .select_from(WorkPlan)
            .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
            .join(
                WorkGoal,
                and_(
                    WorkGoal.plan_id == WorkPlan.id,
                    WorkGoal.revision == WorkPlan.revision,
                ),
            )
            .join(KPIDefinition, WorkGoal.definition_id == KPIDefinition.id)
            .where(
                CycleParticipant.finalized_at.is_(None),
                ReviewCycle.status == CycleStatus.ACTIVE,
                ReviewCycle.workflow_mode == WorkflowMode.CONTINUOUS,
                WorkPlan.status == "APPROVED",
                WorkPlan.acknowledged_revision == WorkPlan.revision,
                Employee.employment_status == EmploymentStatus.ACTIVE,
            )
            .order_by(Employee.employee_code.asc(), KPIDefinition.code.asc())
        )
        rows = list(self.session.execute(query).all())
        results: list[tuple[str, str, date]] = []
        seen_employees: set[str] = set()
        today = datetime.now(UTC).date()
        for emp, kpi_code, cycle_end in rows:
            if not self.can_access_employee(actor, emp):
                continue
            if emp.employee_code in seen_employees:
                continue
            # Prefer SUM KPIs when available so repeated demo syncs accumulate cleanly.
            if kpi_code == "KPI-DELIVERY" or len(results) < limit:
                ref_date = min(today, cycle_end)
                results.append((emp.employee_code, kpi_code, ref_date))
                seen_employees.add(emp.employee_code)
            if len(results) >= limit:
                break
        return results
