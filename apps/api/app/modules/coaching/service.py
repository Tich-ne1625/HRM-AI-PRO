from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.domain_writes import CsrfCheck, authorize_domain_write, require_version
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.ai.input_builder import canonical, fingerprint, redact
from app.modules.ai.provider import ProviderError
from app.modules.audit.service import AuditWriter
from app.modules.coaching.context import MAX_PAYLOAD_BYTES, ContextBuilder, denied
from app.modules.coaching.models import (
    CoachingContext,
    CoachingThread,
    CoachingTurn,
    CoachingUsageBucket,
)
from app.modules.coaching.provider import SYSTEM_PROMPT, CoachingProvider, CoachingResult
from app.modules.coaching.schemas import CoachingOutput, ThreadCreate, TurnCreate
from app.modules.organization.repository import OrganizationRepository
from app.modules.progress.models import Checkin
from app.modules.review_cycles.models import ReviewCycle
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import PlanRevision, WorkItem, WorkPlan
from app.modules.work_management.service import WorkService


@dataclass(frozen=True)
class Reservation:
    turn_id: UUID
    thread_id: UUID
    fence: UUID
    payload: dict[str, Any]


class CoachingService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session, self.settings = session, settings

    @staticmethod
    def now() -> datetime:
        return datetime.now(UTC)

    @staticmethod
    def role(actor: User) -> None:
        if actor.role not in {UserRole.HR, UserRole.MANAGER, UserRole.EMPLOYEE}:
            raise ApiError(403, "forbidden", "Coaching is not available for this role")

    def audit(self, actor: User | None, action: str, identifier: UUID, request_id: str) -> None:
        AuditWriter().record(
            self.session,
            actor.id if actor else None,
            f"coaching.{action}",
            "coaching",
            str(identifier),
            request_id,
            {},
        )

    def thread(self, actor: User, identifier: UUID, *, lock: bool = False) -> CoachingThread:
        row = self.session.scalar(
            select(CoachingThread)
            .where(CoachingThread.id == identifier, CoachingThread.owner_id == actor.id)
            .with_for_update()
            if lock
            else select(CoachingThread).where(
                CoachingThread.id == identifier, CoachingThread.owner_id == actor.id
            )
        )
        if row is None:
            denied()
        assert row is not None
        ContextBuilder(self.session).scope(row, actor, lock=lock)
        return row

    def authorize(self, context: AuthContext, csrf: CsrfCheck, thread: CoachingThread) -> User:
        self.role(context.user)
        if thread.plan_id:
            actor = WorkService(self.session).authorize(context, csrf, thread.plan_id, "plan")
        else:
            actor = authorize_domain_write(self.session, context, csrf, (UserRole.HR,))
        ContextBuilder(self.session).scope(thread, actor, lock=True)
        return actor

    def anchor(self, actor: User, kind: str, identifier: UUID) -> tuple[CoachingThread, int, str]:
        self.role(actor)
        plan_id: UUID | None = None
        work_id: UUID | None = None
        checkin_id: UUID | None = None
        if kind == "CYCLE":
            if actor.role != UserRole.HR:
                denied()
            cycle = self.session.get(ReviewCycle, identifier)
            if cycle is None:
                denied()
            assert cycle is not None
            version, title = cycle.version, cycle.name
        else:
            if actor.role == UserRole.HR:
                denied()
            if kind == "PLAN":
                plan_id = identifier
            elif kind == "WORK":
                work = self.session.get(WorkItem, identifier)
                if work is None:
                    denied()
                assert work is not None
                plan_id, work_id = work.plan_id, work.id
            elif kind == "CHECKIN":
                meeting = self.session.get(Checkin, identifier)
                if meeting is None:
                    denied()
                assert meeting is not None
                plan_id, checkin_id = meeting.plan_id, meeting.id
            else:
                denied()
            assert plan_id is not None
            plan, _, employee, cycle = ContextBuilder(self.session).repo.plan(
                plan_id, actor, hr=False
            )
            version = plan.version
            if work_id:
                assert work is not None
                version = work.version
            if checkin_id:
                assert meeting is not None
                version = meeting.version
            title = employee.display_name
        row = CoachingThread(
            owner_id=actor.id,
            cycle_id=cycle.id,
            plan_id=plan_id,
            work_id=work_id,
            checkin_id=checkin_id,
            anchor_kind=kind,
            version=1,
            audience="HR_COORDINATION_PRIVATE"
            if actor.role == UserRole.HR
            else "MANAGER_PRIVATE"
            if actor.role == UserRole.MANAGER
            else "EMPLOYEE_PRIVATE",
        )
        ContextBuilder(self.session).scope(row, actor)
        return row, version, title

    def availability(self, actor: User, kind: str, identifier: UUID) -> dict[str, Any]:
        with self.session.begin():
            row, version, title = self.anchor(actor, kind, identifier)
            return {
                "configured": self.settings.ai_configured,
                "ai_mode": self.settings.effective_ai_mode,
                "anchor_version": version,
                "title": title,
                "audience": row.audience,
            }

    def my_threads(self, actor: User, page: int) -> dict[str, Any]:
        self.role(actor)
        with self.session.begin():
            query = select(CoachingThread).where(CoachingThread.owner_id == actor.id)
            total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
            rows = list(
                self.session.scalars(
                    query.order_by(CoachingThread.created_at.desc(), CoachingThread.id.desc())
                    .offset((page - 1) * 20)
                    .limit(20)
                )
            )
            cycle_ids = {r.cycle_id for r in rows}
            plan_ids = {r.plan_id for r in rows if r.plan_id}
            work_ids = {r.work_id for r in rows if r.work_id}
            checkin_ids = {r.checkin_id for r in rows if r.checkin_id}
            cycles = (
                dict(
                    self.session.execute(
                        select(ReviewCycle.id, ReviewCycle.name).where(
                            ReviewCycle.id.in_(cycle_ids)
                        )
                    ).all()
                )
                if cycle_ids
                else {}
            )
            plans = (
                dict(
                    self.session.execute(
                        select(WorkPlan.id, PlanRevision.objective)
                        .join(
                            PlanRevision,
                            (PlanRevision.plan_id == WorkPlan.id)
                            & (PlanRevision.number == WorkPlan.revision),
                        )
                        .where(WorkPlan.id.in_(plan_ids))
                    ).all()
                )
                if plan_ids
                else {}
            )
            works = (
                dict(
                    self.session.execute(
                        select(WorkItem.id, WorkItem.title).where(WorkItem.id.in_(work_ids))
                    ).all()
                )
                if work_ids
                else {}
            )
            checkins = (
                dict(
                    self.session.execute(
                        select(Checkin.id, Checkin.title).where(Checkin.id.in_(checkin_ids))
                    ).all()
                )
                if checkin_ids
                else {}
            )
            thread_ids = [r.id for r in rows]
            turn_stats: dict[UUID, tuple[int, str | None]] = {}
            if thread_ids:
                for tid, count in self.session.execute(
                    select(CoachingTurn.thread_id, func.count())
                    .where(CoachingTurn.thread_id.in_(thread_ids))
                    .group_by(CoachingTurn.thread_id)
                ):
                    turn_stats[tid] = (count, None)
                for tid in thread_ids:
                    latest_q = self.session.scalar(
                        select(CoachingTurn.question)
                        .where(CoachingTurn.thread_id == tid)
                        .order_by(CoachingTurn.number.desc())
                        .limit(1)
                    )
                    if tid in turn_stats:
                        turn_stats[tid] = (turn_stats[tid][0], latest_q)
            items = []
            for row in rows:
                anchor_id = (
                    row.work_id
                    if row.anchor_kind == "WORK"
                    else row.checkin_id
                    if row.anchor_kind == "CHECKIN"
                    else row.plan_id
                    if row.anchor_kind == "PLAN"
                    else row.cycle_id
                )
                title = (
                    works.get(row.work_id)
                    if row.work_id
                    else checkins.get(row.checkin_id)
                    if row.checkin_id
                    else plans.get(row.plan_id)
                    if row.plan_id
                    else cycles.get(row.cycle_id)
                ) or cycles.get(row.cycle_id, "Ngữ cảnh công việc")
                count, latest_q = turn_stats.get(row.id, (0, None))
                items.append(
                    {
                        **self.header(row),
                        "anchor_id": str(anchor_id),
                        "cycle_name": cycles.get(row.cycle_id, ""),
                        "title": str(title)[:120],
                        "turn_count": count,
                        "latest_question": latest_q,
                    }
                )
            return {"items": items, "total": total, "page": page, "page_size": 20}

    def available_contexts(self, actor: User) -> dict[str, Any]:
        self.role(actor)
        with self.session.begin():
            if actor.role == UserRole.HR:
                cycles = list(
                    self.session.scalars(
                        select(ReviewCycle)
                        .where(ReviewCycle.workflow_mode == "CONTINUOUS")
                        .order_by(ReviewCycle.start_date.desc())
                        .limit(20)
                    )
                )
                return {
                    "configured": self.settings.ai_configured,
                    "ai_mode": self.settings.effective_ai_mode,
                    "contexts": [
                        {
                            "anchor_kind": "CYCLE",
                            "anchor_id": str(c.id),
                            "title": c.name,
                            "subtitle": f"Điều phối chu kỳ · {c.status.value}",
                        }
                        for c in cycles
                    ],
                }
            from app.modules.employees.models import Employee
            from app.modules.employees.repository import employee_scope
            from app.modules.review_cycles.models import CycleParticipant

            rows = self.session.execute(
                select(WorkPlan, Employee, ReviewCycle)
                .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
                .join(Employee, CycleParticipant.employee_id == Employee.id)
                .join(ReviewCycle, CycleParticipant.cycle_id == ReviewCycle.id)
                .where(
                    employee_scope(actor),
                    ReviewCycle.workflow_mode == "CONTINUOUS",
                )
                .order_by(ReviewCycle.start_date.desc(), Employee.display_name)
                .limit(30)
            ).all()
            contexts: list[dict[str, str]] = []
            for plan, emp, cycle in rows:
                contexts.append(
                    {
                        "anchor_kind": "PLAN",
                        "anchor_id": str(plan.id),
                        "title": f"Kế hoạch · {emp.display_name}",
                        "subtitle": cycle.name,
                    }
                )
            work_rows = self.session.execute(
                select(WorkItem, Employee)
                .join(WorkPlan, WorkItem.plan_id == WorkPlan.id)
                .join(CycleParticipant, WorkPlan.participant_id == CycleParticipant.id)
                .join(Employee, CycleParticipant.employee_id == Employee.id)
                .where(
                    employee_scope(actor),
                    WorkItem.status.notin_(["ACCEPTED", "CANCELLED"]),
                )
                .order_by(WorkItem.blocked.desc(), WorkItem.due_at.asc())
                .limit(15)
            ).all()
            for item, emp in work_rows:
                item_state = "Đang vướng" if item.blocked else item.status
                contexts.append(
                    {
                        "anchor_kind": "WORK",
                        "anchor_id": str(item.id),
                        "title": f"Công việc · {item.title}",
                        "subtitle": f"{emp.display_name} · {item_state}",
                    }
                )
            return {
                "configured": self.settings.ai_configured,
                "ai_mode": self.settings.effective_ai_mode,
                "contexts": contexts,
            }

    def create(
        self, context: AuthContext, csrf: CsrfCheck, data: ThreadCreate, request_id: str
    ) -> dict[str, Any]:
        self.role(context.user)
        with self.session.begin():
            OrganizationRepository(self.session).lock_guard()
            row, version, _ = self.anchor(context.user, data.anchor_kind, data.anchor_id)
            actor = self.authorize(context, csrf, row)
            # Locks may have waited; refresh the anchor version after obtaining them.
            self.session.expire_all()
            row, version, _ = self.anchor(actor, data.anchor_kind, data.anchor_id)
            intent = fingerprint(data.model_dump(mode="json"))
            replay = self.session.scalar(
                select(CoachingThread).where(
                    CoachingThread.owner_id == actor.id,
                    CoachingThread.client_request_id == data.client_request_id,
                )
            )
            if replay:
                if replay.request_hash != intent:
                    raise ApiError(
                        409, "request_id_conflict", "Request ID belongs to another intent"
                    )
                ContextBuilder(self.session).scope(replay, actor)
                return self.header(replay)
            require_version(version, data.expected_version)
            row.client_request_id, row.request_hash = data.client_request_id, intent
            self.session.add(row)
            self.session.flush()
            self.audit(actor, "thread_created", row.id, request_id)
            return self.header(row)

    @staticmethod
    def header(row: CoachingThread) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "version": row.version,
            "audience": row.audience,
            "anchor_kind": row.anchor_kind,
            "cycle_id": str(row.cycle_id),
            "plan_id": str(row.plan_id) if row.plan_id else None,
            "work_id": str(row.work_id) if row.work_id else None,
            "checkin_id": str(row.checkin_id) if row.checkin_id else None,
            "created_at": row.created_at.isoformat(),
        }

    def listing(self, actor: User, kind: str, identifier: UUID, page: int) -> dict[str, Any]:
        with self.session.begin():
            anchor, _, _ = self.anchor(actor, kind, identifier)
            # Scope is applied before offset/count, not by filtering an already paged list.
            scope = (
                CoachingThread.cycle_id == anchor.cycle_id
                if kind == "CYCLE"
                else CoachingThread.work_id == anchor.work_id
                if kind == "WORK"
                else CoachingThread.checkin_id == anchor.checkin_id
                if kind == "CHECKIN"
                else CoachingThread.plan_id == anchor.plan_id
            )
            query = select(CoachingThread).where(
                CoachingThread.owner_id == actor.id,
                CoachingThread.audience == anchor.audience,
                CoachingThread.anchor_kind == kind,
                scope,
            )
            total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
            rows = self.session.scalars(
                query.order_by(CoachingThread.created_at.desc(), CoachingThread.id.desc())
                .offset((page - 1) * 20)
                .limit(20)
            )
            return {
                "items": [self.header(r) for r in rows],
                "total": total,
                "page": page,
                "page_size": 20,
            }

    def view(
        self,
        row: CoachingTurn,
        saved: CoachingContext,
        current: dict[str, Any],
        *,
        include_sources: bool = False,
        source_permitted: bool | None = None,
    ) -> dict[str, Any]:
        restricted = not (
            ContextBuilder(self.session).permitted_sources(saved.data["sources"])
            if source_permitted is None
            else source_permitted
        )
        freshness = (
            "RESTRICTED"
            if restricted
            else ("CURRENT" if saved.content_hash == current["hash"] else "STALE")
        )
        expired = row.status == "RUNNING" and row.lease_until <= self.now()
        return {
            "id": str(row.id),
            "number": row.number,
            "question": row.question,
            "status": "FAILED" if expired else row.status,
            "error_code": "generation_expired" if expired else row.error_code,
            "freshness": freshness,
            "as_of": saved.data["as_of"],
            "omitted": saved.data["omitted"],
            "model": row.actual_model or row.model,
            "output": None if restricted else row.output,
            "sources": saved.data["sources"] if include_sources and not restricted else [],
            "advisory": True,
        }

    def detail(self, actor: User, identifier: UUID, page: int) -> dict[str, Any]:
        with self.session.begin():
            self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            thread = self.thread(actor, identifier)
            current = ContextBuilder(self.session).build(thread, actor)
            total = (
                self.session.scalar(
                    select(func.count())
                    .select_from(CoachingTurn)
                    .where(CoachingTurn.thread_id == thread.id)
                )
                or 0
            )
            rows = self.session.execute(
                select(CoachingTurn, CoachingContext)
                .join(CoachingContext, CoachingContext.id == CoachingTurn.id)
                .where(CoachingTurn.thread_id == thread.id)
                .order_by(CoachingTurn.number.desc())
                .offset((page - 1) * 20)
                .limit(20)
            ).all()
            permissions = ContextBuilder(self.session).permitted_many(
                [c.data["sources"] for _, c in rows]
            )
            return {
                **self.header(thread),
                "configured": self.settings.ai_configured,
                "ai_mode": self.settings.effective_ai_mode,
                "turns": {
                    "items": [
                        self.view(r, c, current, source_permitted=allowed)
                        for (r, c), allowed in zip(rows, permissions, strict=True)
                    ],
                    "total": total,
                    "page": page,
                    "page_size": 20,
                },
                "facts": ContextBuilder.payload(current),
                "can_handoff": actor.role != UserRole.HR,
            }

    def turn_detail(self, actor: User, identifier: UUID, page: int) -> dict[str, Any]:
        with self.session.begin():
            self.session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            row = self.session.scalar(
                select(CoachingTurn).where(
                    CoachingTurn.id == identifier, CoachingTurn.actor_id == actor.id
                )
            )
            if row is None:
                denied()
            assert row is not None
            thread = self.thread(actor, row.thread_id)
            current = ContextBuilder(self.session).build(thread, actor)
            saved = self.session.get(CoachingContext, row.id)
            assert saved is not None
            view = self.view(row, saved, current, include_sources=True)
            sources = view.pop("sources")
            return {
                **view,
                "sources": {
                    "items": sources[(page - 1) * 20 : page * 20],
                    "total": len(sources),
                    "page": page,
                    "page_size": 20,
                },
            }

    def reserve(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: TurnCreate,
        request_id: str,
    ) -> tuple[Reservation | None, dict[str, Any]]:
        self.role(context.user)
        with self.session.begin():
            OrganizationRepository(self.session).lock_guard()
            thread = self.thread(context.user, identifier)
            actor = self.authorize(context, csrf, thread)
            self.session.refresh(thread, with_for_update=True)
            current = ContextBuilder(self.session).build(thread, actor)
            intent = fingerprint({"thread": str(identifier), **data.model_dump(mode="json")})
            replay = self.session.scalar(
                select(CoachingTurn).where(
                    CoachingTurn.actor_id == actor.id,
                    CoachingTurn.client_request_id == data.client_request_id,
                )
            )
            if replay:
                if replay.request_hash != intent:
                    raise ApiError(
                        409, "request_id_conflict", "Request ID belongs to another intent"
                    )
                saved = self.session.get(CoachingContext, replay.id)
                assert saved is not None
                return None, {"turn": self.view(replay, saved, current), "version": thread.version}
            require_version(thread.version, data.expected_version)
            if not self.settings.ai_configured:
                raise ApiError(503, "ai_not_configured", "Gemini is not configured")
            now = self.now()
            if data.retry_of:
                retry = self.session.scalar(
                    select(CoachingTurn).where(
                        CoachingTurn.id == data.retry_of,
                        CoachingTurn.thread_id == thread.id,
                        CoachingTurn.actor_id == actor.id,
                    )
                )
                if (
                    retry is None
                    or retry.question != data.question
                    or (
                        retry.status != "FAILED"
                        and not (retry.status == "RUNNING" and retry.lease_until <= now)
                    )
                ):
                    raise ApiError(
                        409, "invalid_retry", "Only a failed identical question can be retried"
                    )
            for expired in self.session.scalars(
                select(CoachingTurn)
                .where(
                    CoachingTurn.actor_id == actor.id,
                    CoachingTurn.status == "RUNNING",
                    CoachingTurn.lease_until <= now,
                )
                .with_for_update()
            ):
                expired.status, expired.error_code, expired.completed_at = (
                    "FAILED",
                    "generation_expired",
                    now,
                )
                self.audit(actor, "expired", expired.id, request_id)
            self.session.flush()
            running = (
                self.session.scalar(
                    select(func.count())
                    .select_from(CoachingTurn)
                    .where(CoachingTurn.status == "RUNNING", CoachingTurn.lease_until > now)
                )
                or 0
            )
            own_running = self.session.scalar(
                select(CoachingTurn.id).where(
                    CoachingTurn.actor_id == actor.id, CoachingTurn.status == "RUNNING"
                )
            )
            if own_running or running >= self.settings.coaching_max_running:
                raise ApiError(409, "generation_in_progress", "A coaching request is running")
            recent = (
                self.session.scalar(
                    select(func.count())
                    .select_from(CoachingTurn)
                    .where(
                        CoachingTurn.actor_id == actor.id,
                        CoachingTurn.reserved_at > now - timedelta(minutes=10),
                    )
                )
                or 0
            )
            latest = self.session.scalar(
                select(func.max(CoachingTurn.reserved_at)).where(CoachingTurn.actor_id == actor.id)
            )
            if recent >= self.settings.coaching_requests_per_10_minutes or (
                latest and now < latest + timedelta(seconds=10)
            ):
                raise ApiError(429, "coaching_rate_limited", "Wait before sending another question")
            day = now.replace(hour=0, minute=0, second=0, microsecond=0)
            key = f"{actor.id}:day:{day.date()}"
            bucket = self.session.get(CoachingUsageBucket, key)
            if bucket is None:
                bucket = CoachingUsageBucket(
                    key=key, attempts=0, expires_at=day + timedelta(days=1)
                )
                self.session.add(bucket)
            if bucket.attempts >= self.settings.coaching_requests_per_day:
                raise ApiError(429, "coaching_daily_limit", "Daily coaching limit reached")
            bucket.attempts += 1
            history: list[dict[str, Any]] = []
            old_rows = self.session.execute(
                select(CoachingTurn, CoachingContext)
                .join(CoachingContext, CoachingContext.id == CoachingTurn.id)
                .where(CoachingTurn.thread_id == thread.id, CoachingTurn.status == "SUCCEEDED")
                .order_by(CoachingTurn.number.desc())
                .limit(6)
            ).all()
            permissions = ContextBuilder(self.session).permitted_many(
                [c.data["sources"] for _, c in old_rows]
            )
            for (old, saved), allowed in zip(old_rows, permissions, strict=True):
                if allowed:
                    history.append(
                        {
                            "question": redact(old.question, []),
                            "advisory": old.output,
                            "as_of": saved.data["as_of"],
                            "historical_not_verified": True,
                        }
                    )
            history.reverse()
            payload: dict[str, Any] = {
                "audience": thread.audience,
                "context": ContextBuilder.payload(current),
                "question": redact(data.question, []),
                "history": history,
                "history_omitted": 0,
                "history_limit": 6,
                "history_selection": "latest_permitted_successful_turns",
            }
            while (
                history
                and len(canonical(payload).encode()) + len(SYSTEM_PROMPT.encode())
                > MAX_PAYLOAD_BYTES
            ):
                history.pop(0)
                payload["history_omitted"] += 1
            if len(canonical(payload).encode()) + len(SYSTEM_PROMPT.encode()) > MAX_PAYLOAD_BYTES:
                raise ApiError(422, "coaching_input_too_large", "Context exceeds the input budget")
            number = (
                self.session.scalar(
                    select(func.max(CoachingTurn.number)).where(CoachingTurn.thread_id == thread.id)
                )
                or 0
            ) + 1
            row = CoachingTurn(
                thread_id=thread.id,
                actor_id=actor.id,
                number=number,
                question=data.question,
                client_request_id=data.client_request_id,
                request_hash=intent,
                retry_of=data.retry_of,
                model=self.settings.active_ai_model,
                reserved_at=now,
                lease_until=now + timedelta(seconds=self.settings.gemini_timeout_seconds + 15),
            )
            self.session.add(row)
            self.session.flush()
            # Keep the exact *sanitized* request, including the bounded selected history.
            saved = CoachingContext(
                id=row.id, data={**current, "request": payload}, content_hash=current["hash"]
            )
            self.session.add(saved)
            thread.version += 1
            self.audit(actor, "requested", row.id, request_id)
            old_keys = (
                select(CoachingUsageBucket.key)
                .where(CoachingUsageBucket.expires_at < day)
                .limit(100)
            )
            self.session.execute(
                delete(CoachingUsageBucket).where(CoachingUsageBucket.key.in_(old_keys))
            )
            self.session.flush()
            return Reservation(row.id, thread.id, row.fence, payload), {
                "turn": self.view(row, saved, current),
                "version": thread.version,
            }

    def complete(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        reservation: Reservation,
        result: CoachingResult | None,
        error: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        denial: ApiError | None = None
        with self.session.begin():
            self.session.expire_all()
            OrganizationRepository(self.session).lock_guard()
            thread = self.session.get(CoachingThread, reservation.thread_id)
            assert thread is not None
            actor: User | None = None
            try:
                actor = self.authorize(context, csrf, thread)
            except ApiError as rejected:
                denial = rejected
            self.session.refresh(thread, with_for_update=True)
            row = self.session.get(
                CoachingTurn, reservation.turn_id, with_for_update=True, populate_existing=True
            )
            saved = self.session.get(CoachingContext, reservation.turn_id)
            assert row is not None and saved is not None
            if row.status != "RUNNING" or row.fence != reservation.fence:
                raise ApiError(409, "generation_expired", "The coaching lease was replaced")
            if denial:
                error = "authority_changed"
            elif row.lease_until <= self.now():
                error = "generation_expired"
            elif not ContextBuilder(self.session).permitted_sources(saved.data["sources"]):
                error = "source_restricted"
            if not error:
                try:
                    assert result is not None
                    if result.model is not None and (
                        not isinstance(result.model, str) or len(result.model) > 128
                    ):
                        raise ValueError("Invalid model identifier")
                    output = CoachingOutput.model_validate(result.output.model_dump())
                    aliases = {s["alias"] for s in saved.data["sources"]}
                    if any(set(o.source_ids) - aliases for o in output.observations):
                        raise ValueError("Unknown citation")
                    row.output = output.model_dump()
                    row.actual_model = result.model
                except (ValueError, AttributeError):
                    error = "provider_invalid_output"
            row.status = "FAILED" if error else "SUCCEEDED"
            row.error_code, row.completed_at = error, self.now()
            if error:
                row.output = None
            thread.version += 1
            self.audit(actor, "failed" if error else "succeeded", row.id, request_id)
            current = (
                ContextBuilder(self.session).build(thread, actor)
                if actor and not denial
                else saved.data
            )
            view = {"turn": self.view(row, saved, current), "version": thread.version}
        if denial:
            raise denial
        return view

    def ask(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: TurnCreate,
        request_id: str,
        provider: CoachingProvider,
    ) -> dict[str, Any]:
        reservation, view = self.reserve(context, csrf, identifier, data, request_id)
        if reservation is None:
            return view
        result: CoachingResult | None = None
        error: str | None = None
        try:
            result = provider.generate(reservation.payload)
        except ProviderError as failure:
            error = (
                failure.code
                if failure.code
                in {
                    "provider_timeout",
                    "provider_unavailable",
                    "provider_configuration",
                    "provider_model_unavailable",
                    "provider_quota",
                    "provider_invalid_output",
                    "provider_blocked",
                }
                else "provider_unavailable"
            )
        except Exception:
            error = "provider_unavailable"
        return self.complete(context, csrf, reservation, result, error, request_id)
