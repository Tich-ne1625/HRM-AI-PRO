from datetime import UTC, datetime, timedelta
from typing import Any, NoReturn
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, aliased

from app.core.domain_writes import CsrfCheck, authorize_domain_write, require_version
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.audit.service import AuditWriter
from app.modules.employees.models import Employee
from app.modules.notifications.delivery import signal
from app.modules.notifications.models import Notification
from app.modules.organization.repository import OrganizationRepository
from app.modules.progress.aggregation import digest
from app.modules.progress.models import Measurement, MeasurementRevision, ProgressEvent
from app.modules.review_cycles.models import CycleParticipant, CycleStatus, ReviewCycle
from app.modules.review_settlement.evidence import collect, public_bundle, public_result
from app.modules.review_settlement.models import (
    ReconciliationCase,
    ReconciliationScope,
    SettlementCommand,
    SettlementDiscussion,
    SettlementDisposition,
    SettlementPublication,
    SettlementReview,
    SettlementSource,
)
from app.modules.review_settlement.schemas import (
    CaseAction,
    CaseCreate,
    Command,
    Discuss,
    Disposition,
    Finalize,
    Publish,
)
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import WorkPlan
from app.modules.work_management.repository import WorkRepository, participant_query


def fail(code: str, message: str, status: int = 409) -> NoReturn:
    raise ApiError(status, code, message)


class SettlementService:
    def read_employee(
        self, employee_id: UUID, cycle_id: UUID, actor: User, page: int = 1
    ) -> dict[str, Any]:
        with self.session.begin():
            self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            row = self.session.execute(
                participant_query(actor).where(
                    Employee.id == employee_id, ReviewCycle.id == cycle_id
                )
            ).one_or_none()
            if row is None:
                fail("work_not_found", "Review not found", 404)
            return self.view(actor, *self.load(row[0].id, actor), page=page)

    def close_context(self, cycle_id: UUID, actor: User) -> dict[str, Any]:
        with self.session.begin():
            self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            return self.cycle_readiness(cycle_id, actor)

    def cycle_readiness(self, cycle_id: UUID, actor: User) -> dict[str, Any]:
        if actor.role != UserRole.HR:
            fail("forbidden", "Only HR coordinates closure", 403)
        cycle = self.session.get(ReviewCycle, cycle_id)
        if not cycle or cycle.workflow_mode != "CONTINUOUS":
            fail("cycle_not_found", "Continuous cycle not found", 404)
        rows = self.session.execute(
            select(CycleParticipant, SettlementReview, SettlementPublication, WorkPlan)
            .outerjoin(SettlementReview, SettlementReview.participant_id == CycleParticipant.id)
            .outerjoin(
                SettlementPublication,
                (SettlementPublication.review_id == SettlementReview.id)
                & (SettlementPublication.number == SettlementReview.publication),
            )
            .outerjoin(WorkPlan, WorkPlan.participant_id == CycleParticipant.id)
            .where(CycleParticipant.cycle_id == cycle_id)
            .order_by(CycleParticipant.id)
        ).all()
        issues = []
        scored = insufficient = 0
        for participant, review, pub, plan in rows:
            valid = bool(
                review
                and pub
                and plan
                and participant.finalized_at
                and review.finalized_at == participant.finalized_at
                and review.status == "FINALIZED"
            )
            if valid:
                valid = (
                    pub.bundle["settlement_version"] == review.source_version
                    and pub.bundle["evidence_version"] == participant.evidence_version
                    and pub.bundle["progress"]["version"] == plan.measurement_version
                    and digest({k: v for k, v in pub.bundle.items() if k != "known_at"})
                    == pub.content_hash
                )
            if not valid:
                issues.append(
                    {"participant_id": str(participant.id), "code": "review_not_finalized"}
                )
            elif pub.outcome == "SCORED":
                scored += 1
            else:
                insufficient += 1
        return {
            "cycle_id": cycle.id,
            "version": cycle.version,
            "status": cycle.status,
            "participant_count": len(rows),
            "scored": scored,
            "insufficient_data": insufficient,
            "issue_count": len(issues),
            "issues": issues[:100],
            "can_close": bool(rows) and not issues and cycle.status == "ACTIVE",
        }

    def close(
        self, cycle_id: UUID, data: Command, context: AuthContext, csrf: CsrfCheck, request_id: str
    ) -> dict[str, Any]:
        with self.session.begin():
            actor = authorize_domain_write(self.session, context, csrf, (UserRole.HR,))
            cycle = self.session.get(
                ReviewCycle, cycle_id, with_for_update=True, populate_existing=True
            )
            if not cycle or cycle.workflow_mode != "CONTINUOUS":
                fail("cycle_not_found", "Continuous cycle not found", 404)
            signature = digest(
                {"cycle_id": str(cycle_id), "kind": "closed", "body": data.model_dump(mode="json")}
            )
            receipt = self.session.scalar(
                select(SettlementCommand).where(
                    SettlementCommand.actor_id == actor.id,
                    SettlementCommand.client_request_id == data.client_request_id,
                )
            )
            if receipt:
                if receipt.request_hash != signature:
                    fail("request_id_conflict", "Request ID was used for different content")
                return self.cycle_readiness(cycle_id, actor)
            require_version(cycle.version, data.expected_version)
            participants = list(
                self.session.scalars(
                    select(CycleParticipant)
                    .where(CycleParticipant.cycle_id == cycle_id)
                    .order_by(CycleParticipant.id)
                    .with_for_update()
                )
            )
            # All domain writers share the organization/cycle/participant order.
            readiness = self.cycle_readiness(cycle_id, actor)
            if not readiness["can_close"]:
                fail("cycle_reviews_incomplete", "Finalize every participant before closing")
            first_review = self.session.scalar(
                select(SettlementReview).where(
                    SettlementReview.participant_id == participants[0].id
                )
            )
            assert first_review is not None
            cycle.status, cycle.version = CycleStatus.CLOSED, cycle.version + 1
            self.session.add(
                SettlementCommand(
                    review_id=first_review.id,
                    actor_id=actor.id,
                    client_request_id=data.client_request_id,
                    request_hash=signature,
                    kind="closed",
                    body=data.body,
                )
            )
            AuditWriter().record(
                self.session,
                actor.id,
                "review_cycle.closed",
                "review_cycle",
                str(cycle.id),
                request_id,
                {"version": cycle.version, "count": len(participants)},
            )
            employee_ids = [p.employee_id for p in participants]
            recipients = set(
                self.session.scalars(
                    select(Employee.user_id).where(
                        Employee.id.in_(employee_ids), Employee.user_id.is_not(None)
                    )
                )
            )
            signal(self.session, {u for u in recipients if u} | {actor.id})
            self.session.flush()
            return self.cycle_readiness(cycle_id, actor)

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = WorkRepository(session)

    def authorize(self, context: AuthContext, csrf: CsrfCheck, participant_id: UUID) -> User:
        OrganizationRepository(self.session).lock_guard()
        manager = aliased(Employee)
        related = {
            value
            for row in self.session.execute(
                select(Employee.user_id, manager.user_id)
                .join(CycleParticipant, CycleParticipant.employee_id == Employee.id)
                .outerjoin(manager, Employee.manager_id == manager.id)
                .where(CycleParticipant.id == participant_id)
            )
            for value in row
            if value
        }
        return authorize_domain_write(
            self.session, context, csrf, (UserRole.EMPLOYEE, UserRole.MANAGER, UserRole.HR), related
        )

    def load(
        self, participant_id: UUID, actor: User, *, lock: bool = False
    ) -> tuple[CycleParticipant, Employee, ReviewCycle, WorkPlan, SettlementReview | None]:
        participant, employee, cycle = self.repo.participant(participant_id, actor, lock=lock)
        query = select(WorkPlan).where(WorkPlan.participant_id == participant.id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        plan = self.session.scalar(query)
        if not plan:
            fail("settlement_plan_required", "An agreed work plan is required")
        assert plan is not None
        query_review = select(SettlementReview).where(
            SettlementReview.participant_id == participant.id
        )
        if lock:
            query_review = query_review.with_for_update().execution_options(populate_existing=True)
        return participant, employee, cycle, plan, self.session.scalar(query_review)

    def latest(self, review: SettlementReview | None) -> SettlementPublication | None:
        if not review or not review.publication:
            return None
        return self.session.scalar(
            select(SettlementPublication).where(
                SettlementPublication.review_id == review.id,
                SettlementPublication.number == review.publication,
            )
        )

    def read(self, participant_id: UUID, actor: User, page: int = 1) -> dict[str, Any]:
        with self.session.begin():
            self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            return self.view(actor, *self.load(participant_id, actor), page=page)

    def view(
        self,
        actor: User,
        participant: CycleParticipant,
        employee: Employee,
        cycle: ReviewCycle,
        plan: WorkPlan,
        review: SettlementReview | None,
        *,
        page: int = 1,
    ) -> dict[str, Any]:
        publication = self.latest(review)
        assert cycle.workflow_schedule is not None
        evidence = collect(self.session, plan, participant, cycle)
        hr = actor.role == UserRole.HR
        manager = self.repo.manager(employee)
        is_manager = bool(manager and manager.id == actor.id and employee.user_id != actor.id)
        finalized = bool(participant.finalized_at or (review and review.finalized_at))
        stale = bool(publication and publication.content_hash != evidence["hash"])
        active = cycle.status == "ACTIVE" and not finalized and self.repo.operational(employee)
        due = review.response_due_at if review else None
        now = datetime.now(UTC)
        pending_questions = self.pending_questions(review)
        acknowledged = bool(
            publication
            and self.session.scalar(
                select(SettlementDiscussion.id).where(
                    SettlementDiscussion.publication_id == publication.id,
                    SettlementDiscussion.author_id == employee.user_id,
                    SettlementDiscussion.kind == "ACKNOWLEDGE",
                )
            )
        )
        has_dissent = bool(
            review
            and self.session.scalar(
                select(SettlementDiscussion.id)
                .where(
                    SettlementDiscussion.review_id == review.id,
                    SettlementDiscussion.kind == "DISSENT",
                )
                .limit(1)
            )
        )
        actions = []
        if active:
            if is_manager:
                actions.extend(["publish", "request_case", "dispose"])
                if publication:
                    actions.append("reply")
            if publication and actor.id == employee.user_id and due and now <= due:
                actions.extend(["question", "dissent"])
                if not acknowledged:
                    actions.append("acknowledge")
            if hr:
                actions.append("case_decision")
                if publication and not stale and due and now > due and not pending_questions:
                    actions.append("finalize")
        history, discussions = [], []
        discussion_count = 0
        if review:
            for pub in self.session.scalars(
                select(SettlementPublication)
                .where(SettlementPublication.review_id == review.id)
                .order_by(SettlementPublication.number.desc())
                .offset((page - 1) * 20)
                .limit(20)
            ):
                history.append(
                    {
                        "id": pub.id,
                        "number": pub.number,
                        "outcome": pub.outcome,
                        "body": pub.body,
                        "result": public_result(pub.result, hr=hr),
                        "created_at": pub.created_at,
                    }
                )
            discussion_count = (
                self.session.scalar(
                    select(func.count())
                    .select_from(SettlementDiscussion)
                    .where(SettlementDiscussion.review_id == review.id)
                )
                or 0
            )
            for d in self.session.scalars(
                select(SettlementDiscussion)
                .where(SettlementDiscussion.review_id == review.id)
                .order_by(SettlementDiscussion.created_at.desc(), SettlementDiscussion.id)
                .offset((page - 1) * 20)
                .limit(20)
            ):
                discussions.append(
                    {
                        "id": d.id,
                        "publication_id": d.publication_id,
                        "kind": d.kind,
                        "body": d.body,
                        "author_id": d.author_id,
                        "reply_to_id": d.reply_to_id,
                        "created_at": d.created_at,
                    }
                )
        if discussions:
            assert review is not None
            answered = set(
                self.session.scalars(
                    select(SettlementDiscussion.reply_to_id).where(
                        SettlementDiscussion.review_id == review.id,
                        SettlementDiscussion.reply_to_id.in_([d["id"] for d in discussions]),
                    )
                )
            )
            for discussion in discussions:
                discussion["answered"] = discussion["id"] in answered
        case_events = []
        case_event_count = 0
        if review:
            case_query = select(SettlementCommand).where(
                SettlementCommand.review_id == review.id, SettlementCommand.case_id.is_not(None)
            )
            case_event_count = (
                self.session.scalar(select(func.count()).select_from(case_query.subquery())) or 0
            )
            case_events = [
                {
                    "id": c.id,
                    "kind": c.kind,
                    "body": c.body,
                    "case_id": c.case_id,
                    "created_at": c.created_at,
                }
                for c in self.session.scalars(
                    case_query.order_by(SettlementCommand.created_at.desc(), SettlementCommand.id)
                    .offset((page - 1) * 20)
                    .limit(20)
                )
            ]
        cases = [
            {
                "id": c.id,
                "version": c.version,
                "status": c.status,
                "reason": c.reason,
                "input_due_at": c.input_due_at,
                "verification_due_at": c.verification_due_at,
            }
            for c in self.session.scalars(
                select(ReconciliationCase)
                .where(ReconciliationCase.plan_id == plan.id)
                .order_by(ReconciliationCase.created_at.desc())
                .limit(100)
            )
        ]
        preview = (
            None
            if hr
            else {
                "hash": evidence["hash"],
                "known_at": evidence["known_at"],
                "result": evidence["result"],
                "evidence": public_bundle(evidence["bundle"], hr=False),
            }
        )
        return {
            "participant_id": participant.id,
            "plan_id": plan.id,
            "display_name": employee.display_name,
            "cycle_id": cycle.id,
            "cycle_name": cycle.name,
            "cycle_version": cycle.version,
            "cycle_status": cycle.status,
            "schedule": cycle.workflow_schedule,
            "version": review.version if review else 0,
            "status": "STALE"
            if stale and not finalized
            else review.status
            if review
            else "PREPARING",
            "response_due_at": due,
            "finalized_at": participant.finalized_at,
            "actions": actions,
            "can_publish": active
            and is_manager
            and datetime.now(UTC)
            > datetime.fromisoformat(str(cycle.workflow_schedule["verification_due_at"]))
            and not any(issue["blocking"] for issue in evidence["issues"]),
            "pending_questions": pending_questions,
            "acknowledged": acknowledged,
            "has_dissent": has_dissent,
            "history_total": review.publication if review else 0,
            "case_events": case_events,
            "case_event_count": case_event_count,
            "preview": preview,
            "history": history,
            "page": page,
            "discussion_count": discussion_count,
            "discussions": discussions,
            "cases": cases,
            "publication": {
                "id": publication.id,
                "number": publication.number,
                "outcome": publication.outcome,
                "body": publication.body,
                "result": public_result(publication.result, hr=hr),
                "content_hash": publication.content_hash,
                "created_at": publication.created_at,
                "evidence": public_bundle(publication.bundle, hr=hr),
            }
            if publication
            else None,
        }

    def pending_questions(self, review: SettlementReview | None) -> int:
        if not review:
            return 0
        replied = select(SettlementDiscussion.reply_to_id).where(
            SettlementDiscussion.review_id == review.id, SettlementDiscussion.kind == "REPLY"
        )
        return (
            self.session.scalar(
                select(func.count())
                .select_from(SettlementDiscussion)
                .where(
                    SettlementDiscussion.review_id == review.id,
                    SettlementDiscussion.kind.in_(["QUESTION", "DISSENT"]),
                    SettlementDiscussion.id.not_in(replied),
                )
            )
            or 0
        )

    def start(
        self, participant_id: UUID, data: Command, context: AuthContext, csrf: CsrfCheck, kind: str
    ) -> tuple[Any, ...]:
        actor = self.authorize(context, csrf, participant_id)
        participant, employee, cycle, plan, review = self.load(participant_id, actor, lock=True)
        signature = digest(
            {
                "participant_id": str(participant_id),
                "kind": kind,
                "body": data.model_dump(mode="json"),
            }
        )
        receipt = self.session.scalar(
            select(SettlementCommand).where(
                SettlementCommand.actor_id == actor.id,
                SettlementCommand.client_request_id == data.client_request_id,
            )
        )
        if receipt:
            if receipt.request_hash != signature:
                fail("request_id_conflict", "Request ID was used for different content")
            return actor, participant, employee, cycle, plan, review, signature, True
        if cycle.status != "ACTIVE" or participant.finalized_at:
            fail("participant_finalized", "An active unfinalized participant is required")
        if not self.repo.operational(employee):
            fail("work_accounts_required", "Active work accounts are required")
        require_version(review.version if review else 0, data.expected_version)
        if review is None:
            review = SettlementReview(participant_id=participant.id, plan_id=plan.id)
            self.session.add(review)
            self.session.flush()
        return actor, participant, employee, cycle, plan, review, signature, False

    def record(
        self,
        actor: User,
        participant: CycleParticipant,
        employee: Employee,
        cycle: ReviewCycle,
        review: SettlementReview,
        data: Command,
        signature: str,
        kind: str,
        request_id: str,
        *,
        publication: SettlementPublication | None = None,
        case: ReconciliationCase | None = None,
    ) -> None:
        review.version += 1
        if kind.startswith("case_") or kind == "disposed":
            review.source_version += 1
        self.session.flush()
        self.session.add(
            SettlementCommand(
                review_id=review.id,
                actor_id=actor.id,
                client_request_id=data.client_request_id,
                request_hash=signature,
                kind=kind,
                created_at=datetime.now(UTC),
                publication_id=publication.id if publication else None,
                case_id=case.id if case else None,
                body=data.body,
            )
        )
        audit = AuditWriter().record(
            self.session,
            actor.id,
            f"settlement.{kind}",
            "settlement",
            str(review.id),
            request_id,
            {"version": review.version},
        )
        manager = self.repo.manager(employee)
        recipients = {u for u in (employee.user_id, manager.id if manager else None) if u}
        recipients.update(
            self.session.scalars(select(User.id).where(User.role == UserRole.HR, User.is_active))
        )
        for user in self.session.scalars(
            select(User).where(User.id.in_(recipients - {actor.id}), User.is_active)
        ):
            self.session.add(
                Notification(
                    event_id=audit.id,
                    recipient_id=user.id,
                    recipient_role=user.role.value,
                    kind=f"settlement.{kind}",
                    employee_id=employee.id,
                    cycle_id=cycle.id,
                )
            )
        signal(self.session, recipients | {actor.id})
        self.session.flush()

    def publish(
        self,
        participant_id: UUID,
        data: Publish,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        with self.session.begin():
            actor, participant, employee, cycle, plan, review, signature, replay = self.start(
                participant_id, data, context, csrf, "published"
            )
            if not replay:
                self.repo.require_manager(employee, actor)
                assert cycle.workflow_schedule
                now = datetime.now(UTC)
                if now <= datetime.fromisoformat(
                    str(cycle.workflow_schedule["verification_due_at"])
                ):
                    fail("settlement_not_due", "Publish after the verification deadline")
                evidence = collect(self.session, plan, participant, cycle)
                if data.expected_hash != evidence["hash"]:
                    fail("review_stale", "Evidence changed; review the preview again")
                if any(i["blocking"] for i in evidence["issues"]):
                    fail("settlement_not_ready", "Resolve the reconciliation blockers")
                if (data.outcome == "SCORED") != (evidence["result"] is not None):
                    fail(
                        "settlement_outcome_invalid",
                        "The outcome must match the available evidence",
                    )
                review.publication += 1
                due = max(
                    datetime.fromisoformat(str(cycle.workflow_schedule["response_due_at"])),
                    now + timedelta(hours=72),
                )
                review.status, review.response_due_at = "PUBLISHED", due
                pub = SettlementPublication(
                    review_id=review.id,
                    number=review.publication,
                    author_id=actor.id,
                    outcome=data.outcome,
                    body=data.body,
                    bundle={**evidence["bundle"], "known_at": evidence["known_at"]},
                    result=evidence["result"],
                    content_hash=evidence["hash"],
                    response_due_at=due,
                    created_at=now,
                )
                self.session.add(pub)
                self.session.flush()
                for goal in evidence["bundle"]["progress"]["goals"]:
                    for source in goal["sources"]:
                        self.session.add(
                            SettlementSource(
                                publication_id=pub.id,
                                review_id=review.id,
                                plan_id=plan.id,
                                goal_id=UUID(goal["goal_id"]),
                                plan_revision=plan.revision,
                                measurement_id=UUID(source["measurement_id"]),
                                revision_id=UUID(source["revision_id"]),
                                verification_event_id=UUID(source["verification_event_id"]),
                                payload=source,
                            )
                        )
                review.status, review.response_due_at = "PUBLISHED", due
                self.record(
                    actor,
                    participant,
                    employee,
                    cycle,
                    review,
                    data,
                    signature,
                    "published",
                    request_id,
                    publication=pub,
                )
            return self.view(actor, participant, employee, cycle, plan, review)

    def discuss(
        self,
        participant_id: UUID,
        data: Discuss,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        with self.session.begin():
            actor, participant, employee, cycle, plan, review, signature, replay = self.start(
                participant_id, data, context, csrf, data.kind.lower()
            )
            if not replay:
                pub = self.latest(review)
                if not pub:
                    fail("settlement_not_published", "Publish a result first")
                assert pub is not None
                if data.kind == "REPLY":
                    self.repo.require_manager(employee, actor)
                    target = (
                        self.session.get(SettlementDiscussion, data.reply_to_id)
                        if data.reply_to_id
                        else None
                    )
                    if (
                        not target
                        or target.review_id != review.id
                        or target.kind not in {"QUESTION", "DISSENT"}
                    ):
                        fail(
                            "settlement_question_not_found", "Choose a question in this review", 404
                        )
                    if self.session.scalar(
                        select(SettlementDiscussion.id).where(
                            SettlementDiscussion.reply_to_id == target.id
                        )
                    ):
                        fail("settlement_question_answered", "This question already has a reply")
                    if target.publication_id != data.publication_id:
                        fail("review_stale", "Reply to the question's publication")
                    review.response_due_at = max(
                        review.response_due_at, datetime.now(UTC) + timedelta(hours=72)
                    )
                else:
                    if employee.user_id != actor.id or data.reply_to_id:
                        fail("forbidden", "Only the reviewed employee may respond", 403)
                    if pub.id != data.publication_id:
                        fail("review_stale", "Respond to the current publication")
                    if data.kind == "ACKNOWLEDGE" and self.session.scalar(
                        select(SettlementDiscussion.id).where(
                            SettlementDiscussion.publication_id == pub.id,
                            SettlementDiscussion.author_id == actor.id,
                            SettlementDiscussion.kind == "ACKNOWLEDGE",
                        )
                    ):
                        fail("settlement_already_read", "This publication is already acknowledged")
                    if datetime.now(UTC) > review.response_due_at:
                        fail("workflow_cutoff", "The response deadline has passed")
                self.session.add(
                    SettlementDiscussion(
                        review_id=review.id,
                        publication_id=data.publication_id,
                        author_id=actor.id,
                        kind=data.kind,
                        created_at=datetime.now(UTC),
                        body=data.body,
                        reply_to_id=data.reply_to_id,
                    )
                )
                self.record(
                    actor,
                    participant,
                    employee,
                    cycle,
                    review,
                    data,
                    signature,
                    data.kind.lower(),
                    request_id,
                    publication=pub,
                )
            return self.view(actor, participant, employee, cycle, plan, review)

    def finalize(
        self,
        participant_id: UUID,
        data: Finalize,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        with self.session.begin():
            actor, participant, employee, cycle, plan, review, signature, replay = self.start(
                participant_id, data, context, csrf, "finalized"
            )
            if not replay:
                if actor.role != UserRole.HR:
                    fail("forbidden", "Only HR may finalize", 403)
                pub = self.latest(review)
                evidence = collect(self.session, plan, participant, cycle)
                if (
                    not pub
                    or pub.id != data.publication_id
                    or pub.content_hash != data.expected_hash
                    or evidence["hash"] != pub.content_hash
                ):
                    fail("review_stale", "Review the current publication and evidence")
                if any(i["blocking"] for i in evidence["issues"]) or self.pending_questions(review):
                    fail("settlement_not_ready", "Resolve outstanding reconciliation and questions")
                optional = sum(
                    a["status"] == "OPEN" and not a["required"] for a in pub.bundle["assignments"]
                )
                if data.acknowledge_open_optional_count != optional:
                    fail(
                        "optional_feedback_acknowledgement_required",
                        "Acknowledge the frozen open optional feedback count",
                    )
                if datetime.now(UTC) <= review.response_due_at:
                    fail(
                        "settlement_response_open", "Allow the employee's complete response period"
                    )
                now = datetime.now(UTC)
                review.status, review.finalized_at, participant.finalized_at = "FINALIZED", now, now
                cycle.version += 1
                self.session.add(
                    SettlementDiscussion(
                        review_id=review.id,
                        publication_id=pub.id,
                        author_id=actor.id,
                        kind="FINALIZE",
                        created_at=datetime.now(UTC),
                        body=data.body,
                    )
                )
                self.record(
                    actor,
                    participant,
                    employee,
                    cycle,
                    review,
                    data,
                    signature,
                    "finalized",
                    request_id,
                    publication=pub,
                )
            return self.view(actor, participant, employee, cycle, plan, review)

    def dispose(
        self,
        participant_id: UUID,
        data: Disposition,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        with self.session.begin():
            actor, participant, employee, cycle, plan, review, signature, replay = self.start(
                participant_id, data, context, csrf, "disposed"
            )
            if not replay:
                self.repo.require_manager(employee, actor)
                row = self.session.get(Measurement, data.measurement_id)
                rev = self.session.get(MeasurementRevision, data.revision_id)
                if (
                    not row
                    or row.plan_id != plan.id
                    or not rev
                    or rev.measurement_id != row.id
                    or rev.number != row.number
                ):
                    fail("work_not_found", "Choose the current source revision", 404)
                if not row.suspended and row.status not in {"DRAFT", "SUBMITTED", "RETURNED"}:
                    fail(
                        "settlement_disposition_invalid",
                        "Only unresolved sources need a disposition",
                    )
                if self.session.scalar(
                    select(SettlementDisposition.id).where(
                        SettlementDisposition.review_id == review.id,
                        SettlementDisposition.revision_id == rev.id,
                    )
                ):
                    fail("settlement_disposition_exists", "This revision already has a disposition")
                self.session.add(
                    SettlementDisposition(
                        review_id=review.id,
                        plan_id=plan.id,
                        measurement_id=row.id,
                        revision_id=rev.id,
                        author_id=actor.id,
                        reason=data.body,
                        created_at=datetime.now(UTC),
                    )
                )
                self.record(
                    actor,
                    participant,
                    employee,
                    cycle,
                    review,
                    data,
                    signature,
                    "disposed",
                    request_id,
                )
            return self.view(actor, participant, employee, cycle, plan, review)

    def request_case(
        self,
        participant_id: UUID,
        data: CaseCreate,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        with self.session.begin():
            actor, participant, employee, cycle, plan, review, signature, replay = self.start(
                participant_id, data, context, csrf, "case_requested"
            )
            if not replay:
                self.repo.require_manager(employee, actor)
                assert cycle.workflow_schedule
                cutoff = datetime.fromisoformat(str(cycle.workflow_schedule["input_cutoff_at"]))
                now = datetime.now(UTC)
                if not cutoff < now < data.input_due_at <= data.verification_due_at:
                    fail(
                        "settlement_case_deadline",
                        "Use future ordered deadlines after the original cutoff",
                    )
                ids = set(data.measurement_ids)
                if self.session.scalar(
                    select(ReconciliationCase.id).where(
                        ReconciliationCase.plan_id == plan.id,
                        ReconciliationCase.status.in_(["REQUESTED", "APPROVED"]),
                    )
                ):
                    fail("settlement_case_open", "Resolve the existing reconciliation case first")
                if len(ids) != len(data.measurement_ids):
                    fail("validation_error", "Choose each source only once", 422)
                rows = list(
                    self.session.scalars(
                        select(Measurement).where(
                            Measurement.id.in_(ids), Measurement.plan_id == plan.id
                        )
                    )
                )
                submitted = dict(
                    self.session.execute(
                        select(ProgressEvent.measurement_id, func.min(ProgressEvent.created_at))
                        .where(
                            ProgressEvent.measurement_id.in_(ids),
                            ProgressEvent.kind == "measurement.submit",
                        )
                        .group_by(ProgressEvent.measurement_id)
                    ).all()
                )
                if len(rows) != len(ids) or any(
                    not submitted.get(r.id) or submitted[r.id] > cutoff for r in rows
                ):
                    fail(
                        "settlement_case_source",
                        "Only sources submitted before the original cutoff are eligible",
                    )
                case = ReconciliationCase(
                    plan_id=plan.id,
                    requested_by=actor.id,
                    reason=data.body,
                    created_at=datetime.now(UTC),
                    input_due_at=data.input_due_at,
                    verification_due_at=data.verification_due_at,
                )
                self.session.add(case)
                self.session.flush()
                for row in rows:
                    rev = self.session.scalar(
                        select(MeasurementRevision).where(
                            MeasurementRevision.measurement_id == row.id,
                            MeasurementRevision.number == row.number,
                        )
                    )
                    assert rev is not None
                    self.session.add(
                        ReconciliationScope(
                            case_id=case.id,
                            plan_id=plan.id,
                            measurement_id=row.id,
                            submitted_revision_id=rev.id,
                        )
                    )
                self.record(
                    actor,
                    participant,
                    employee,
                    cycle,
                    review,
                    data,
                    signature,
                    "case_requested",
                    request_id,
                    case=case,
                )
            return self.view(actor, participant, employee, cycle, plan, review)

    def case_action(
        self,
        participant_id: UUID,
        case_id: UUID,
        data: CaseAction,
        context: AuthContext,
        csrf: CsrfCheck,
        request_id: str,
    ) -> dict[str, Any]:
        kind = f"case_{data.action}:{case_id}"
        with self.session.begin():
            actor, participant, employee, cycle, plan, review, signature, replay = self.start(
                participant_id, data, context, csrf, kind
            )
            if not replay:
                if actor.role != UserRole.HR:
                    fail("forbidden", "Only HR decides a reconciliation window", 403)
                case = self.session.get(ReconciliationCase, case_id)
                if not case or case.plan_id != plan.id:
                    fail("work_not_found", "Reconciliation case not found", 404)
                assert case is not None
                require_version(case.version, data.expected_case_version)
                expected = "APPROVED" if data.action == "close" else "REQUESTED"
                if case.status != expected or (
                    data.action == "approve" and datetime.now(UTC) >= case.input_due_at
                ):
                    fail("settlement_case_state", "This case step is unavailable")
                case.status = {"approve": "APPROVED", "reject": "REJECTED", "close": "CLOSED"}[
                    data.action
                ]
                case.version += 1
                self.record(
                    actor,
                    participant,
                    employee,
                    cycle,
                    review,
                    data,
                    signature,
                    f"case_{data.action}",
                    request_id,
                    case=case,
                )
            return self.view(actor, participant, employee, cycle, plan, review)
