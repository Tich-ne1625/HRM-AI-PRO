from __future__ import annotations

from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db_session
from app.core.policies import AuthContext, get_auth_context
from app.modules.auth.router import require_csrf, require_same_origin
from app.modules.ingestion.schemas import (
    IngestionEventListResponse,
    IngestionResultResponse,
    SimulateSyncRequest,
)
from app.modules.ingestion.use_cases import IngestionService

router = APIRouter(prefix="/api/v1/ingestion", tags=["ingestion"])

Database = Annotated[Session, Depends(get_db_session)]
Actor = Annotated[AuthContext, Depends(get_auth_context)]


@router.post("/webhooks/github", response_model=IngestionResultResponse)
async def github_webhook(request: Request, session: Database) -> IngestionResultResponse:
    raw_body = await request.body()
    settings = cast(Settings, request.app.state.settings)
    return IngestionService(session).handle_github_webhook(
        settings=settings,
        raw_body=raw_body,
        signature_header=request.headers.get("X-Hub-Signature-256"),
        delivery_id=request.headers.get("X-GitHub-Delivery"),
        event_type=request.headers.get("X-GitHub-Event", "pull_request"),
        request_id=request.state.request_id,
    )


@router.post(
    "/batch-upload",
    response_model=IngestionResultResponse,
    dependencies=[Depends(require_same_origin)],
)
async def batch_upload(
    request: Request,
    context: Actor,
    session: Database,
) -> IngestionResultResponse:
    raw_body = await request.body()
    return IngestionService(session).handle_batch_upload(
        context=context,
        csrf=lambda row: require_csrf(request, row),
        content_type=request.headers.get("Content-Type", "text/csv"),
        raw_body=raw_body,
        filename_header=request.headers.get("X-Filename"),
        idempotency_header=request.headers.get("X-Idempotency-Key"),
        request_id=request.state.request_id,
    )


@router.post(
    "/simulate-sync",
    response_model=IngestionResultResponse,
    dependencies=[Depends(require_same_origin)],
)
def simulate_sync(
    body: SimulateSyncRequest,
    request: Request,
    context: Actor,
    session: Database,
) -> IngestionResultResponse:
    return IngestionService(session).simulate_sync(
        context=context,
        csrf=lambda row: require_csrf(request, row),
        body=body,
        request_id=request.state.request_id,
    )


@router.get("/events", response_model=IngestionEventListResponse)
def list_events(
    context: Actor,
    session: Database,
    page: Annotated[int, Query(ge=1, le=200)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> IngestionEventListResponse:
    return IngestionService(session).list_events(
        actor=context.user,
        page=page,
        page_size=page_size,
    )
