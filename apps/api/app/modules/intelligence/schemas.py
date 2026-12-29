from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RiskFeatureValues(BaseModel):
    progress_ratio: float
    time_elapsed_ratio: float
    pace_gap: float
    velocity_slope: float
    overdue_actions_count: int
    deadline_extension_count: int


class RiskFactorView(BaseModel):
    feature: str
    label_vi: str
    value: float
    contribution: float
    direction: Literal["INCREASES_RISK", "DECREASES_RISK"]
    reason_vi: str


class RiskPredictionView(BaseModel):
    id: UUID
    cycle_id: UUID
    work_plan_id: UUID
    employee_id: UUID
    employee_code: str
    employee_name: str
    department_name: str | None = None
    risk_score: float = Field(ge=0.0, le=1.0)
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    top_factors: list[RiskFactorView]
    top_reasons_vi: list[str]
    features: RiskFeatureValues
    model_version: str
    predicted_at: datetime


class RiskOverviewResponse(BaseModel):
    cycle_id: UUID | None = None
    cycle_name: str | None = None
    model_version: str
    scope_applied: Literal["SELF", "TEAM", "ALL"]
    generated_at: datetime
    items: list[RiskPredictionView]


class MlMetricsResponse(BaseModel):
    tp: int = Field(ge=0)
    tn: int = Field(ge=0)
    fp: int = Field(ge=0)
    fn: int = Field(ge=0)
    precision: float = Field(ge=0.0, le=1.0)
    recall: float = Field(ge=0.0, le=1.0)
    f1_score: float = Field(ge=0.0, le=1.0)
    accuracy: float = Field(ge=0.0, le=1.0)
    model_version: str
    sample_count: int = Field(ge=0)
    live_sample_count: int = Field(ge=0)
    synthetic_sample_count: int = Field(ge=0)
    split_ratio: str = "80/20 stratified"


class RagReindexRequest(BaseModel):
    cycle_id: UUID | None = None


class RagReindexResponse(BaseModel):
    cycle_id: UUID
    chunks_indexed: int = Field(ge=0)
    by_source_type: dict[str, int]
    feedback_summaries_included: int = Field(ge=0)
    feedback_summaries_suppressed: int = Field(ge=0)
    embedding_mode: str


class RagQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    cycle_id: UUID | None = None
    limit: int = Field(default=5, ge=1, le=5)


class RagCitation(BaseModel):
    source_type: Literal["work_plan", "work_submission", "checkin", "feedback_summary"]
    source_id: UUID
    snippet: str
    score: float = Field(ge=0.0, le=1.0)
    link: str


class RagQueryResponse(BaseModel):
    answer: str
    citations: list[RagCitation]
    ai_mode: str
    embedding_mode: str
    scope_applied: Literal["SELF", "TEAM", "ALL"]
