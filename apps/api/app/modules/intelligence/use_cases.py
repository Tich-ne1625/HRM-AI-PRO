from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.domain_writes import CsrfCheck
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.audit.service import AuditWriter
from app.modules.intelligence.engine import (
    MODEL_VERSION,
    EmbeddingProviderError,
    embed_text,
    score_plan,
    synthesize_rag_answer,
    train_and_evaluate,
)
from app.modules.intelligence.repository import IntelligenceRepository
from app.modules.intelligence.schemas import (
    MlMetricsResponse,
    RagCitation,
    RagQueryRequest,
    RagQueryResponse,
    RagReindexRequest,
    RagReindexResponse,
    RiskFactorView,
    RiskFeatureValues,
    RiskOverviewResponse,
    RiskPredictionView,
)
from app.modules.users.models import UserRole


def _source_link(source_type: str, source_id: UUID) -> str:
    if source_type == "work_plan":
        return f"/work-management?planId={source_id}"
    if source_type == "work_submission":
        return f"/work-management?submissionId={source_id}"
    if source_type == "checkin":
        return f"/progress?checkinId={source_id}"
    return f"/feedback?participantId={source_id}"


def _scope_for_role(role: UserRole) -> Literal["SELF", "TEAM", "ALL"]:
    if role == UserRole.EMPLOYEE:
        return "SELF"
    if role == UserRole.MANAGER:
        return "TEAM"
    return "ALL"


class IntelligenceService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = IntelligenceRepository(session)
        self.audit = AuditWriter()

    def get_risk_overview(
        self,
        *,
        context: AuthContext,
        cycle_id: UUID | None,
        request_id: str,
    ) -> RiskOverviewResponse:
        with self.session.begin():
            target_cycle = self.repo.resolve_cycle(cycle_id)
            if cycle_id is not None and target_cycle is None:
                raise ApiError(404, "cycle_not_found", "Review cycle not found")

            employee = self.repo.get_employee_by_user_id(context.user.id)
            all_training_samples = self.repo.load_plan_risk_inputs()
            pipeline, _ = train_and_evaluate(all_training_samples)

            scope = _scope_for_role(context.user.role)
            now = datetime.now(UTC)
            if target_cycle is None:
                return RiskOverviewResponse(
                    cycle_id=None,
                    cycle_name=None,
                    model_version=MODEL_VERSION,
                    scope_applied=scope,
                    generated_at=now,
                    items=[],
                )

            scoped_plans = self.repo.load_plan_risk_inputs(
                cycle_id=target_cycle.id,
                user=context.user,
                employee=employee,
                active_employees_only=True,
                now=now,
            )
            scored_pairs = [(plan, score_plan(pipeline, plan)) for plan in scoped_plans]
            persisted = self.repo.replace_risk_predictions(
                cycle_id=target_cycle.id,
                scored_items=scored_pairs,
                model_version=MODEL_VERSION,
            )

            items: list[RiskPredictionView] = []
            for row, (plan_input, scored) in zip(persisted, scored_pairs, strict=True):
                factors = [RiskFactorView.model_validate(f) for f in scored.top_factors]
                items.append(
                    RiskPredictionView(
                        id=row.id,
                        cycle_id=row.cycle_id,
                        work_plan_id=row.work_plan_id,
                        employee_id=row.employee_id,
                        employee_code=plan_input.employee_code,
                        employee_name=plan_input.employee_name,
                        department_name=plan_input.department_name,
                        risk_score=float(row.risk_score),
                        risk_level=cast(Literal["LOW", "MEDIUM", "HIGH"], row.risk_level),
                        top_factors=factors,
                        top_reasons_vi=scored.top_reasons_vi,
                        features=RiskFeatureValues.model_validate(scored.features),
                        model_version=row.model_version,
                        predicted_at=row.predicted_at,
                    )
                )

            items.sort(key=lambda entry: entry.risk_score, reverse=True)
            self.audit.record(
                self.session,
                context.user.id,
                "intelligence.risk_evaluated",
                "review_cycle",
                str(target_cycle.id),
                request_id,
                {
                    "cycle_id": str(target_cycle.id),
                    "model_version": MODEL_VERSION,
                    "scope": scope,
                    "count": len(items),
                },
            )
            return RiskOverviewResponse(
                cycle_id=target_cycle.id,
                cycle_name=target_cycle.name,
                model_version=MODEL_VERSION,
                scope_applied=scope,
                generated_at=now,
                items=items,
            )

    def get_ml_metrics(self, *, cycle_id: UUID | None) -> MlMetricsResponse:
        with self.session.begin():
            if cycle_id is not None and self.repo.resolve_cycle(cycle_id) is None:
                raise ApiError(404, "cycle_not_found", "Review cycle not found")
            samples = self.repo.load_plan_risk_inputs(cycle_id=cycle_id)
            _, metrics = train_and_evaluate(samples)
            return MlMetricsResponse(
                tp=metrics.tp,
                tn=metrics.tn,
                fp=metrics.fp,
                fn=metrics.fn,
                precision=metrics.precision,
                recall=metrics.recall,
                f1_score=metrics.f1_score,
                accuracy=metrics.accuracy,
                model_version=metrics.model_version,
                sample_count=metrics.sample_count,
                live_sample_count=metrics.live_sample_count,
                synthetic_sample_count=metrics.synthetic_sample_count,
            )

    def reindex_rag(
        self,
        *,
        context: AuthContext,
        body: RagReindexRequest,
        csrf: CsrfCheck,
        request_id: str,
    ) -> RagReindexResponse:
        if context.user.role not in {UserRole.HR, UserRole.MANAGER, UserRole.ADMIN}:
            raise ApiError(403, "forbidden", "Access is forbidden")

        embedding_mode = self.settings.effective_embedding_mode
        gemini_key = self.settings.gemini_api_key.get_secret_value()

        with self.session.begin():
            csrf(context.session)
            target_cycle = self.repo.resolve_cycle(body.cycle_id)
            if target_cycle is None:
                raise ApiError(404, "cycle_not_found", "Review cycle not found")

            try:
                stats = self.repo.reindex_cycle_chunks(
                    cycle_id=target_cycle.id,
                    embed_passage=lambda text: embed_text(
                        text,
                        mode=embedding_mode,
                        kind="passage",
                        gemini_api_key=gemini_key,
                    ),
                )
            except EmbeddingProviderError as exc:
                raise ApiError(503, "embedding_provider_unavailable", str(exc)) from exc

            self.audit.record(
                self.session,
                context.user.id,
                "intelligence.rag_reindexed",
                "review_cycle",
                str(target_cycle.id),
                request_id,
                {
                    "cycle_id": str(target_cycle.id),
                    "chunk_count": stats.chunks_indexed,
                    "embedding_mode": embedding_mode,
                    "status": "INDEXED",
                },
            )
            return RagReindexResponse(
                cycle_id=stats.cycle_id,
                chunks_indexed=stats.chunks_indexed,
                by_source_type=stats.by_source_type,
                feedback_summaries_included=stats.feedback_summaries_included,
                feedback_summaries_suppressed=stats.feedback_summaries_suppressed,
                embedding_mode=embedding_mode,
            )

    def query_rag(
        self,
        *,
        context: AuthContext,
        body: RagQueryRequest,
        csrf: CsrfCheck,
        request_id: str,
    ) -> RagQueryResponse:
        embedding_mode = self.settings.effective_embedding_mode
        ai_mode = self.settings.effective_ai_mode
        gemini_key = self.settings.gemini_api_key.get_secret_value()
        gemini_model = self.settings.gemini_model

        with self.session.begin():
            csrf(context.session)
            if body.cycle_id is not None and self.repo.resolve_cycle(body.cycle_id) is None:
                raise ApiError(404, "cycle_not_found", "Review cycle not found")

            try:
                query_vector = embed_text(
                    body.query,
                    mode=embedding_mode,
                    kind="query",
                    gemini_api_key=gemini_key,
                )
            except EmbeddingProviderError as exc:
                raise ApiError(503, "embedding_provider_unavailable", str(exc)) from exc

            employee = self.repo.get_employee_by_user_id(context.user.id)
            matches, scope = self.repo.search_knowledge_chunks(
                query_embedding=query_vector,
                user=context.user,
                employee=employee,
                cycle_id=body.cycle_id,
                limit=body.limit,
            )

            citations = [
                RagCitation(
                    source_type=cast(
                        Literal["work_plan", "work_submission", "checkin", "feedback_summary"],
                        chunk.source_type,
                    ),
                    source_id=chunk.source_id,
                    snippet=chunk.content_text[:280],
                    score=score,
                    link=_source_link(chunk.source_type, chunk.source_id),
                )
                for chunk, score in matches
            ]

            answer = synthesize_rag_answer(
                query=body.query,
                citations=[c.model_dump() for c in citations],
                ai_mode=ai_mode,
                gemini_api_key=gemini_key,
                gemini_model=gemini_model,
            )

            self.audit.record(
                self.session,
                context.user.id,
                "intelligence.rag_queried",
                "knowledge_chunk",
                str(body.cycle_id or "all"),
                request_id,
                {
                    "cycle_id": str(body.cycle_id) if body.cycle_id else None,
                    "scope": scope,
                    "chunk_count": len(citations),
                    "embedding_mode": embedding_mode,
                    "ai_mode": ai_mode,
                },
            )
            return RagQueryResponse(
                answer=answer,
                citations=citations,
                ai_mode=ai_mode,
                embedding_mode=embedding_mode,
                scope_applied=scope,
            )
