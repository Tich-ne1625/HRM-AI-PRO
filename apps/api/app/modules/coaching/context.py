"""Read-only, bounded context selection. Private history never becomes verified evidence."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.modules.ai.input_builder import canonical, fingerprint, redact
from app.modules.coaching.models import CoachingThread
from app.modules.employees.models import Employee
from app.modules.progress.models import (
    Checkin,
    CheckinAction,
    CheckinPreparation,
    CheckinPublication,
    Measurement,
    MeasurementRevision,
    MetricRule,
)
from app.modules.progress.service import ProgressService
from app.modules.review_cycles.models import CycleParticipant, ReviewCycle, WorkflowMode
from app.modules.users.models import User, UserRole
from app.modules.work_management.goal_terms import specifications as effective_specifications
from app.modules.work_management.models import (
    EvidenceSubmission,
    PlanRevision,
    WorkEvent,
    WorkItem,
    WorkPlan,
)
from app.modules.work_management.repository import WorkRepository

MAX_CONTEXT_BYTES = 32000
MAX_PAYLOAD_BYTES = 48000


def denied() -> None:
    raise ApiError(404, "coaching_not_found", "Coaching context not found")


class ContextBuilder:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = WorkRepository(session)

    def scope(self, thread: CoachingThread, actor: User, *, lock: bool = False) -> ReviewCycle:
        if thread.owner_id != actor.id or not actor.is_active or actor.role == UserRole.ADMIN:
            denied()
        if thread.audience == "HR_COORDINATION_PRIVATE":
            if actor.role != UserRole.HR:
                denied()
            cycle = self.session.get(
                ReviewCycle, thread.cycle_id, with_for_update=lock, populate_existing=True
            )
            if cycle is None or cycle.workflow_mode != WorkflowMode.CONTINUOUS:
                denied()
            assert cycle is not None
            return cycle
        expected = (
            "EMPLOYEE_PRIVATE"
            if actor.role == UserRole.EMPLOYEE
            else "MANAGER_PRIVATE"
            if actor.role == UserRole.MANAGER
            else None
        )
        if expected != thread.audience or thread.plan_id is None:
            denied()
        assert thread.plan_id is not None
        _, _, employee, cycle = self.repo.plan(thread.plan_id, actor, hr=False, lock=lock)
        if cycle.id != thread.cycle_id or not self.repo.operational(employee):
            denied()
        if thread.work_id:
            work = self.session.get(WorkItem, thread.work_id)
            if work is None or work.plan_id != thread.plan_id:
                denied()
        if thread.checkin_id:
            meeting = self.session.get(Checkin, thread.checkin_id)
            if meeting is None or meeting.plan_id != thread.plan_id:
                denied()
        return cycle

    def permitted_sources(self, sources: list[dict[str, Any]]) -> bool:
        return self.permitted_many([sources])[0]

    def permitted_many(self, manifests: list[list[dict[str, Any]]]) -> list[bool]:
        # The enclosing thread has already been re-authorized. Shared preparation is
        # the only withdrawable source: immutable publications retain their own copy.
        ids = {
            UUID(s["id"]) for sources in manifests for s in sources if s["kind"] == "preparation"
        }
        if not ids:
            return [True] * len(manifests)
        visible = {
            (str(identifier), str(version))
            for identifier, version in self.session.execute(
                select(CheckinPreparation.id, CheckinPreparation.version).where(
                    CheckinPreparation.id.in_(ids), CheckinPreparation.shared
                )
            )
        }
        return [
            all((s["id"], s["version"]) in visible for s in sources if s["kind"] == "preparation")
            for sources in manifests
        ]

    def build(self, thread: CoachingThread, actor: User) -> dict[str, Any]:
        cycle = self.scope(thread, actor)
        sources: list[dict[str, Any]] = []
        omitted = 0
        identifiers: list[str] = []
        if thread.plan_id:
            _, _, employee, _ = self.repo.plan(thread.plan_id, actor, hr=False)
            identifiers = [employee.display_name, employee.employee_code, actor.email]
            accounts = self.session.execute(
                select(User.email, Employee.display_name, Employee.employee_code)
                .join(Employee, Employee.user_id == User.id)
                .where(Employee.id.in_([employee.id, employee.manager_id]))
            )
            identifiers += [v for row in accounts for v in row if v]

        def clean(value: object, limit: int = 800) -> str:
            return redact(str(value), identifiers)[:limit] if value is not None else ""

        def add(
            kind: str,
            identifier: UUID,
            version: object,
            data: dict[str, Any],
            href: str | None = None,
        ) -> None:
            nonlocal omitted
            if any(s["kind"] == kind and s["id"] == str(identifier) for s in sources):
                return
            source = {
                "alias": f"S{len(sources) + 1}",
                "kind": kind,
                "id": str(identifier),
                "version": str(version),
                "data": data,
                "href": href,
            }
            if (
                len(sources) >= 40
                or len(canonical([*sources, source]).encode()) > MAX_CONTEXT_BYTES
            ):
                omitted += 1
            else:
                sources.append(source)

        schedule = cycle.workflow_schedule or {}
        base = {
            "builder": "coaching-v1",
            "cycle_status": cycle.status.value,
            "start_date": str(cycle.start_date),
            "end_date": str(cycle.end_date),
            "timezone": schedule.get("timezone", "UTC"),
            "schedule": schedule,
            "time_phased_expectations": False,
        }
        if thread.audience == "HR_COORDINATION_PRIVATE":
            plans = (
                select(WorkPlan.id)
                .join(CycleParticipant)
                .where(CycleParticipant.cycle_id == cycle.id)
            )
            counts: dict[str, Any] = {}
            models: list[tuple[Any, str]] = [
                (WorkItem, "work"),
                (Measurement, "measurements"),
                (Checkin, "checkins"),
                (CheckinAction, "support"),
            ]
            for model, name in models:
                counts[name] = dict(
                    self.session.execute(
                        select(model.status, func.count())
                        .where(model.plan_id.in_(plans))
                        .group_by(model.status)
                    ).all()
                )
            counts["plans"] = dict(
                self.session.execute(
                    select(WorkPlan.status, func.count())
                    .where(WorkPlan.id.in_(plans))
                    .group_by(WorkPlan.status)
                ).all()
            )
            now = datetime.now(UTC)
            counts["overdue_work"] = self.session.scalar(
                select(func.count())
                .select_from(WorkItem)
                .where(
                    WorkItem.plan_id.in_(plans),
                    WorkItem.due_at < now,
                    WorkItem.status.not_in(["ACCEPTED", "CANCELLED"]),
                )
            )
            counts["overdue_support"] = self.session.scalar(
                select(func.count())
                .select_from(CheckinAction)
                .where(
                    CheckinAction.plan_id.in_(plans),
                    CheckinAction.due_at < now,
                    CheckinAction.status.not_in(["DONE", "CANCELLED"]),
                )
            )
            counts["overdue_checkins"] = self.session.scalar(
                select(func.count())
                .select_from(Checkin)
                .where(
                    Checkin.plan_id.in_(plans),
                    Checkin.scheduled_at < now,
                    Checkin.status.in_(["SCHEDULED", "OPEN"]),
                )
            )
            add("coordination", cycle.id, cycle.version, counts, f"/review-cycles/{cycle.id}")
        else:
            assert thread.plan_id is not None
            plan = self.session.get(WorkPlan, thread.plan_id)
            assert plan is not None
            revision = self.session.scalar(
                select(PlanRevision).where(
                    PlanRevision.plan_id == plan.id, PlanRevision.number == plan.revision
                )
            )
            assert revision is not None
            # Reserve the anchor before optional context can exhaust the source budget.
            if thread.work_id:
                anchor_work = self.session.get(WorkItem, thread.work_id)
                assert anchor_work is not None
                add(
                    "work",
                    anchor_work.id,
                    anchor_work.version,
                    {
                        "title": clean(anchor_work.title),
                        "acceptance": clean(anchor_work.acceptance),
                        "status": anchor_work.status,
                        "blocked": anchor_work.blocked,
                        "blocker": clean(anchor_work.blocked_reason),
                        "due_at": anchor_work.due_at.isoformat(),
                    },
                    f"/work-management?item={anchor_work.id}",
                )
            if thread.checkin_id:
                anchor_meeting = self.session.get(Checkin, thread.checkin_id)
                assert anchor_meeting is not None
                add(
                    "checkin",
                    anchor_meeting.id,
                    anchor_meeting.version,
                    {
                        "status": anchor_meeting.status,
                        "scheduled_at": anchor_meeting.scheduled_at.isoformat(),
                        "publication": anchor_meeting.publication,
                    },
                    f"/work-management?checkin={anchor_meeting.id}",
                )
            add(
                "plan",
                plan.id,
                plan.revision,
                {
                    "objective": clean(revision.objective),
                    "status": plan.status,
                    "acknowledged": plan.acknowledged_revision == plan.revision,
                },
            )
            snapshot = ProgressService(self.session).snapshot_data(plan)
            specifications = {
                str(identifier): spec
                for identifier, spec in effective_specifications(self.session, plan).items()
            }
            for goal in snapshot["goals"]:
                # The exact aggregate uses all effective sources; text sent to Gemini
                # is bounded and does not include source labels, emails or evidence URLs.
                add(
                    "goal",
                    UUID(goal["goal_id"]),
                    goal.get("goal_terms_hash", goal["rule_hash"]),
                    {
                        "name": clean(goal["name"]),
                        "baseline": specifications[goal["goal_id"]].get("baseline"),
                        "direction": specifications[goal["goal_id"]]["definition"]["direction"],
                        "acceptance": clean(specifications[goal["goal_id"]].get("acceptance")),
                        "source_rule": clean(specifications[goal["goal_id"]].get("source")),
                        "numerator_rule": clean(specifications[goal["goal_id"]].get("numerator")),
                        "denominator_rule": clean(
                            specifications[goal["goal_id"]].get("denominator")
                        ),
                        "milestones": [
                            {"title": clean(m["title"], 200), "weight": m["weight"]}
                            for m in specifications[goal["goal_id"]].get("milestones", [])
                        ],
                        "method": goal["method"],
                        "unit": clean(goal["unit"]),
                        "target": goal["target"],
                        **(
                            {"weight": specifications[goal["goal_id"]]["weight"]}
                            if "goal_terms_hash" in goal
                            else {}
                        ),
                        "actual": goal["actual"],
                        "data_status": goal["data_status"],
                        "source_count": goal["source_count"],
                        "provenance_hash": fingerprint(goal["sources"]),
                    },
                    f"/work-management?tab=measurements&plan_ref={plan.id}",
                )
            pending = dict(
                self.session.execute(
                    select(Measurement.status, func.count())
                    .where(Measurement.plan_id == plan.id, Measurement.status != "DRAFT")
                    .group_by(Measurement.status)
                ).all()
            )
            add("ledger", plan.id, fingerprint(pending), {"counts": pending})
            works = list(
                self.session.scalars(
                    select(WorkItem)
                    .where(WorkItem.plan_id == plan.id)
                    .order_by(
                        (WorkItem.id == thread.work_id).desc()
                        if thread.work_id
                        else WorkItem.blocked.desc(),
                        WorkItem.blocked.desc(),
                        WorkItem.due_at,
                        WorkItem.id,
                    )
                    .limit(10)
                )
            )
            total = (
                self.session.scalar(
                    select(func.count()).select_from(WorkItem).where(WorkItem.plan_id == plan.id)
                )
                or 0
            )
            omitted += max(0, total - len(works))
            for work in works:
                add(
                    "work",
                    work.id,
                    work.version,
                    {
                        "title": clean(work.title),
                        "acceptance": clean(work.acceptance),
                        "status": work.status,
                        "blocked": work.blocked,
                        "blocker": clean(work.blocked_reason),
                        "due_at": work.due_at.isoformat(),
                    },
                    f"/work-management?item={work.id}",
                )
            if works:
                work_ids = [w.id for w in works]
                events = self.session.scalars(
                    select(WorkEvent)
                    .where(WorkEvent.work_item_id.in_(work_ids), WorkEvent.body != "")
                    .order_by(WorkEvent.created_at.desc(), WorkEvent.id.desc())
                    .limit(4)
                )
                for event in events:
                    add(
                        "work_event",
                        event.id,
                        event.revision,
                        {"kind": event.kind, "body": clean(event.body)},
                    )
                submissions = self.session.scalars(
                    select(EvidenceSubmission)
                    .where(EvidenceSubmission.work_item_id.in_(work_ids))
                    .order_by(EvidenceSubmission.created_at.desc(), EvidenceSubmission.id.desc())
                    .limit(2)
                )
                for submission in submissions:
                    add(
                        "submission",
                        submission.id,
                        submission.number,
                        {"body": clean(submission.body)},
                    )
            measured = self.session.execute(
                select(Measurement, MeasurementRevision, MetricRule)
                .join(
                    MeasurementRevision,
                    (MeasurementRevision.measurement_id == Measurement.id)
                    & (MeasurementRevision.number == Measurement.number),
                )
                .join(MetricRule, Measurement.rule_id == MetricRule.id)
                .where(Measurement.plan_id == plan.id, Measurement.status != "DRAFT")
                .order_by((Measurement.status == "SUBMITTED").desc(), Measurement.id)
                .limit(4)
            )
            for measurement, measured_revision, _ in measured:
                add(
                    "measurement",
                    measurement.id,
                    measured_revision.number,
                    {
                        "status": measurement.status,
                        "suspended": measurement.suspended,
                        "kind": measured_revision.kind,
                        "version": measurement.version,
                        "effective_number": measurement.effective_number,
                        "value": measured_revision.payload.get("value"),
                        "numerator": measured_revision.payload.get("numerator"),
                        "denominator": measured_revision.payload.get("denominator"),
                        "evidence": clean(measured_revision.payload.get("body", "")),
                    },
                    f"/work-management?measurement={measurement.id}",
                )
            meetings = list(
                self.session.scalars(
                    select(Checkin)
                    .where(Checkin.plan_id == plan.id)
                    .order_by(
                        (Checkin.id == thread.checkin_id).desc()
                        if thread.checkin_id
                        else Checkin.scheduled_at.desc(),
                        Checkin.scheduled_at.desc(),
                        Checkin.id,
                    )
                    .limit(2)
                )
            )
            for meeting in meetings:
                add(
                    "checkin",
                    meeting.id,
                    meeting.version,
                    {
                        "status": meeting.status,
                        "scheduled_at": meeting.scheduled_at.isoformat(),
                        "publication": meeting.publication,
                    },
                    f"/work-management?checkin={meeting.id}",
                )
            if meetings:
                meeting_ids = [c.id for c in meetings]
                for publication in self.session.scalars(
                    select(CheckinPublication)
                    .where(CheckinPublication.checkin_id.in_(meeting_ids))
                    .order_by(CheckinPublication.created_at.desc(), CheckinPublication.id.desc())
                    .limit(4)
                ):
                    add(
                        "publication",
                        publication.id,
                        publication.number,
                        {
                            "body": clean(publication.body),
                            "shared_preparations": [
                                clean(p.get("body", ""), 400)
                                for p in publication.shared_preparations
                            ],
                        },
                    )
                for preparation in self.session.scalars(
                    select(CheckinPreparation)
                    .where(
                        CheckinPreparation.checkin_id.in_(meeting_ids), CheckinPreparation.shared
                    )
                    .order_by(CheckinPreparation.id)
                    .limit(4)
                ):
                    add(
                        "preparation",
                        preparation.id,
                        preparation.version,
                        {"body": clean(preparation.body)},
                    )
            for action in self.session.scalars(
                select(CheckinAction)
                .where(CheckinAction.plan_id == plan.id)
                .order_by(
                    CheckinAction.status.in_(["DONE", "CANCELLED"]),
                    CheckinAction.due_at,
                    CheckinAction.id,
                )
                .limit(6)
            ):
                add(
                    "support",
                    action.id,
                    action.version,
                    {
                        "body": clean(action.body),
                        "status": action.status,
                        "due_at": action.due_at.isoformat(),
                    },
                )
        data = {
            **base,
            "sources": sources,
            "omitted": omitted,
            "selection_bounded": True,
            "selection_limits": {
                "works": 10,
                "work_events": 4,
                "submissions": 2,
                "measurements": 4,
                "checkins": 2,
                "publications": 4,
                "preparations": 4,
                "support": 6,
                "sources": 40,
            },
        }
        return {**data, "hash": fingerprint(data), "as_of": datetime.now(UTC).isoformat()}

    @staticmethod
    def payload(data: dict[str, Any]) -> dict[str, Any]:
        # Database IDs/routes stay inside the app, not in the provider input.
        return {
            **{k: v for k, v in data.items() if k not in {"sources", "hash"}},
            "sources": [
                {"id": s["alias"], "kind": s["kind"], "data": s["data"]} for s in data["sources"]
            ],
        }
