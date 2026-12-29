from __future__ import annotations

import hashlib
import threading
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal, cast
from uuid import UUID

from sklearn.pipeline import Pipeline  # type: ignore[import-untyped]
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.domain_writes import CsrfCheck
from app.core.errors import ApiError
from app.core.policies import AuthContext
from app.modules.audit.service import AuditWriter
from app.modules.intelligence.engine import (
    MODEL_VERSION,
    EmbeddingProviderError,
    MlEvaluationMetrics,
    PlanRiskInput,
    embed_text,
    score_plan,
    synthesize_rag_answer,
    train_and_evaluate,
)
from app.modules.intelligence.models import KpiRiskPrediction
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

_RISK_PREDICTION_TTL_SECONDS = 60
_ML_CACHE_TTL_SECONDS = 60.0
_ML_CACHE_MAX_ENTRIES = 16
_QUERY_EMBED_CACHE_TTL_SECONDS = 300.0
_QUERY_EMBED_CACHE_MAX_ENTRIES = 128

_DEFAULT_EMBED_TEXT = embed_text
_ML_CACHE_LOCK = threading.Lock()
_ML_MODEL_CACHE: dict[tuple[UUID | None, str], tuple[float, Pipeline, MlEvaluationMetrics]] = {}
_CYCLE_LOCKS_GUARD = threading.Lock()
_CYCLE_COMPUTE_LOCKS: dict[UUID, threading.Lock] = {}
_QUERY_EMBED_LOCK = threading.Lock()
_QUERY_EMBED_CACHE: dict[tuple[str, str], tuple[float, list[float]]] = {}


def invalidate_ml_cache() -> None:
    """Clear in-memory ML model/metrics and query embedding caches."""
    with _ML_CACHE_LOCK:
        _ML_MODEL_CACHE.clear()
    with _QUERY_EMBED_LOCK:
        _QUERY_EMBED_CACHE.clear()


def _get_cycle_lock(cycle_id: UUID) -> threading.Lock:
    with _CYCLE_LOCKS_GUARD:
        lock = _CYCLE_COMPUTE_LOCKS.get(cycle_id)
        if lock is None:
            lock = threading.Lock()
            _CYCLE_COMPUTE_LOCKS[cycle_id] = lock
        return lock


def _samples_signature(samples: Sequence[PlanRiskInput]) -> str:
    hasher = hashlib.sha256()
    hasher.update(MODEL_VERSION.encode())
    for s in samples:
        hasher.update(
            f"|{s.work_plan_id}:{s.progress_ratio}:{s.time_elapsed_ratio}:"
            f"{s.pace_gap}:{s.velocity_slope}:{s.overdue_actions_count}:"
            f"{s.deadline_extension_count}:{s.is_at_risk_label}".encode()
        )
    return hasher.hexdigest()


def _get_or_train_model(
    *,
    samples: Sequence[PlanRiskInput],
    cycle_id: UUID | None,
    force_retrain: bool = False,
) -> tuple[Pipeline, MlEvaluationMetrics]:
    key = (cycle_id, _samples_signature(samples))
    now_mono = time.monotonic()
    if not force_retrain:
        with _ML_CACHE_LOCK:
            cached = _ML_MODEL_CACHE.get(key)
            if cached is not None and (now_mono - cached[0]) < _ML_CACHE_TTL_SECONDS:
                return cached[1], cached[2]

    pipeline, metrics = train_and_evaluate(samples)
    with _ML_CACHE_LOCK:
        now_mono = time.monotonic()
        expired = [
            k
            for k, (ts, _, _) in _ML_MODEL_CACHE.items()
            if (now_mono - ts) >= _ML_CACHE_TTL_SECONDS
        ]
        for k in expired:
            _ML_MODEL_CACHE.pop(k, None)
        if len(_ML_MODEL_CACHE) >= _ML_CACHE_MAX_ENTRIES:
            oldest_key = min(_ML_MODEL_CACHE, key=lambda k: _ML_MODEL_CACHE[k][0])
            _ML_MODEL_CACHE.pop(oldest_key, None)
        _ML_MODEL_CACHE[key] = (now_mono, pipeline, metrics)
    return pipeline, metrics


def _features_from_plan_input(plan_input: PlanRiskInput) -> RiskFeatureValues:
    return RiskFeatureValues(
        progress_ratio=round(plan_input.progress_ratio, 4),
        time_elapsed_ratio=round(plan_input.time_elapsed_ratio, 4),
        pace_gap=round(plan_input.pace_gap, 4),
        velocity_slope=round(plan_input.velocity_slope, 4),
        overdue_actions_count=int(plan_input.overdue_actions_count),
        deadline_extension_count=int(plan_input.deadline_extension_count),
    )


def _views_from_persisted(
    scoped_plans: Sequence[PlanRiskInput],
    persisted_by_plan: dict[UUID, KpiRiskPrediction],
) -> list[RiskPredictionView]:
    items: list[RiskPredictionView] = []
    for plan_input in scoped_plans:
        row = persisted_by_plan[UUID(plan_input.work_plan_id)]
        factors = [RiskFactorView.model_validate(f) for f in row.top_factors_json]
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
                top_reasons_vi=[f.reason_vi for f in factors],
                features=_features_from_plan_input(plan_input),
                model_version=row.model_version,
                predicted_at=row.predicted_at,
            )
        )
    return items


def _build_risk_response(
    *,
    cycle_id: UUID | None,
    cycle_name: str | None,
    scope: Literal["SELF", "TEAM", "ALL"],
    generated_at: datetime,
    items: list[RiskPredictionView],
) -> RiskOverviewResponse:
    items.sort(key=lambda entry: entry.risk_score, reverse=True)
    return RiskOverviewResponse(
        cycle_id=cycle_id,
        cycle_name=cycle_name,
        model_version=MODEL_VERSION,
        scope_applied=scope,
        generated_at=generated_at,
        items=items,
    )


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

    def _load_scoped_or_cached_risk(
        self,
        *,
        context: AuthContext,
        cycle_id: UUID,
        cycle_name: str,
        scope: Literal["SELF", "TEAM", "ALL"],
        now: datetime,
        refresh: bool,
    ) -> tuple[list[PlanRiskInput], RiskOverviewResponse | None]:
        employee = self.repo.get_employee_by_user_id(context.user.id)
        scoped_plans = self.repo.load_plan_risk_inputs(
            cycle_id=cycle_id,
            user=context.user,
            employee=employee,
            active_employees_only=True,
            now=now,
        )
        if not scoped_plans:
            return [], _build_risk_response(
                cycle_id=cycle_id,
                cycle_name=cycle_name,
                scope=scope,
                generated_at=now,
                items=[],
            )
        if not refresh:
            persisted_by_plan = self.repo.load_fresh_risk_predictions(
                cycle_id=cycle_id,
                work_plan_ids=[UUID(plan.work_plan_id) for plan in scoped_plans],
                model_version=MODEL_VERSION,
                now=now,
                ttl_seconds=_RISK_PREDICTION_TTL_SECONDS,
            )
            if persisted_by_plan is not None:
                return scoped_plans, _build_risk_response(
                    cycle_id=cycle_id,
                    cycle_name=cycle_name,
                    scope=scope,
                    generated_at=now,
                    items=_views_from_persisted(scoped_plans, persisted_by_plan),
                )
        return scoped_plans, None

    def get_risk_overview(
        self,
        *,
        context: AuthContext,
        cycle_id: UUID | None,
        request_id: str,
        refresh: bool = False,
    ) -> RiskOverviewResponse:
        scope = _scope_for_role(context.user.role)
        now = datetime.now(UTC)

        with self.session.begin():
            target_cycle = self.repo.resolve_cycle(cycle_id)
            if cycle_id is not None and target_cycle is None:
                raise ApiError(404, "cycle_not_found", "Review cycle not found")
            if target_cycle is None:
                return _build_risk_response(
                    cycle_id=None,
                    cycle_name=None,
                    scope=scope,
                    generated_at=now,
                    items=[],
                )
            target_cycle_id = target_cycle.id
            target_cycle_name = target_cycle.name
            _, cached_response = self._load_scoped_or_cached_risk(
                context=context,
                cycle_id=target_cycle_id,
                cycle_name=target_cycle_name,
                scope=scope,
                now=now,
                refresh=refresh,
            )
            if cached_response is not None:
                return cached_response

        with _get_cycle_lock(target_cycle_id), self.session.begin():
            now = datetime.now(UTC)
            scoped_plans, cached_response = self._load_scoped_or_cached_risk(
                context=context,
                cycle_id=target_cycle_id,
                cycle_name=target_cycle_name,
                scope=scope,
                now=now,
                refresh=refresh,
            )
            if cached_response is not None:
                return cached_response

            all_training_samples = self.repo.load_plan_risk_inputs()
            pipeline, _ = _get_or_train_model(
                samples=all_training_samples,
                cycle_id=None,
                force_retrain=refresh,
            )
            scored_pairs = [(plan, score_plan(pipeline, plan)) for plan in scoped_plans]
            persisted = self.repo.replace_risk_predictions(
                cycle_id=target_cycle_id,
                scored_items=scored_pairs,
                model_version=MODEL_VERSION,
                predicted_at=now,
            )
            items = _views_from_persisted(
                scoped_plans,
                {row.work_plan_id: row for row in persisted},
            )
            self.audit.record(
                self.session,
                context.user.id,
                "intelligence.risk_evaluated",
                "review_cycle",
                str(target_cycle_id),
                request_id,
                {
                    "cycle_id": str(target_cycle_id),
                    "model_version": MODEL_VERSION,
                    "scope": scope,
                    "count": len(items),
                },
            )
            return _build_risk_response(
                cycle_id=target_cycle_id,
                cycle_name=target_cycle_name,
                scope=scope,
                generated_at=now,
                items=items,
            )

    def get_ml_metrics(self, *, cycle_id: UUID | None) -> MlMetricsResponse:
        with self.session.begin():
            if cycle_id is not None and self.repo.resolve_cycle(cycle_id) is None:
                raise ApiError(404, "cycle_not_found", "Review cycle not found")
            samples = self.repo.load_plan_risk_inputs(cycle_id=cycle_id)
            _, metrics = _get_or_train_model(samples=samples, cycle_id=cycle_id)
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

            invalidate_ml_cache()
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

    def _embed_query(self, query: str, *, mode: str, gemini_key: str) -> list[float]:
        if mode != "local_fastembed" or embed_text is not _DEFAULT_EMBED_TEXT:
            return embed_text(query, mode=mode, kind="query", gemini_api_key=gemini_key)
        cache_key = (mode, query)
        now_mono = time.monotonic()
        with _QUERY_EMBED_LOCK:
            cached = _QUERY_EMBED_CACHE.get(cache_key)
            if cached is not None and (now_mono - cached[0]) < _QUERY_EMBED_CACHE_TTL_SECONDS:
                return list(cached[1])
        vec = embed_text(query, mode=mode, kind="query", gemini_api_key=gemini_key)
        with _QUERY_EMBED_LOCK:
            now_mono = time.monotonic()
            if len(_QUERY_EMBED_CACHE) >= _QUERY_EMBED_CACHE_MAX_ENTRIES:
                oldest_key = min(_QUERY_EMBED_CACHE, key=lambda k: _QUERY_EMBED_CACHE[k][0])
                _QUERY_EMBED_CACHE.pop(oldest_key, None)
            _QUERY_EMBED_CACHE[cache_key] = (now_mono, list(vec))
        return vec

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
                query_vector = self._embed_query(
                    body.query,
                    mode=embedding_mode,
                    gemini_key=gemini_key,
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
