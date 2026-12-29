from __future__ import annotations

from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import get_db_session
from app.core.policies import AuthContext, require_roles
from app.modules.auth.router import require_csrf, require_same_origin
from app.modules.intelligence.schemas import (
    MlMetricsResponse,
    RagQueryRequest,
    RagQueryResponse,
    RagReindexRequest,
    RagReindexResponse,
    RiskOverviewResponse,
)
from app.modules.intelligence.use_cases import IntelligenceService
from app.modules.users.models import UserRole

router = APIRouter(prefix="/api/v1/intelligence", tags=["intelligence"])

Database = Annotated[Session, Depends(get_db_session)]
AllRoles = Annotated[
    AuthContext,
    Depends(require_roles(UserRole.EMPLOYEE, UserRole.MANAGER, UserRole.HR, UserRole.ADMIN)),
]
RagAdminRoles = Annotated[
    AuthContext,
    Depends(require_roles(UserRole.HR, UserRole.MANAGER, UserRole.ADMIN)),
]


def get_intelligence_service(request: Request, session: Database) -> IntelligenceService:
    return IntelligenceService(session, cast(Settings, request.app.state.settings))


Service = Annotated[IntelligenceService, Depends(get_intelligence_service)]


@router.get("/risk", response_model=RiskOverviewResponse)
def get_risk_predictions(
    context: AllRoles,
    service: Service,
    request: Request,
    response: Response,
    cycle_id: UUID | None = None,
    refresh: bool = False,
) -> RiskOverviewResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.get_risk_overview(
        context=context,
        cycle_id=cycle_id,
        request_id=request.state.request_id,
        refresh=refresh,
    )


@router.get("/ml/metrics", response_model=MlMetricsResponse)
def get_ml_metrics(
    _context: AllRoles,
    service: Service,
    response: Response,
    cycle_id: UUID | None = None,
) -> MlMetricsResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.get_ml_metrics(cycle_id=cycle_id)


@router.post(
    "/rag/reindex",
    response_model=RagReindexResponse,
    dependencies=[Depends(require_same_origin)],
)
def reindex_rag_chunks(
    context: RagAdminRoles,
    service: Service,
    request: Request,
    response: Response,
    body: Annotated[RagReindexRequest | None, Body()] = None,
) -> RagReindexResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.reindex_rag(
        context=context,
        body=body or RagReindexRequest(),
        csrf=lambda row: require_csrf(request, row),
        request_id=request.state.request_id,
    )


@router.post(
    "/rag/query",
    response_model=RagQueryResponse,
    dependencies=[Depends(require_same_origin)],
)
def query_rag(
    body: RagQueryRequest,
    context: AllRoles,
    service: Service,
    request: Request,
    response: Response,
) -> RagQueryResponse:
    response.headers["Cache-Control"] = "no-store"
    return service.query_rag(
        context=context,
        body=body,
        csrf=lambda row: require_csrf(request, row),
        request_id=request.state.request_id,
    )
