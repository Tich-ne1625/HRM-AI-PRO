"""Explicit manager proposal and employee consent; no mutation of measurement rules."""

from datetime import UTC, datetime
from fractions import Fraction
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, text

from app.core.domain_writes import CsrfCheck, require_version
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.employees.models import Employee
from app.modules.performance.engine import money
from app.modules.progress.aggregation import digest, validate_rule
from app.modules.progress.models import Measurement
from app.modules.progress.service import ProgressService
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle
from app.modules.review_settlement.engine import score_goal
from app.modules.settings.schemas import ScoringPolicy
from app.modules.users.models import User
from app.modules.work_management.goal_schemas import (
    GoalDecisionInput,
    GoalPreviewInput,
    GoalRequestInput,
    GoalTermsInput,
)
from app.modules.work_management.goal_terms import canonical_terms, specifications
from app.modules.work_management.models import GoalAmendment, WorkPlan
from app.modules.work_management.service import WorkService


def unavailable() -> None:
    raise ApiError(409, "goal_change_unavailable", "Goal amendments are not actionable now")


class GoalAmendmentService(WorkService):
    def eligible(self, plan: WorkPlan, employee: Employee, cycle: ReviewCycle) -> bool:
        participant = self.session.get(CycleParticipant, plan.participant_id)
        return bool(
            cycle.status == "ACTIVE"
            and plan.status == "APPROVED"
            and plan.acknowledged_revision == plan.revision
            and participant
            and participant.finalized_at is None
            and self.repo.operational(employee)
            and cycle.workflow_schedule
            and datetime.now(UTC)
            < datetime.fromisoformat(str(cycle.workflow_schedule["input_cutoff_at"]))
        )

    @staticmethod
    def versions(plan: WorkPlan, data: Any) -> None:
        require_version(plan.version, data.expected_version)
        if plan.measurement_version != data.expected_measurement_version:
            raise ApiError(
                409, "goal_change_preview_stale", "Measurements changed; review the impact again"
            )

    def request_row(self, plan: WorkPlan, identifier: UUID, *, lock: bool = False) -> GoalAmendment:
        query = select(GoalAmendment).where(
            GoalAmendment.id == identifier, GoalAmendment.plan_id == plan.id
        )
        if lock:
            query = query.with_for_update()
        row = self.session.scalar(query)
        if row is None:
            raise ApiError(404, "work_not_found", "Goal amendment not found")
        return row

    def pending(self, plan: WorkPlan) -> GoalAmendment | None:
        return self.session.scalar(
            select(GoalAmendment).where(
                GoalAmendment.plan_id == plan.id, GoalAmendment.status == "PENDING"
            )
        )

    def bound(self, row: GoalAmendment, employee: Employee) -> bool:
        manager = self.repo.manager(employee)
        return bool(
            manager and row.requested_by == manager.id and row.recipient_id == employee.user_id
        )

    def impact(
        self, plan: WorkPlan, cycle: ReviewCycle, terms: list[dict[str, str]], reason: str
    ) -> dict[str, Any]:
        if (
            self.session.scalar(
                select(func.count()).select_from(Measurement).where(Measurement.plan_id == plan.id)
            )
            or 0
        ) > 5000:
            raise ApiError(
                409, "goal_change_source_limit", "Too many sources for an amendment preview"
            )
        specs = specifications(self.session, plan)
        updates = {UUID(row["goal_id"]): row for row in terms}
        if len(updates) != len(terms) or set(updates) != set(specs):
            raise ApiError(422, "invalid_goal_change", "Keep exactly the current goal identities")
        if sum(Fraction(row["weight"]) for row in terms) != 100:
            raise ApiError(422, "invalid_goal_change", "Weights must total exactly 100")
        before = canonical_terms(specs)
        if before == terms:
            raise ApiError(422, "goal_change_noop", "Change at least one target or weight")
        policy = ScoringPolicy.model_validate(cycle.scoring_policy_snapshot)
        cap = Fraction(policy.kpi_cap) if policy.kpi_cap is not None else None
        snapshot = ProgressService(self.session).snapshot_data(plan)
        snapshot.pop("known_at")
        rows, old_total, new_total, complete = [], Fraction(0), Fraction(0), True
        for goal in snapshot["goals"]:
            identifier = UUID(goal["goal_id"])
            old = specs[identifier]
            new = dict(
                old, target=updates[identifier]["target"], weight=updates[identifier]["weight"]
            )
            try:
                validate_rule(new)
                left = right = None
                if goal["actual"] is None:
                    complete = False
                else:
                    actual = dict(goal, direction=old["definition"]["direction"])
                    a, left = score_goal(
                        dict(actual, target=old["target"], weight=old["weight"]), cap
                    )
                    b, right = score_goal(
                        dict(actual, target=new["target"], weight=new["weight"]), cap
                    )
                    old_total += a
                    new_total += b
            except (ValueError, ZeroDivisionError) as exc:
                raise ApiError(422, "invalid_goal_change", str(exc)) from exc
            rows.append(
                {
                    "goal_id": str(identifier),
                    "name": goal["name"],
                    "direction": old["definition"]["direction"],
                    "unit": goal["unit"],
                    "actual": goal["actual"],
                    "data_status": goal["data_status"],
                    "source_count": goal["source_count"],
                    "before_target": str(old["target"]),
                    "after_target": str(new["target"]),
                    "before_weight": str(old["weight"]),
                    "after_weight": str(new["weight"]),
                    "before": left,
                    "after": right,
                }
            )
        result = {
            "algorithm": "goal-amendment-preview-1",
            "scope": "WHOLE_CYCLE",
            "plan_version": plan.version,
            "measurement_version": plan.measurement_version,
            "before_terms": before,
            "after_terms": terms,
            "reason": reason,
            "goals": rows,
            "before_kpi_score": money(old_total) if complete else None,
            "after_kpi_score": money(new_total) if complete else None,
        }
        result["preview_hash"] = digest(
            {
                "preview": result,
                "sources": snapshot,
                "plan_id": str(plan.id),
                "policy": cycle.scoring_policy_snapshot,
            }
        )
        return result

    @staticmethod
    def terms(inputs: list[GoalTermsInput]) -> list[dict[str, str]]:
        return sorted(
            [row.model_dump(mode="json") for row in inputs], key=lambda row: row["goal_id"]
        )

    def preview(
        self, context: AuthContext, csrf: CsrfCheck, identifier: UUID, data: GoalPreviewInput
    ) -> dict[str, Any]:
        with self.transaction():
            actor = self.authorize(context, csrf, identifier, "plan")
            plan, _, employee, cycle = self.repo.plan(identifier, actor, lock=True, hr=False)
            self.versions(plan, data)
            if not self.eligible(plan, employee, cycle):
                unavailable()
            if data.request_id:
                row = self.request_row(plan, data.request_id)
                if row.status != "PENDING" or not self.bound(row, employee):
                    unavailable()
                return self.impact(plan, cycle, row.after_terms, row.reason)
            self.repo.require_manager(employee, actor)
            if self.pending(plan):
                raise ApiError(409, "goal_change_pending", "Resolve the pending request first")
            assert data.goals is not None and data.reason is not None
            return self.impact(plan, cycle, self.terms(data.goals), data.reason)

    def request(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: GoalRequestInput,
        request_id: str,
    ) -> dict[str, Any]:
        with self.transaction():
            actor = self.authorize(context, csrf, identifier, "plan")
            plan, _, employee, cycle = self.repo.plan(identifier, actor, lock=True, hr=False)
            if self.replay(actor, data, identifier, "goal_change_request"):
                return self.plan_view(plan, employee, cycle, actor)
            self.repo.require_manager(employee, actor)
            self.versions(plan, data)
            if not self.eligible(plan, employee, cycle):
                unavailable()
            if self.pending(plan):
                raise ApiError(409, "goal_change_pending", "Resolve the pending request first")
            result = self.impact(plan, cycle, self.terms(data.goals), data.reason)
            if result["preview_hash"] != data.preview_hash:
                raise ApiError(
                    409, "goal_change_preview_stale", "Review a current matching preview"
                )
            assert employee.user_id is not None
            self.session.add(
                GoalAmendment(
                    plan_id=plan.id,
                    client_request_id=data.client_request_id,
                    base_version=plan.version,
                    base_measurement_version=plan.measurement_version,
                    requested_by=actor.id,
                    recipient_id=employee.user_id,
                    before_terms=result["before_terms"],
                    after_terms=result["after_terms"],
                    proposed_impact=result,
                    reason=data.reason,
                    created_at=datetime.now(UTC),
                )
            )
            plan.version += 1
            self.record(
                actor,
                plan,
                employee,
                data,
                identifier,
                "goal_change_request",
                request_id,
                text=data.reason,
                notify=True,
            )
            return self.plan_view(plan, employee, cycle, actor)

    def decide(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: GoalDecisionInput,
        request_id: str,
    ) -> dict[str, Any]:
        with self.transaction():
            actor = self.authorize(context, csrf, identifier, "plan")
            plan, _, employee, cycle = self.repo.plan(identifier, actor, lock=True, hr=False)
            kind = "goal_change_" + data.action
            if self.replay(actor, data, identifier, kind):
                return self.plan_view(plan, employee, cycle, actor)
            self.versions(plan, data)
            row = self.request_row(plan, data.request_id, lock=True)
            expected = row.requested_by if data.action == "withdraw" else row.recipient_id
            if actor.id != expected:
                raise ApiError(403, "forbidden", "The other party must consent; no self-acceptance")
            if (
                not self.eligible(plan, employee, cycle)
                or row.status != "PENDING"
                or not self.bound(row, employee)
            ):
                unavailable()
            if canonical_terms(specifications(self.session, plan)) != row.before_terms:
                raise ApiError(
                    409, "goal_change_preview_stale", "The effective goal allocation changed"
                )
            result = None
            if data.action == "accept":
                result = self.impact(plan, cycle, row.after_terms, row.reason)
                if result["preview_hash"] != data.preview_hash:
                    raise ApiError(
                        409, "goal_change_preview_stale", "Review the latest verified sources"
                    )
            row.status = {"accept": "ACCEPTED", "reject": "REJECTED", "withdraw": "WITHDRAWN"}[
                data.action
            ]
            row.accepted_impact = result
            row.resolved_by, row.decision_reason, row.resolved_at = (
                actor.id,
                data.reason,
                datetime.now(UTC),
            )
            plan.version += 1
            if data.action == "accept":
                self.session.flush()
                ProgressService(self.session).snapshot(plan, changed=True)
            self.record(
                actor,
                plan,
                employee,
                data,
                identifier,
                kind,
                request_id,
                text=data.reason,
                notify=True,
            )
            return self.plan_view(plan, employee, cycle, actor)

    def list_requests(self, actor: User, identifier: UUID, page: int) -> dict[str, Any]:
        with self.transaction():
            self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            plan, _, employee, cycle = self.repo.plan(identifier, actor, hr=False)
            query = select(GoalAmendment).where(GoalAmendment.plan_id == plan.id)
            rows = self.session.scalars(
                query.order_by(GoalAmendment.base_version.desc()).offset((page - 1) * 20).limit(20)
            ).all()
            accounts = {
                value
                for row in rows
                for value in (row.requested_by, row.recipient_id, row.resolved_by)
                if value
            }
            names = dict(
                self.session.execute(select(User.id, User.email).where(User.id.in_(accounts))).all()
            )
            eligible = self.eligible(plan, employee, cycle)
            effective = canonical_terms(specifications(self.session, plan))
            manager = self.repo.manager(employee)
            items = []
            for row in rows:
                actions = []
                if (
                    eligible
                    and row.status == "PENDING"
                    and self.bound(row, employee)
                    and row.before_terms == effective
                ):
                    actions = ["withdraw"] if actor.id == row.requested_by else ["accept", "reject"]
                items.append(
                    {
                        key: getattr(row, key)
                        for key in (
                            "id",
                            "status",
                            "reason",
                            "created_at",
                            "before_terms",
                            "after_terms",
                            "proposed_impact",
                            "accepted_impact",
                            "decision_reason",
                            "resolved_at",
                        )
                    }
                    | {
                        "actions": actions,
                        "requester": names.get(row.requested_by, ""),
                        "recipient": names.get(row.recipient_id, ""),
                        "resolver": names.get(row.resolved_by) if row.resolved_by else None,
                    }
                )
            return {
                "items": items,
                "page": page,
                "page_size": 20,
                "total": self.session.scalar(select(func.count()).select_from(query.subquery())),
                "version": plan.version,
                "measurement_version": plan.measurement_version,
                "actionable": eligible,
                "can_propose": bool(
                    eligible
                    and manager
                    and manager.id == actor.id
                    and actor.id != employee.user_id
                    and self.pending(plan) is None
                ),
            }
