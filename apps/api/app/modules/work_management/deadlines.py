"""Employee-requested extensions; no mutation of KPI rules or numeric evidence."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text

from app.core.domain_writes import CsrfCheck, require_version
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.employees.models import Employee
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.users.models import User
from app.modules.work_management.models import WorkDeadlineRequest, WorkItem, WorkPlan
from app.modules.work_management.schemas import DeadlineDecisionInput, DeadlineRequestInput
from app.modules.work_management.service import WorkService


class DeadlineService(WorkService):
    def eligible(
        self, work: WorkItem, plan: WorkPlan, employee: Employee, cycle: ReviewCycle
    ) -> bool:
        participant = self.session.get(CycleParticipant, plan.participant_id)
        schedule = cycle.workflow_schedule
        manager = self.repo.manager(employee)
        return bool(
            cycle.status == "ACTIVE"
            and schedule
            and participant
            and participant.finalized_at is None
            and plan.status == "APPROVED"
            and plan.acknowledged_revision == plan.revision
            and self.repo.operational(employee)
            and manager
            and manager.id == work.reviewer_id
            and work.status in {"TODO", "IN_PROGRESS", "CHANGES_REQUESTED"}
            and datetime.now(UTC) < datetime.fromisoformat(str(schedule["input_cutoff_at"]))
        )

    @staticmethod
    def validate_due(work: WorkItem, cycle: ReviewCycle, proposed: datetime) -> None:
        assert cycle.workflow_schedule is not None
        zone = ZoneInfo(str(cycle.workflow_schedule["timezone"]))
        if (
            proposed <= max(work.due_at, datetime.now(UTC))
            or not cycle.start_date <= proposed.astimezone(zone).date() <= cycle.end_date
        ):
            raise ApiError(
                422,
                "invalid_extension_deadline",
                "Extension must be future, after current deadline and inside cycle",
            )

    def list_requests(self, user: User, identifier: UUID, page: int) -> dict[str, Any]:
        with self.transaction():
            if not self.join_existing:
                self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            work, plan, employee, cycle = self.load_work(user, identifier)
            base = select(WorkDeadlineRequest).where(WorkDeadlineRequest.work_item_id == work.id)
            rows = self.session.scalars(
                base.order_by(WorkDeadlineRequest.base_version.desc())
                .offset((page - 1) * 20)
                .limit(20)
            ).all()
            first = self.session.scalar(base.order_by(WorkDeadlineRequest.base_version).limit(1))
            pending = self.session.scalar(base.where(WorkDeadlineRequest.status == "PENDING"))
            eligible = self.eligible(work, plan, employee, cycle)
            identities = {
                identifier
                for row in rows
                for identifier in (row.requested_by, row.reviewer_id, row.resolved_by)
                if identifier is not None
            }
            names = dict(
                self.session.execute(
                    select(User.id, User.email).where(User.id.in_(identities))
                ).all()
            )
            items = []
            for row in rows:
                actions = []
                if eligible and row.status == "PENDING" and row.from_due_at == work.due_at:
                    if user.id == row.requested_by == employee.user_id:
                        actions = ["withdraw"]
                    elif user.id == row.reviewer_id == work.reviewer_id:
                        actions = (["approve"] if row.to_due_at > datetime.now(UTC) else []) + [
                            "reject"
                        ]
                items.append(
                    {
                        key: getattr(row, key)
                        for key in (
                            "id",
                            "from_due_at",
                            "to_due_at",
                            "reason",
                            "requested_at",
                            "status",
                            "decision_reason",
                            "resolved_at",
                        )
                    }
                    | {
                        "actions": actions,
                        "requester": names.get(row.requested_by, ""),
                        "reviewer": names.get(row.reviewer_id, ""),
                        "resolver": names.get(row.resolved_by) if row.resolved_by else None,
                    }
                )
            return {
                "items": items,
                "page": page,
                "page_size": 20,
                "total": self.session.scalar(select(func.count()).select_from(base.subquery())),
                "original_due_at": first.from_due_at if first else work.due_at,
                "effective_due_at": work.due_at,
                "version": work.version,
                "can_request": eligible and user.id == employee.user_id and not pending,
                "actionable": eligible,
            }

    def request(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: DeadlineRequestInput,
        request_id: str,
    ) -> dict[str, Any]:
        with self.transaction():
            actor = self.authorize(context, csrf, identifier, "work")
            work, plan, employee, cycle = self.load_work(actor, identifier, lock=True)
            if self.replay(actor, data, identifier, "deadline_request"):
                return self.work_view(work, employee, cycle, actor)
            require_version(work.version, data.expected_version)
            if actor.id != employee.user_id:
                raise ApiError(403, "forbidden", "Only the work owner may request an extension")
            if not self.eligible(work, plan, employee, cycle):
                raise ApiError(409, "deadline_change_unavailable", "Extension window is closed")
            self.validate_due(work, cycle, data.proposed_due_at)
            if self.session.scalar(
                select(WorkDeadlineRequest.id).where(
                    WorkDeadlineRequest.work_item_id == work.id,
                    WorkDeadlineRequest.status == "PENDING",
                )
            ):
                raise ApiError(409, "deadline_request_pending", "Resolve the pending request first")
            self.session.add(
                WorkDeadlineRequest(
                    work_item_id=work.id,
                    client_request_id=data.client_request_id,
                    base_version=work.version,
                    requested_by=actor.id,
                    reviewer_id=work.reviewer_id,
                    from_due_at=work.due_at,
                    to_due_at=data.proposed_due_at,
                    reason=data.reason,
                    requested_at=datetime.now(UTC),
                )
            )
            work.version += 1
            self.record(
                actor,
                plan,
                employee,
                data,
                identifier,
                "deadline_request",
                request_id,
                text=f"{work.due_at.isoformat()} → {data.proposed_due_at.isoformat()}\n"
                + data.reason,
                work=work,
                notify=True,
            )
            return self.work_view(work, employee, cycle, actor)

    def decide(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: DeadlineDecisionInput,
        request_id: str,
    ) -> dict[str, Any]:
        with self.transaction():
            actor = self.authorize(context, csrf, identifier, "work")
            work, plan, employee, cycle = self.load_work(actor, identifier, lock=True)
            kind = "deadline_" + data.action
            if self.replay(actor, data, identifier, kind):
                return self.work_view(work, employee, cycle, actor)
            require_version(work.version, data.expected_version)
            row = self.session.scalar(
                select(WorkDeadlineRequest)
                .where(
                    WorkDeadlineRequest.id == data.request_id,
                    WorkDeadlineRequest.work_item_id == work.id,
                )
                .with_for_update()
            )
            if row is None:
                raise ApiError(404, "work_not_found", "Request not found")
            if data.action == "withdraw":
                if actor.id != row.requested_by or actor.id != employee.user_id:
                    raise ApiError(403, "forbidden", "Only the requester may withdraw")
            else:
                self.repo.require_manager(employee, actor)
                if actor.id != row.reviewer_id or actor.id != work.reviewer_id:
                    raise ApiError(403, "forbidden", "The assigned reviewer is required")
            if not self.eligible(work, plan, employee, cycle) or row.status != "PENDING":
                raise ApiError(
                    409, "deadline_change_unavailable", "Request is no longer actionable"
                )
            if row.from_due_at != work.due_at:
                raise ApiError(409, "deadline_source_changed", "The source deadline changed")
            if data.action == "approve":
                self.validate_due(work, cycle, row.to_due_at)
                work.due_at = row.to_due_at
            row.status = {"approve": "APPROVED", "reject": "REJECTED", "withdraw": "WITHDRAWN"}[
                data.action
            ]
            row.resolved_by, row.decision_reason = actor.id, data.reason
            row.resolved_at = datetime.now(UTC)
            work.version += 1
            self.record(
                actor,
                plan,
                employee,
                data,
                identifier,
                kind,
                request_id,
                text=f"{row.from_due_at.isoformat()} → {row.to_due_at.isoformat()}\n" + data.reason,
                work=work,
                notify=True,
            )
            return self.work_view(work, employee, cycle, actor)
