from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.modules.employees.models import Employee, EmploymentStatus
from app.modules.feedback.models import AssignmentStatus, Feedback, FeedbackAssignment, Relationship
from app.modules.intelligence.engine import (
    PlanRiskInput,
    ScoredPlanRisk,
    compute_snapshot_progress_ratio,
    compute_velocity_slope,
)
from app.modules.intelligence.models import KnowledgeChunk, KpiRiskPrediction
from app.modules.organization.models import Department
from app.modules.progress.models import (
    Checkin,
    CheckinAction,
    CheckinPreparation,
    CheckinPublication,
    ProgressSnapshot,
)
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle, WorkflowMode
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import (
    EvidenceSubmission,
    PlanRevision,
    WorkDeadlineRequest,
    WorkGoal,
    WorkItem,
    WorkPlan,
)


@dataclass(frozen=True)
class ReindexStats:
    cycle_id: UUID
    chunks_indexed: int
    by_source_type: dict[str, int]
    feedback_summaries_included: int
    feedback_summaries_suppressed: int


def _role_scope_label(role: UserRole) -> Literal["SELF", "TEAM", "ALL"]:
    if role == UserRole.EMPLOYEE:
        return "SELF"
    if role == UserRole.MANAGER:
        return "TEAM"
    return "ALL"


class IntelligenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_employee_by_user_id(self, user_id: UUID) -> Employee | None:
        return self.session.scalar(select(Employee).where(Employee.user_id == user_id))

    def resolve_cycle(self, cycle_id: UUID | None) -> ReviewCycle | None:
        if cycle_id is not None:
            return self.session.scalar(select(ReviewCycle).where(ReviewCycle.id == cycle_id))
        active = self.session.scalar(
            select(ReviewCycle)
            .where(
                ReviewCycle.workflow_mode == WorkflowMode.CONTINUOUS,
                ReviewCycle.status == "ACTIVE",
            )
            .order_by(ReviewCycle.start_date.desc())
            .limit(1)
        )
        if active is not None:
            return active
        return self.session.scalar(
            select(ReviewCycle)
            .where(ReviewCycle.workflow_mode == WorkflowMode.CONTINUOUS)
            .order_by(ReviewCycle.end_date.desc(), ReviewCycle.start_date.desc())
            .limit(1)
        )

    def load_plan_risk_inputs(
        self,
        *,
        cycle_id: UUID | None = None,
        user: User | None = None,
        employee: Employee | None = None,
        active_employees_only: bool = False,
        now: datetime | None = None,
    ) -> list[PlanRiskInput]:
        current_now = now or datetime.now(UTC)
        filters: list[ColumnElement[bool]] = [ReviewCycle.workflow_mode == WorkflowMode.CONTINUOUS]
        if cycle_id is not None:
            filters.append(ReviewCycle.id == cycle_id)
        if active_employees_only:
            filters.append(Employee.employment_status == EmploymentStatus.ACTIVE)

        if user is not None:
            if user.role == UserRole.EMPLOYEE:
                filters.append(Employee.user_id == user.id)
            elif user.role == UserRole.MANAGER:
                if employee is None:
                    return []
                filters.append(
                    or_(
                        Employee.manager_id == employee.id,
                        Employee.department_id == employee.department_id,
                        Employee.id == employee.id,
                    )
                )

        rows = self.session.execute(
            select(WorkPlan, CycleParticipant, Employee, ReviewCycle, Department.name)
            .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
            .outerjoin(Department, Employee.department_id == Department.id)
            .where(*filters)
            .order_by(Employee.employee_code.asc(), WorkPlan.id.asc())
        ).all()
        if not rows:
            return []

        plan_ids = [plan.id for plan, _, _, _, _ in rows]

        snapshots_by_plan: dict[UUID, list[ProgressSnapshot]] = {}
        for snap in self.session.scalars(
            select(ProgressSnapshot)
            .where(ProgressSnapshot.plan_id.in_(plan_ids))
            .order_by(ProgressSnapshot.plan_id.asc(), ProgressSnapshot.version.asc())
        ):
            snapshots_by_plan.setdefault(snap.plan_id, []).append(snap)

        overdue_items: dict[UUID, int] = dict(
            self.session.execute(
                select(WorkItem.plan_id, func.count(WorkItem.id))
                .where(
                    WorkItem.plan_id.in_(plan_ids),
                    WorkItem.due_at < current_now,
                    WorkItem.status.not_in(("ACCEPTED", "CANCELLED")),
                )
                .group_by(WorkItem.plan_id)
            ).all()
        )
        overdue_actions: dict[UUID, int] = dict(
            self.session.execute(
                select(CheckinAction.plan_id, func.count(CheckinAction.id))
                .where(
                    CheckinAction.plan_id.in_(plan_ids),
                    CheckinAction.due_at < current_now,
                    CheckinAction.status.not_in(("DONE", "CANCELLED")),
                )
                .group_by(CheckinAction.plan_id)
            ).all()
        )
        extension_counts: dict[UUID, int] = dict(
            self.session.execute(
                select(WorkItem.plan_id, func.count(WorkDeadlineRequest.id))
                .join(WorkItem, WorkDeadlineRequest.work_item_id == WorkItem.id)
                .where(WorkItem.plan_id.in_(plan_ids))
                .group_by(WorkItem.plan_id)
            ).all()
        )

        result: list[PlanRiskInput] = []
        today = current_now.date()
        for plan, _participant, emp, cycle, dept_name in rows:
            total_days = max(1, (cycle.end_date - cycle.start_date).days)
            elapsed_days = (today - cycle.start_date).days
            time_elapsed_ratio = round(max(0.0, min(1.0, elapsed_days / total_days)), 4)

            plan_snaps = snapshots_by_plan.get(plan.id, [])
            if plan_snaps:
                points: list[tuple[float, float]] = []
                for snap in plan_snaps:
                    snap_ratio = compute_snapshot_progress_ratio(snap.data)
                    day_offset = (snap.created_at.date() - cycle.start_date).days
                    points.append((float(day_offset), snap_ratio))
                progress_ratio = points[-1][1]
                velocity_slope = compute_velocity_slope(points)
            else:
                progress_ratio = 0.0
                velocity_slope = 0.0

            pace_gap = round(time_elapsed_ratio - progress_ratio, 4)
            overdue_total = int(overdue_items.get(plan.id, 0)) + int(
                overdue_actions.get(plan.id, 0)
            )
            ext_total = int(extension_counts.get(plan.id, 0))

            result.append(
                PlanRiskInput(
                    work_plan_id=str(plan.id),
                    cycle_id=str(cycle.id),
                    employee_id=str(emp.id),
                    employee_code=emp.employee_code,
                    employee_name=emp.display_name,
                    department_name=dept_name,
                    progress_ratio=progress_ratio,
                    time_elapsed_ratio=time_elapsed_ratio,
                    pace_gap=pace_gap,
                    velocity_slope=velocity_slope,
                    overdue_actions_count=overdue_total,
                    deadline_extension_count=ext_total,
                    snapshot_count=len(plan_snaps),
                )
            )
        return result

    def _latest_plan_activity_at(self, work_plan_ids: Sequence[UUID]) -> datetime | None:
        stmt = select(
            select(func.max(ProgressSnapshot.created_at))
            .where(ProgressSnapshot.plan_id.in_(work_plan_ids))
            .scalar_subquery(),
            select(func.max(WorkPlan.created_at))
            .where(WorkPlan.id.in_(work_plan_ids))
            .scalar_subquery(),
            select(func.max(WorkItem.created_at))
            .where(WorkItem.plan_id.in_(work_plan_ids))
            .scalar_subquery(),
            select(func.max(WorkDeadlineRequest.requested_at))
            .join(WorkItem, WorkDeadlineRequest.work_item_id == WorkItem.id)
            .where(WorkItem.plan_id.in_(work_plan_ids))
            .scalar_subquery(),
            select(func.max(WorkDeadlineRequest.resolved_at))
            .join(WorkItem, WorkDeadlineRequest.work_item_id == WorkItem.id)
            .where(WorkItem.plan_id.in_(work_plan_ids))
            .scalar_subquery(),
        )
        timestamps = [ts for ts in self.session.execute(stmt).one() if ts is not None]
        return max(timestamps) if timestamps else None

    def load_fresh_risk_predictions(
        self,
        *,
        cycle_id: UUID,
        work_plan_ids: Sequence[UUID],
        model_version: str,
        now: datetime,
        ttl_seconds: int = 60,
    ) -> dict[UUID, KpiRiskPrediction] | None:
        if not work_plan_ids:
            return {}
        target_ids = list(dict.fromkeys(work_plan_ids))
        rows = self.session.scalars(
            select(KpiRiskPrediction)
            .where(
                KpiRiskPrediction.cycle_id == cycle_id,
                KpiRiskPrediction.work_plan_id.in_(target_ids),
                KpiRiskPrediction.model_version == model_version,
            )
            .order_by(KpiRiskPrediction.predicted_at.desc(), KpiRiskPrediction.id.asc())
        ).all()
        by_plan: dict[UUID, KpiRiskPrediction] = {}
        for row in rows:
            by_plan.setdefault(row.work_plan_id, row)

        if len(by_plan) != len(target_ids):
            return None

        earliest_predicted_at = min(row.predicted_at for row in by_plan.values())
        if earliest_predicted_at < now - timedelta(seconds=ttl_seconds):
            return None

        latest_activity = self._latest_plan_activity_at(target_ids)
        if latest_activity is not None and earliest_predicted_at < latest_activity:
            return None

        return by_plan

    def replace_risk_predictions(
        self,
        *,
        cycle_id: UUID,
        scored_items: list[tuple[PlanRiskInput, ScoredPlanRisk]],
        model_version: str,
        predicted_at: datetime | None = None,
    ) -> list[KpiRiskPrediction]:
        if not scored_items:
            return []
        if self.session.get_bind().dialect.name == "postgresql":
            lock_key = cycle_id.int & ((1 << 63) - 1)
            self.session.execute(
                text("SELECT pg_advisory_xact_lock(:lock_key)"),
                {"lock_key": lock_key},
            )
        plan_uuids = [UUID(item.work_plan_id) for item, _ in scored_items]
        self.session.execute(
            delete(KpiRiskPrediction).where(
                KpiRiskPrediction.cycle_id == cycle_id,
                KpiRiskPrediction.work_plan_id.in_(plan_uuids),
            )
        )
        ts = predicted_at or datetime.now(UTC)
        rows: list[KpiRiskPrediction] = []
        for item, scored in scored_items:
            row = KpiRiskPrediction(
                cycle_id=cycle_id,
                work_plan_id=UUID(item.work_plan_id),
                employee_id=UUID(item.employee_id),
                risk_score=Decimal(str(scored.risk_score)).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                ),
                risk_level=scored.risk_level,
                top_factors_json=scored.top_factors,
                model_version=model_version,
                predicted_at=ts,
            )
            self.session.add(row)
            rows.append(row)
        self.session.flush()
        return rows

    def _upsert_chunk(
        self,
        *,
        source_type: str,
        source_id: UUID,
        cycle_id: UUID,
        owner_employee_id: UUID | None,
        manager_employee_id: UUID | None,
        department_id: UUID | None,
        visibility_scope: str,
        content_text: str,
        embedding: list[float],
    ) -> None:
        now = datetime.now(UTC)
        stmt = (
            pg_insert(KnowledgeChunk)
            .values(
                source_type=source_type,
                source_id=source_id,
                cycle_id=cycle_id,
                owner_employee_id=owner_employee_id,
                manager_employee_id=manager_employee_id,
                department_id=department_id,
                visibility_scope=visibility_scope,
                content_text=content_text,
                embedding=embedding,
                updated_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_knowledge_chunks_source",
                set_={
                    "cycle_id": cycle_id,
                    "owner_employee_id": owner_employee_id,
                    "manager_employee_id": manager_employee_id,
                    "department_id": department_id,
                    "visibility_scope": visibility_scope,
                    "content_text": content_text,
                    "embedding": embedding,
                    "updated_at": now,
                },
            )
        )
        self.session.execute(stmt)

    def reindex_cycle_chunks(
        self,
        *,
        cycle_id: UUID,
        embed_passage: Callable[[str], list[float]],
    ) -> ReindexStats:
        counts = {
            "work_plan": 0,
            "work_submission": 0,
            "checkin": 0,
            "feedback_summary": 0,
        }
        suppressed_feedback = 0

        # 1. WorkPlan chunks
        plan_rows = self.session.execute(
            select(WorkPlan, CycleParticipant, Employee, Department.name)
            .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .outerjoin(Department, Employee.department_id == Department.id)
            .where(CycleParticipant.cycle_id == cycle_id)
        ).all()

        if plan_rows:
            plan_ids = [plan.id for plan, _, _, _ in plan_rows]
            revisions = {
                (rev.plan_id, rev.number): rev.objective
                for rev in self.session.scalars(
                    select(PlanRevision).where(PlanRevision.plan_id.in_(plan_ids))
                )
            }
            goals_by_plan_rev: dict[tuple[UUID, int], list[str]] = {}
            for goal in self.session.scalars(
                select(WorkGoal).where(WorkGoal.plan_id.in_(plan_ids))
            ):
                spec_def = goal.specification.get("definition")
                goal_name = (
                    str(spec_def.get("name", ""))
                    if isinstance(spec_def, dict)
                    else str(goal.specification.get("name", ""))
                )
                if goal_name:
                    goals_by_plan_rev.setdefault((goal.plan_id, goal.revision), []).append(
                        goal_name
                    )

            for plan, _participant, emp, dept_name in plan_rows:
                objective = revisions.get((plan.id, plan.revision), "")
                goal_names = goals_by_plan_rev.get((plan.id, plan.revision), [])
                dept_label = dept_name or "Chưa phân phòng ban"
                text_parts = [
                    f"Kế hoạch KPI của {emp.display_name} ({emp.employee_code}, {dept_label})",
                    f"Trạng thái: {plan.status}",
                ]
                if objective:
                    text_parts.append(f"Mục tiêu: {objective}")
                if goal_names:
                    text_parts.append(f"KPI: {', '.join(goal_names)}")
                content = ". ".join(text_parts)
                self._upsert_chunk(
                    source_type="work_plan",
                    source_id=plan.id,
                    cycle_id=cycle_id,
                    owner_employee_id=emp.id,
                    manager_employee_id=emp.manager_id,
                    department_id=emp.department_id,
                    visibility_scope="TEAM",
                    content_text=content,
                    embedding=embed_passage(content),
                )
                counts["work_plan"] += 1

        # 2. EvidenceSubmission chunks (work_submission)
        sub_rows = self.session.execute(
            select(EvidenceSubmission, WorkItem, Employee)
            .join(WorkItem, EvidenceSubmission.work_item_id == WorkItem.id)
            .join(WorkPlan, WorkItem.plan_id == WorkPlan.id)
            .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .where(CycleParticipant.cycle_id == cycle_id)
        ).all()
        for sub, item, emp in sub_rows:
            content = (
                f"Minh chứng công việc #{sub.number} của {emp.display_name} ({emp.employee_code}) "
                f"cho hạng mục '{item.title}': {sub.body}"
            )
            if sub.url:
                content = f"{content} (URL: {sub.url})"
            self._upsert_chunk(
                source_type="work_submission",
                source_id=sub.id,
                cycle_id=cycle_id,
                owner_employee_id=emp.id,
                manager_employee_id=emp.manager_id,
                department_id=emp.department_id,
                visibility_scope="TEAM",
                content_text=content,
                embedding=embed_passage(content),
            )
            counts["work_submission"] += 1

        # 3. Check-in chunks (published check-ins + shared preparations ONLY)
        checkin_rows = self.session.execute(
            select(Checkin, Employee)
            .join(WorkPlan, Checkin.plan_id == WorkPlan.id)
            .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .where(CycleParticipant.cycle_id == cycle_id)
        ).all()
        if checkin_rows:
            checkin_ids = [c.id for c, _ in checkin_rows]
            pubs_by_checkin: dict[UUID, list[CheckinPublication]] = {}
            for pub in self.session.scalars(
                select(CheckinPublication)
                .where(CheckinPublication.checkin_id.in_(checkin_ids))
                .order_by(CheckinPublication.checkin_id.asc(), CheckinPublication.number.desc())
            ):
                pubs_by_checkin.setdefault(pub.checkin_id, []).append(pub)
            shared_preps_by_checkin: dict[UUID, list[str]] = {}
            for prep in self.session.scalars(
                select(CheckinPreparation).where(
                    CheckinPreparation.checkin_id.in_(checkin_ids),
                    CheckinPreparation.shared.is_(True),
                )
            ):
                shared_preps_by_checkin.setdefault(prep.checkin_id, []).append(prep.body)

            for checkin, emp in checkin_rows:
                pubs = pubs_by_checkin.get(checkin.id, [])
                preps = shared_preps_by_checkin.get(checkin.id, [])
                if not pubs and not preps:
                    continue
                parts = [
                    f"Check-in '{checkin.title}' của {emp.display_name} ({emp.employee_code})",
                    f"Giai đoạn {checkin.period_start} đến {checkin.period_end} ({checkin.status})",
                ]
                if pubs:
                    parts.append(f"Kết luận công bố: {pubs[0].body}")
                if preps:
                    parts.append(f"Chuẩn bị chia sẻ: {' | '.join(preps)}")
                content = ". ".join(parts)
                self._upsert_chunk(
                    source_type="checkin",
                    source_id=checkin.id,
                    cycle_id=cycle_id,
                    owner_employee_id=emp.id,
                    manager_employee_id=emp.manager_id,
                    department_id=emp.department_id,
                    visibility_scope="TEAM",
                    content_text=content,
                    embedding=embed_passage(content),
                )
                counts["checkin"] += 1

        # 4. Feedback summary chunks (ONLY >= 3 submitted responses; NEVER raw private comments)
        participants = self.session.execute(
            select(CycleParticipant, Employee)
            .join(Employee, CycleParticipant.employee_id == Employee.id)
            .where(CycleParticipant.cycle_id == cycle_id)
        ).all()
        if participants:
            participant_ids = [p.id for p, _ in participants]
            fb_rows = self.session.execute(
                select(FeedbackAssignment, Feedback)
                .join(Feedback, Feedback.assignment_id == FeedbackAssignment.id)
                .where(
                    FeedbackAssignment.participant_id.in_(participant_ids),
                    FeedbackAssignment.status == AssignmentStatus.SUBMITTED,
                )
            ).all()
            fb_by_participant: dict[UUID, list[tuple[Relationship, int]]] = {}
            for assignment, fb in fb_rows:
                fb_by_participant.setdefault(assignment.participant_id, []).append(
                    (assignment.relationship, fb.rating)
                )

            for participant, emp in participants:
                items = fb_by_participant.get(participant.id, [])
                if len(items) < 3:
                    suppressed_feedback += 1
                    self.session.execute(
                        delete(KnowledgeChunk).where(
                            KnowledgeChunk.source_type == "feedback_summary",
                            KnowledgeChunk.source_id == participant.id,
                        )
                    )
                    continue

                overall_mean = round(sum(r for _, r in items) / len(items), 2)
                group_parts: list[str] = []
                for rel in Relationship:
                    rel_ratings = [r for rel_item, r in items if rel_item == rel]
                    if not rel_ratings:
                        continue
                    if (
                        rel in (Relationship.PEER, Relationship.SUBORDINATE)
                        and len(rel_ratings) < 3
                    ):
                        continue
                    rel_mean = round(sum(rel_ratings) / len(rel_ratings), 2)
                    group_parts.append(f"{rel.value}: {rel_mean}/5 ({len(rel_ratings)} phiếu)")

                summary_text = (
                    f"Tổng hợp phản hồi ẩn danh của {emp.display_name} ({emp.employee_code}): "
                    f"{len(items)} phiếu hợp lệ, điểm trung bình {overall_mean}/5."
                )
                if group_parts:
                    summary_text = (
                        f"{summary_text} Chi tiết nhóm đủ ngưỡng: {'; '.join(group_parts)}."
                    )

                self._upsert_chunk(
                    source_type="feedback_summary",
                    source_id=participant.id,
                    cycle_id=cycle_id,
                    owner_employee_id=emp.id,
                    manager_employee_id=emp.manager_id,
                    department_id=emp.department_id,
                    visibility_scope="HR_ALL",
                    content_text=summary_text,
                    embedding=embed_passage(summary_text),
                )
                counts["feedback_summary"] += 1

        self.session.flush()
        total = sum(counts.values())
        return ReindexStats(
            cycle_id=cycle_id,
            chunks_indexed=total,
            by_source_type=counts,
            feedback_summaries_included=counts["feedback_summary"],
            feedback_summaries_suppressed=suppressed_feedback,
        )

    def search_knowledge_chunks(
        self,
        *,
        query_embedding: list[float],
        user: User,
        employee: Employee | None,
        cycle_id: UUID | None,
        limit: int,
    ) -> tuple[list[tuple[KnowledgeChunk, float]], Literal["SELF", "TEAM", "ALL"]]:
        scope = _role_scope_label(user.role)
        filters: list[ColumnElement[bool]] = []

        # CRITICAL SECURITY: apply RBAC SQL WHERE filter BEFORE pgvector <=> ordering!
        if user.role == UserRole.EMPLOYEE:
            if employee is None:
                return [], scope
            filters.append(KnowledgeChunk.owner_employee_id == employee.id)
        elif user.role == UserRole.MANAGER:
            if employee is None:
                return [], scope
            filters.append(
                or_(
                    KnowledgeChunk.manager_employee_id == employee.id,
                    KnowledgeChunk.owner_employee_id == employee.id,
                )
            )
        # HR and ADMIN are cycle-wide (no owner/manager restriction)

        if cycle_id is not None:
            filters.append(KnowledgeChunk.cycle_id == cycle_id)

        distance_expr = KnowledgeChunk.embedding.cosine_distance(query_embedding).label("distance")
        stmt = (
            select(KnowledgeChunk, distance_expr)
            .where(*filters)
            .order_by(distance_expr.asc())
            .limit(limit)
        )
        rows = self.session.execute(stmt).all()
        results: list[tuple[KnowledgeChunk, float]] = []
        for chunk, distance in rows:
            dist_val = float(cast(float, distance))
            similarity = round(max(0.0, min(1.0, 1.0 - dist_val)), 4)
            results.append((chunk, similarity))
        return results, scope
