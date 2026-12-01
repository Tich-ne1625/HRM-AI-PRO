from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.core.domain_writes import CsrfCheck, require_version
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.ai.input_builder import fingerprint
from app.modules.coaching.context import ContextBuilder, denied
from app.modules.coaching.models import (
    CoachingContext,
    CoachingHandoff,
    CoachingThread,
    CoachingTurn,
)
from app.modules.coaching.schemas import HandoffConfirm, HandoffPreview
from app.modules.coaching.service import CoachingService
from app.modules.employees.models import Employee
from app.modules.organization.repository import OrganizationRepository
from app.modules.progress.checkins import CheckinService
from app.modules.progress.models import Checkin, CheckinPreparation
from app.modules.progress.schemas import PreparationDraft
from app.modules.review_cycles.models import CycleStatus, ReviewCycle
from app.modules.users.models import User, UserRole
from app.modules.work_management.models import WorkEvent, WorkItem, WorkPlan
from app.modules.work_management.schemas import WorkAction, WorkCreate
from app.modules.work_management.service import WorkService


class HandoffService(CoachingService):
    def destinations(self, actor: User, identifier: UUID, kind: str, page: int) -> dict[str, Any]:
        with self.session.begin():
            thread = self.thread(actor, identifier)
            if actor.role == UserRole.HR or thread.plan_id is None:
                raise ApiError(403, "forbidden", "No personal handoff")
            plan, _, employee, cycle = ContextBuilder(self.session).repo.plan(
                thread.plan_id, actor, hr=False
            )
            model: Any = WorkItem if kind == "SHARE_EXCERPT" else Checkin
            query = select(model).where(model.plan_id == plan.id)
            if kind == "PREPARE_CHECKIN":
                query = query.where(model.status.in_(["SCHEDULED", "OPEN"]))
            rows = list(
                self.session.scalars(query.order_by(model.id).offset((page - 1) * 20).limit(21))
            )
            preparations = (
                {
                    p.checkin_id: p
                    for p in self.session.scalars(
                        select(CheckinPreparation).where(
                            CheckinPreparation.checkin_id.in_([r.id for r in rows[:20]]),
                            CheckinPreparation.author_id == actor.id,
                        )
                    )
                }
                if kind == "PREPARE_CHECKIN" and rows
                else {}
            )
            items = []
            for row in rows[:20]:
                preparation = preparations.get(row.id)
                items.append(
                    {
                        "id": str(row.id),
                        "title": row.title,
                        "version": row.version,
                        "preparation_version": preparation.version if preparation else 1,
                        "shared": preparation.shared if preparation else False,
                    }
                )
            return {
                "items": items,
                "page": page,
                "has_more": len(rows) > 20,
                "plan": WorkService(self.session).plan_view(plan, employee, cycle, actor),
            }

    def ready(
        self, context: AuthContext, csrf: CsrfCheck, turn_id: UUID
    ) -> tuple[CoachingTurn, CoachingThread, User, WorkPlan, Employee, ReviewCycle]:
        turn = self.session.scalar(
            select(CoachingTurn).where(
                CoachingTurn.id == turn_id, CoachingTurn.actor_id == context.user.id
            )
        )
        if turn is None:
            denied()
        assert turn is not None
        thread = self.thread(context.user, turn.thread_id)
        actor = self.authorize(context, csrf, thread)
        if actor.role == UserRole.HR or thread.plan_id is None:
            raise ApiError(403, "forbidden", "Coordination advice has no personal handoff")
        saved = self.session.get(CoachingContext, turn.id)
        assert saved is not None
        current = ContextBuilder(self.session).build(thread, actor)
        if (
            turn.status != "SUCCEEDED"
            or saved.content_hash != current["hash"]
            or not ContextBuilder(self.session).permitted_sources(saved.data["sources"])
        ):
            raise ApiError(409, "coaching_stale", "Ask again using the current permitted evidence")
        plan, _, employee, cycle = ContextBuilder(self.session).repo.plan(
            thread.plan_id, actor, hr=False, lock=True
        )
        if cycle.status != CycleStatus.ACTIVE:
            raise ApiError(409, "work_not_ready", "Handoffs require an active cycle")
        return turn, thread, actor, plan, employee, cycle

    @staticmethod
    def blocks(output: dict[str, Any]) -> dict[str, str]:
        result = {"answer": output["answer"]}
        result.update({f"observation:{i}": o["text"] for i, o in enumerate(output["observations"])})
        result.update({f"suggestion:{i}": s["text"] for i, s in enumerate(output["suggestions"])})
        return result

    @staticmethod
    def view_handoff(row: CoachingHandoff, *, include_preview: bool = True) -> dict[str, Any]:
        return {
            "id": str(row.id),
            "kind": row.kind,
            "content_hash": row.content_hash,
            "expires_at": row.expires_at.isoformat(),
            "preview": row.payload if include_preview else None,
            "result": row.result,
        }

    def preview(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: HandoffPreview,
        request_id: str,
    ) -> dict[str, Any]:
        self.role(context.user)
        with self.session.begin():
            OrganizationRepository(self.session).lock_guard()
            turn, thread, actor, plan, employee, _ = self.ready(context, csrf, identifier)
            intent = fingerprint({"turn": str(identifier), **data.model_dump(mode="json")})
            replay = self.session.scalar(
                select(CoachingHandoff).where(
                    CoachingHandoff.owner_id == actor.id,
                    CoachingHandoff.client_request_id == data.client_request_id,
                )
            )
            if replay:
                if replay.request_hash != intent:
                    raise ApiError(409, "request_id_conflict", "Preview request ID was reused")
                return self.view_handoff(replay)
            require_version(thread.version, data.expected_version)
            assert turn.output is not None
            blocks = self.blocks(turn.output)
            if any(b not in blocks for b in data.block_ids):
                raise ApiError(422, "invalid_coaching_block", "Choose blocks from this answer")
            excerpt = "\n\n".join(blocks[b] for b in data.block_ids)
            body = "[Lời khuyên AI do người dùng chọn chia sẻ]\n" + excerpt
            if data.note:
                body += "\n\n[Ý kiến người gửi]\n" + data.note
            if len(body) > 5000:
                raise ApiError(422, "coaching_excerpt_too_large", "Choose fewer answer blocks")
            payload: dict[str, Any] = {
                "block_ids": data.block_ids,
                "excerpt": excerpt,
                "body": body,
                "target_id": str(data.target_id) if data.target_id else None,
                "target_version": data.target_version,
                "plan_id": str(plan.id),
            }
            repo = ContextBuilder(self.session).repo
            manager = repo.manager(employee)
            assert manager is not None
            if data.kind == "CREATE_WORK":
                require_version(plan.version, data.target_version)
                assert data.work is not None
                payload["work"] = data.work.model_dump(mode="json")
                payload["result_status"] = "TODO" if actor.id == manager.id else "PROPOSED"
                payload["recipient_ids"] = [
                    str(manager.id if actor.id == employee.user_id else employee.user_id)
                ]
            elif data.kind == "PREPARE_CHECKIN":
                meeting = self.session.get(Checkin, data.target_id)
                if meeting is None or meeting.plan_id != plan.id:
                    denied()
                assert meeting is not None
                if meeting.status not in {"SCHEDULED", "OPEN"}:
                    raise ApiError(409, "checkin_state_conflict", "Preparation is closed")
                preparation = self.session.scalar(
                    select(CheckinPreparation).where(
                        CheckinPreparation.checkin_id == meeting.id,
                        CheckinPreparation.author_id == actor.id,
                    )
                )
                if preparation and preparation.shared:
                    raise ApiError(
                        409, "preparation_already_shared", "Edit shared preparation in Check-in"
                    )
                require_version(preparation.version if preparation else 1, data.target_version)
                payload["body"] = ((preparation.body + "\n\n") if preparation else "") + body
                if len(payload["body"]) > 6000:
                    raise ApiError(
                        422, "coaching_excerpt_too_large", "Preparation would exceed its limit"
                    )
                payload["checkin_version"], payload["shared"] = meeting.version, False
                payload["recipient_ids"] = []
            else:
                work = self.session.get(WorkItem, data.target_id)
                if work is None or work.plan_id != plan.id:
                    denied()
                assert work is not None
                require_version(work.version, data.target_version)
                payload["recipient_ids"] = [
                    str(manager.id if actor.id == employee.user_id else employee.user_id)
                ]
                # All automatic sources in a personal context are pair-visible.
                # A shared preparation can be withdrawn; ready() checked it again.
            row = CoachingHandoff(
                turn_id=turn.id,
                owner_id=actor.id,
                plan_id=plan.id,
                client_request_id=data.client_request_id,
                request_hash=intent,
                kind=data.kind,
                payload=payload,
                content_hash=fingerprint(payload),
                expires_at=self.now() + timedelta(minutes=5),
            )
            self.session.add(row)
            self.session.flush()
            self.audit(actor, "handoff_previewed", row.id, request_id)
            return self.view_handoff(row)

    def confirm(
        self,
        context: AuthContext,
        csrf: CsrfCheck,
        identifier: UUID,
        data: HandoffConfirm,
        request_id: str,
    ) -> dict[str, Any]:
        self.role(context.user)
        with self.session.begin():
            OrganizationRepository(self.session).lock_guard()
            row = self.session.scalar(
                select(CoachingHandoff).where(
                    CoachingHandoff.id == identifier, CoachingHandoff.owner_id == context.user.id
                )
            )
            if row is None:
                denied()
            assert row is not None
            turn = self.session.get(CoachingTurn, row.turn_id)
            assert turn is not None
            thread = self.thread(context.user, turn.thread_id)
            actor = self.authorize(context, csrf, thread)
            self.session.refresh(row, with_for_update=True)
            if row.content_hash != data.content_hash:
                raise ApiError(409, "coaching_preview_changed", "Review the exact preview")
            same_request = self.session.scalar(
                select(CoachingHandoff.id).where(
                    CoachingHandoff.owner_id == actor.id,
                    CoachingHandoff.confirm_request_id == data.client_request_id,
                    CoachingHandoff.id != row.id,
                )
            )
            if same_request:
                raise ApiError(409, "request_id_conflict", "Confirmation request ID was reused")
            if row.confirmed_at:
                saved = self.session.get(CoachingContext, row.turn_id)
                assert saved is not None
                allowed = ContextBuilder(self.session).permitted_sources(saved.data["sources"])
                return self.view_handoff(row, include_preview=allowed)
            self.ready(context, csrf, row.turn_id)
            if row.expires_at <= self.now():
                raise ApiError(409, "coaching_preview_expired", "Create a fresh preview")
            payload = row.payload
            command = {
                "client_request_id": row.domain_request_id,
                "expected_version": payload["target_version"],
            }
            if row.kind == "CREATE_WORK":
                work_data = WorkCreate.model_validate({**payload["work"], **command})
                result = WorkService(self.session, join_existing=True).create_work(
                    context, csrf, row.plan_id, work_data, request_id
                )
                row.work_id = UUID(str(result["id"]))
                row.result = {"kind": "work", "id": str(result["id"]), "status": result["status"]}
            elif row.kind == "PREPARE_CHECKIN":
                meeting = self.session.get(Checkin, UUID(payload["target_id"]))
                assert meeting is not None
                require_version(meeting.version, payload["checkin_version"])
                result = CheckinService(self.session, join_existing=True).prepare(
                    context,
                    csrf,
                    meeting.id,
                    PreparationDraft.model_validate(
                        {**command, "body": payload["body"], "shared": False}
                    ),
                    request_id,
                )
                preparation = self.session.scalar(
                    select(CheckinPreparation).where(
                        CheckinPreparation.checkin_id == meeting.id,
                        CheckinPreparation.author_id == actor.id,
                    )
                )
                assert preparation is not None
                row.preparation_id = preparation.id
                row.result = {"kind": "preparation", "id": str(meeting.id), "shared": False}
            else:
                work_id = UUID(payload["target_id"])
                WorkService(self.session, join_existing=True).action(
                    context,
                    csrf,
                    work_id,
                    WorkAction.model_validate(
                        {**command, "action": "comment", "body": payload["body"]}
                    ),
                    request_id,
                )
                event = self.session.scalar(
                    select(WorkEvent).where(
                        WorkEvent.actor_id == actor.id,
                        WorkEvent.client_request_id == row.domain_request_id,
                    )
                )
                assert event is not None
                row.event_id, row.work_id = event.id, work_id
                row.result = {"kind": "comment", "id": str(work_id)}
            row.confirmed_at, row.confirm_request_id = self.now(), data.client_request_id
            self.audit(actor, "handoff_confirmed", row.id, request_id)
            self.session.flush()
            return self.view_handoff(row)
