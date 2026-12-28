from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.modules.auth.router import require_csrf, require_same_origin
from app.modules.coaching.handoffs import HandoffService
from app.modules.coaching.schemas import HandoffConfirm, HandoffPreview, ThreadCreate, TurnCreate
from app.modules.coaching.service import CoachingService
from app.modules.work_management.router import Actor, Database, Page

router = APIRouter(prefix="/api/v1/coaching", tags=["coaching"])


@router.get("/availability")
def availability(
    context: Actor,
    session: Database,
    request: Request,
    anchor_kind: Literal["PLAN", "WORK", "CHECKIN", "CYCLE"],
    anchor_id: UUID,
) -> Any:
    return CoachingService(session, request.app.state.settings).availability(
        context.user, anchor_kind, anchor_id
    )


@router.get("/my-threads")
def my_threads(context: Actor, session: Database, request: Request, page: Page = 1) -> Any:
    return CoachingService(session, request.app.state.settings).my_threads(context.user, page)


@router.get("/contexts")
def contexts(context: Actor, session: Database, request: Request) -> Any:
    return CoachingService(session, request.app.state.settings).available_contexts(context.user)


@router.get("/threads")
def threads(
    context: Actor,
    session: Database,
    request: Request,
    anchor_kind: Literal["PLAN", "WORK", "CHECKIN", "CYCLE"],
    anchor_id: UUID,
    page: Page = 1,
) -> Any:
    return CoachingService(session, request.app.state.settings).listing(
        context.user, anchor_kind, anchor_id, page
    )


@router.post("/threads", dependencies=[Depends(require_same_origin)])
def create_thread(context: Actor, session: Database, request: Request, data: ThreadCreate) -> Any:
    return CoachingService(session, request.app.state.settings).create(
        context, lambda row: require_csrf(request, row), data, request.state.request_id
    )


@router.get("/threads/{identifier}")
def thread(
    identifier: UUID, context: Actor, session: Database, request: Request, page: Page = 1
) -> Any:
    return CoachingService(session, request.app.state.settings).detail(
        context.user, identifier, page
    )


@router.post("/threads/{identifier}/turns", dependencies=[Depends(require_same_origin)])
def ask(
    identifier: UUID, context: Actor, session: Database, request: Request, data: TurnCreate
) -> Any:
    return CoachingService(session, request.app.state.settings).ask(
        context,
        lambda row: require_csrf(request, row),
        identifier,
        data,
        request.state.request_id,
        request.app.state.coaching_provider,
    )


@router.get("/threads/{identifier}/destinations")
def destinations(
    identifier: UUID,
    context: Actor,
    session: Database,
    request: Request,
    kind: Literal["CREATE_WORK", "PREPARE_CHECKIN", "SHARE_EXCERPT"],
    page: Page = 1,
) -> Any:
    return HandoffService(session, request.app.state.settings).destinations(
        context.user, identifier, kind, page
    )


@router.get("/turns/{identifier}")
@router.get("/turns/{identifier}/sources")
def sources(
    identifier: UUID, context: Actor, session: Database, request: Request, page: Page = 1
) -> Any:
    return CoachingService(session, request.app.state.settings).turn_detail(
        context.user, identifier, page
    )


@router.post("/turns/{identifier}/handoffs/preview", dependencies=[Depends(require_same_origin)])
def preview(
    identifier: UUID, context: Actor, session: Database, request: Request, data: HandoffPreview
) -> Any:
    return HandoffService(session, request.app.state.settings).preview(
        context, lambda row: require_csrf(request, row), identifier, data, request.state.request_id
    )


@router.post("/handoffs/{identifier}/confirm", dependencies=[Depends(require_same_origin)])
def confirm(
    identifier: UUID, context: Actor, session: Database, request: Request, data: HandoffConfirm
) -> Any:
    return HandoffService(session, request.app.state.settings).confirm(
        context, lambda row: require_csrf(request, row), identifier, data, request.state.request_id
    )
