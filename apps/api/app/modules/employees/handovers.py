"""HR-controlled immediate handover. All writes share the organization guard."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.domain_writes import CsrfCheck, authorize_domain_write
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.audit.service import AuditWriter
from app.modules.employees.handover_models import ManagerHandover
from app.modules.employees.handover_schemas import HandoverConfirm, HandoverPreview
from app.modules.employees.models import Employee
from app.modules.employees.repository import EmployeeRepository
from app.modules.feedback.models import FeedbackAssignment
from app.modules.notifications.delivery import signal
from app.modules.notifications.models import Notification
from app.modules.organization.repository import OrganizationRepository
from app.modules.progress.aggregation import digest
from app.modules.progress.models import Checkin, CheckinAction, Measurement
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import (
    GoalAmendment,
    WorkDeadlineRequest,
    WorkItem,
    WorkPlan,
)


def fail(code: str, message: str, status: int = 409) -> None:
    raise ApiError(status, code, message)


class HandoverService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def authorize(
        self, context: AuthContext, csrf: CsrfCheck, employee_id: UUID, new_id: UUID
    ) -> User:
        OrganizationRepository(self.session).lock_guard()
        ids = self.session.scalars(
            select(Employee.user_id).where(
                Employee.id.in_(
                    [
                        employee_id,
                        new_id,
                        self.session.scalar(
                            select(Employee.manager_id).where(Employee.id == employee_id)
                        ),
                    ]
                ),
                Employee.user_id.is_not(None),
            )
        ).all()
        return authorize_domain_write(
            self.session,
            context,
            csrf,
            (UserRole.HR,),
            {identifier for identifier in ids if identifier},
        )

    def context(
        self, employee_id: UUID, data: HandoverPreview
    ) -> tuple[Employee, Employee, Employee]:
        employee = self.session.get(Employee, employee_id, populate_existing=True)
        if employee is None:
            fail("employee_not_found", "Employee not found", 404)
        assert employee is not None
        if employee.updated_at != data.expected_updated_at:
            fail("handover_preview_stale", "Employee changed; review the impact again")
        old = self.session.get(Employee, employee.manager_id) if employee.manager_id else None
        new = self.session.get(Employee, data.new_manager_id)
        account = self.session.get(User, new.user_id) if new and new.user_id else None
        subject = self.session.get(User, employee.user_id) if employee.user_id else None
        if not old or not old.user_id or not new or not account or not subject:
            fail(
                "handover_identity_unavailable", "Linked employee and manager accounts are required"
            )
        assert old and new and account and subject
        if (
            new.id == old.id
            or employee.employment_status != "ACTIVE"
            or not subject.is_active
            or subject.role not in {UserRole.MANAGER, UserRole.EMPLOYEE}
        ):
            fail("handover_identity_unavailable", "Select a different operational manager")
        if (
            new.employment_status != "ACTIVE"
            or not account.is_active
            or account.role != UserRole.MANAGER
        ):
            fail(
                "handover_identity_unavailable",
                "Receiving manager must be active with MANAGER role",
            )
        if EmployeeRepository(self.session).would_cycle(employee.id, new.id):
            fail("reporting_cycle", "Reporting relationship creates a cycle")
        return employee, old, new

    def inventory(
        self, employee: Employee, old: Employee, new: Employee, *, lock: bool
    ) -> dict[str, Any]:
        pairs = self.session.execute(
            select(CycleParticipant, ReviewCycle)
            .join(ReviewCycle)
            .where(
                CycleParticipant.employee_id == employee.id,
                CycleParticipant.finalized_at.is_(None),
                ReviewCycle.status.in_(["DRAFT", "ACTIVE"]),
            )
            .order_by(ReviewCycle.id, CycleParticipant.id)
            .limit(31)
        ).all()
        if len(pairs) > 30:
            fail("handover_scope_limit", "At most 30 open participants per handover")
        if lock:
            for model, ids in (
                (ReviewCycle, sorted({c.id for _, c in pairs})),
                (CycleParticipant, sorted(p.id for p, _ in pairs)),
            ):
                self.session.scalars(
                    select(model)
                    .where(model.id.in_(ids))
                    .order_by(model.id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                ).all()
        participants = [p for p, c in pairs if c.workflow_mode == "CONTINUOUS"]
        plans = list(
            self.session.scalars(
                select(WorkPlan)
                .where(WorkPlan.participant_id.in_([p.id for p in participants]))
                .order_by(WorkPlan.id)
                .with_for_update()
                if lock
                else select(WorkPlan)
                .where(WorkPlan.participant_id.in_([p.id for p in participants]))
                .order_by(WorkPlan.id)
            )
        )
        plan_ids = [p.id for p in plans]

        def rows(model: Any, condition: Any) -> list[Any]:
            query = select(model).where(condition).order_by(model.id).limit(2001)
            if lock:
                query = query.with_for_update().execution_options(populate_existing=True)
            result = list(self.session.scalars(query))
            if len(result) > 2000:
                fail(
                    "handover_scope_limit",
                    "Too many responsibility rows; handover requires a bounded scope",
                )
            return result

        works = rows(WorkItem, WorkItem.plan_id.in_(plan_ids))
        support = rows(
            CheckinAction,
            CheckinAction.plan_id.in_(plan_ids)
            & CheckinAction.status.not_in(["DONE", "CANCELLED"]),
        )
        meetings = rows(Checkin, Checkin.plan_id.in_(plan_ids))
        goals = rows(
            GoalAmendment, GoalAmendment.plan_id.in_(plan_ids) & (GoalAmendment.status == "PENDING")
        )
        deadlines = rows(
            WorkDeadlineRequest,
            WorkDeadlineRequest.work_item_id.in_([w.id for w in works])
            & (WorkDeadlineRequest.status == "PENDING"),
        )
        feedback = rows(
            FeedbackAssignment, FeedbackAssignment.participant_id.in_([p.id for p, _ in pairs])
        )
        blockers = []
        replacements = []
        now = datetime.now(UTC)
        for participant, cycle in pairs:
            own = [r for r in feedback if r.participant_id == participant.id]
            pending = [r for r in own if r.relationship == "MANAGER" and r.status == "OPEN"]
            if cycle.workflow_mode == "LEGACY":
                if cycle.status == "ACTIVE":
                    blockers.append({"code": "active_legacy_cycle", "cycle": cycle.name})
                continue
            for row in pending:
                cutoff = (
                    datetime.fromisoformat(str((cycle.workflow_schedule or {})["input_cutoff_at"]))
                    if cycle.workflow_schedule
                    else None
                )
                if row.reviewer_id != old.user_id:
                    blockers.append({"code": "feedback_manager_mismatch", "cycle": cycle.name})
                elif not cutoff or now >= cutoff or (row.due_at is not None and now >= row.due_at):
                    blockers.append({"code": "feedback_deadline_passed", "cycle": cycle.name})
                elif any(r.reviewer_id == new.user_id for r in own):
                    blockers.append(
                        {"code": "feedback_receiver_already_assigned", "cycle": cycle.name}
                    )
                else:
                    replacements.append(row)
        if any(w.reviewer_id != old.user_id for w in works):
            blockers.append({"code": "work_reviewer_mismatch"})
        if any({a.owner_id, a.reviewer_id} != {employee.user_id, old.user_id} for a in support):
            blockers.append({"code": "support_identity_mismatch"})
        manifest = {
            "employee": [
                str(employee.id),
                employee.updated_at.isoformat(),
                str(employee.manager_id),
            ],
            "cycles": [
                [str(c.id), c.version, c.status, c.workflow_mode.value, c.workflow_schedule]
                for _, c in pairs
            ],
            "participants": [
                [str(p.id), p.evidence_version, str(p.finalized_at)] for p, _ in pairs
            ],
            "plans": [
                [
                    str(p.id),
                    p.version,
                    p.measurement_version,
                    p.revision,
                    p.status,
                    p.acknowledged_revision,
                ]
                for p in plans
            ],
            "works": [[str(w.id), w.version, w.status, str(w.reviewer_id)] for w in works],
            "support": [
                [str(a.id), a.version, a.status, str(a.owner_id), str(a.reviewer_id)]
                for a in support
            ],
            "meetings": [[str(m.id), m.version, m.status, m.publication] for m in meetings],
            "goals": [str(r.id) for r in goals],
            "deadlines": [str(r.id) for r in deadlines],
            "feedback": [
                [str(r.id), r.version, r.status.value, r.relationship.value] for r in feedback
            ],
        }
        summary = {
            "employee_name": employee.display_name,
            "old_manager": old.display_name,
            "new_manager": new.display_name,
            "counts": {
                "plans": len(plans),
                "work": len(works),
                "open_work": sum(w.status not in {"ACCEPTED", "CANCELLED"} for w in works),
                "support": len(support),
                "measurements": self.session.scalar(
                    select(func.count())
                    .select_from(Measurement)
                    .where(Measurement.plan_id.in_(plan_ids))
                )
                or 0,
                "goal_requests": len(goals),
                "deadline_requests": len(deadlines),
                "feedback": len(replacements),
            },
            "cycles": [{"id": str(c.id), "name": c.name, "status": c.status} for _, c in pairs],
        }
        return dict(
            manifest=manifest,
            summary=summary,
            blockers=blockers,
            plans=plans,
            participants=participants,
            works=works,
            support=support,
            meetings=meetings,
            goals=goals,
            deadlines=deadlines,
            replacements=replacements,
        )

    def preview(
        self, employee_id: UUID, data: HandoverPreview, context: AuthContext, csrf: CsrfCheck
    ) -> dict[str, Any]:
        with self.session.begin():
            self.authorize(context, csrf, employee_id, data.new_manager_id)
            employee, old, new = self.context(employee_id, data)
            inventory = self.inventory(employee, old, new, lock=True)
            return self.impact(employee, old, new, data, inventory)

    @staticmethod
    def impact(
        employee: Employee,
        old: Employee,
        new: Employee,
        data: HandoverPreview,
        inventory: dict[str, Any],
    ) -> dict[str, Any]:
        result = {
            "employee_id": str(employee.id),
            "old_manager_id": str(old.id),
            "new_manager_id": str(new.id),
            "reason": data.reason,
            **inventory["summary"],
            "blockers": inventory["blockers"],
        }
        return {
            **result,
            "preview_hash": digest({"result": result, "manifest": inventory["manifest"]}),
        }

    def confirm(
        self,
        employee_id: UUID,
        data: HandoverConfirm,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        with self.session.begin():
            actor = self.authorize(context, csrf, employee_id, data.new_manager_id)
            signature = digest(
                {"employee_id": str(employee_id), "command": data.model_dump(mode="json")}
            )
            previous = self.session.scalar(
                select(ManagerHandover).where(
                    ManagerHandover.requested_by == actor.id,
                    ManagerHandover.client_request_id == data.client_request_id,
                )
            )
            if previous:
                if previous.request_hash != signature:
                    fail("request_id_conflict", "Request ID was used for other content")
                return self.present(previous)
            employee, old, new = self.context(employee_id, data)
            inventory = self.inventory(employee, old, new, lock=True)
            impact = self.impact(employee, old, new, data, inventory)
            if impact["preview_hash"] != data.preview_hash:
                fail("handover_preview_stale", "Responsibilities changed; review a fresh preview")
            if inventory["blockers"]:
                fail("handover_blocked", "Resolve the listed blockers before handing over")
            now = datetime.now(UTC)
            assert employee.user_id and old.user_id and new.user_id
            record = ManagerHandover(
                id=uuid4(),
                employee_id=employee.id,
                employee_user_id=employee.user_id,
                old_manager_id=old.id,
                new_manager_id=new.id,
                old_manager_user_id=old.user_id,
                new_manager_user_id=new.user_id,
                requested_by=actor.id,
                client_request_id=data.client_request_id,
                request_hash=signature,
                reason=data.reason,
                effective_at=now,
                manifest=inventory["manifest"],
                summary=inventory["summary"],
            )
            self.session.add(record)
            self.session.flush()
            for row in [*inventory["goals"], *inventory["deadlines"]]:
                row.status, row.handover_id = "SUPERSEDED", record.id
                row.resolved_by, row.resolved_at = actor.id, now
                row.decision_reason = "Dừng đề nghị do bàn giao quản lý: " + data.reason
            self.session.flush()
            employee.manager_id, employee.updated_at = new.id, now
            for plan in inventory["plans"]:
                plan.version += 1
            for work in inventory["works"]:
                work.reviewer_id, work.version = new.user_id, work.version + 1
            for action in inventory["support"]:
                if action.owner_id == old.user_id:
                    action.owner_id = new.user_id
                if action.reviewer_id == old.user_id:
                    action.reviewer_id = new.user_id
                action.version += 1
            for meeting in inventory["meetings"]:
                if meeting.status != "CANCELLED":
                    meeting.version += 1
            for old_assignment in inventory["replacements"]:
                old_assignment.status, old_assignment.version = (
                    "CANCELLED",
                    old_assignment.version + 1,
                )
            self.session.flush()
            for old_assignment in inventory["replacements"]:
                self.session.add(
                    FeedbackAssignment(
                        participant_id=old_assignment.participant_id,
                        reviewer_id=new.user_id,
                        reviewer_employee_id=new.id,
                        relationship="MANAGER",
                        required=True,
                        due_at=old_assignment.due_at,
                        status="OPEN",
                        version=1,
                        eligibility_snapshot={
                            "schema_version": 1,
                            "rule_version": 1,
                            "source": "HANDOVER",
                            "handover_id": str(record.id),
                            "previous_assignment_id": str(old_assignment.id),
                            "reviewer_id": str(new.user_id),
                            "reviewer_employee_id": str(new.id),
                            "relationship": "MANAGER",
                            "participant_id": str(old_assignment.participant_id),
                        },
                    )
                )
            for participant in inventory["participants"]:
                participant.evidence_version += 1
            audit = AuditWriter().record(
                self.session,
                actor.id,
                "employee.manager_handover",
                "manager_handover",
                str(record.id),
                request_id,
                {
                    "employee_code": employee.employee_code,
                    "previous_manager_id": str(old.id),
                    "manager_id": str(new.id),
                },
            )
            recipients = {employee.user_id, old.user_id, new.user_id, actor.id}
            for user in self.session.scalars(
                select(User).where(User.id.in_(recipients), User.is_active)
            ):
                if user.id != actor.id:
                    self.session.add(
                        Notification(
                            event_id=audit.id,
                            recipient_id=user.id,
                            recipient_role=user.role.value,
                            kind="employee.manager_handover",
                            employee_id=employee.id,
                            handover_id=record.id,
                        )
                    )
            signal(self.session, recipients)
            self.session.flush()
            return self.present(record)

    @staticmethod
    def present(row: ManagerHandover) -> dict[str, Any]:
        return {
            "id": row.id,
            "employee_id": row.employee_id,
            "old_manager_id": row.old_manager_id,
            "new_manager_id": row.new_manager_id,
            "reason": row.reason,
            "effective_at": row.effective_at,
            **row.summary,
        }

    def detail(self, identifier: UUID, actor: User) -> dict[str, Any]:
        with self.session.begin():
            row = self.session.get(ManagerHandover, identifier)
            employee = self.session.get(Employee, row.employee_id) if row else None
            manager = (
                self.session.get(Employee, employee.manager_id)
                if employee and employee.manager_id
                else None
            )
            current_manager = bool(
                manager
                and manager.user_id == actor.id
                and manager.employment_status == "ACTIVE"
                and actor.role == UserRole.MANAGER
            )
            if (
                not row
                or actor.role == UserRole.ADMIN
                or (
                    actor.role != UserRole.HR
                    and not current_manager
                    and actor.id
                    not in {row.employee_user_id, row.old_manager_user_id, row.new_manager_user_id}
                )
            ):
                fail("handover_not_found", "Handover not found", 404)
            assert row
            return self.present(row)

    def history(self, employee_id: UUID, actor: User, page: int) -> dict[str, Any]:
        with self.session.begin():
            employee = self.session.get(Employee, employee_id)
            manager = (
                self.session.get(Employee, employee.manager_id)
                if employee and employee.manager_id
                else None
            )
            if (
                not employee
                or actor.role == UserRole.ADMIN
                or (
                    actor.role != UserRole.HR
                    and actor.id != employee.user_id
                    and not (
                        manager
                        and manager.user_id == actor.id
                        and manager.employment_status == "ACTIVE"
                        and actor.role == UserRole.MANAGER
                    )
                )
            ):
                fail("employee_not_found", "Employee not found", 404)
            query = select(ManagerHandover).where(ManagerHandover.employee_id == employee_id)
            items = self.session.scalars(
                query.order_by(ManagerHandover.effective_at.desc(), ManagerHandover.id)
                .offset((page - 1) * 20)
                .limit(20)
            )
            return {
                "items": [self.present(row) for row in items],
                "page": page,
                "page_size": 20,
                "total": self.session.scalar(select(func.count()).select_from(query.subquery())),
            }
