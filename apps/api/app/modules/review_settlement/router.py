from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.modules.auth.router import require_csrf, require_same_origin
from app.modules.review_settlement.queue import queue
from app.modules.review_settlement.schemas import (
    CaseAction,
    CaseCreate,
    Command,
    Discuss,
    Disposition,
    Finalize,
    Publish,
)
from app.modules.review_settlement.service import SettlementService
from app.modules.work_management.router import Actor, Database, Page

router = APIRouter(prefix="/api/v1/settlements", tags=["continuous settlement"])
Filter = Annotated[str, Query(max_length=100)]


@router.get("/cycles/{identifier}/queue")
def settlement_queue(
    identifier: UUID,
    context: Actor,
    session: Database,
    page: Page = 1,
    state: Literal["PREPARING", "PUBLISHED", "STALE", "FINALIZED"] | None = None,
    q: Filter = "",
    department: Filter = "",
    manager: Filter = "",
) -> dict[str, Any]:
    return queue(
        session,
        context.user,
        identifier,
        page=page,
        state=state,
        q=q,
        department=department,
        manager=manager,
    )


@router.get("/employees/{identifier}")
def employee_detail(
    identifier: UUID, cycle_id: UUID, context: Actor, session: Database, page: Page = 1
) -> dict[str, Any]:
    return SettlementService(session).read_employee(identifier, cycle_id, context.user, page)


@router.get("/cycles/{identifier}")
def close_context(identifier: UUID, context: Actor, session: Database) -> dict[str, Any]:
    return SettlementService(session).close_context(identifier, context.user)


@router.post("/cycles/{identifier}/close", dependencies=[Depends(require_same_origin)])
def close(
    identifier: UUID, data: Command, context: Actor, session: Database, request: Request
) -> dict[str, Any]:
    return SettlementService(session).close(
        identifier, data, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.get("/participants/{identifier}")
def detail(identifier: UUID, context: Actor, session: Database, page: Page = 1) -> dict[str, Any]:
    return SettlementService(session).read(identifier, context.user, page)


@router.post("/participants/{identifier}/publish", dependencies=[Depends(require_same_origin)])
def publish(
    identifier: UUID, data: Publish, context: Actor, session: Database, request: Request
) -> dict[str, Any]:
    return SettlementService(session).publish(
        identifier, data, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.post("/participants/{identifier}/discuss", dependencies=[Depends(require_same_origin)])
def discuss(
    identifier: UUID, data: Discuss, context: Actor, session: Database, request: Request
) -> dict[str, Any]:
    return SettlementService(session).discuss(
        identifier, data, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.post("/participants/{identifier}/finalize", dependencies=[Depends(require_same_origin)])
def finalize(
    identifier: UUID, data: Finalize, context: Actor, session: Database, request: Request
) -> dict[str, Any]:
    return SettlementService(session).finalize(
        identifier, data, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.post("/participants/{identifier}/dispositions", dependencies=[Depends(require_same_origin)])
def dispose(
    identifier: UUID, data: Disposition, context: Actor, session: Database, request: Request
) -> dict[str, Any]:
    return SettlementService(session).dispose(
        identifier, data, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.post("/participants/{identifier}/cases", dependencies=[Depends(require_same_origin)])
def request_case(
    identifier: UUID, data: CaseCreate, context: Actor, session: Database, request: Request
) -> dict[str, Any]:
    return SettlementService(session).request_case(
        identifier, data, context, lambda row: require_csrf(request, row), request.state.request_id
    )


@router.post(
    "/participants/{identifier}/cases/{case_id}", dependencies=[Depends(require_same_origin)]
)
def case_action(
    identifier: UUID,
    case_id: UUID,
    data: CaseAction,
    context: Actor,
    session: Database,
    request: Request,
) -> dict[str, Any]:
    return SettlementService(session).case_action(
        identifier,
        case_id,
        data,
        context,
        lambda row: require_csrf(request, row),
        request.state.request_id,
    )
