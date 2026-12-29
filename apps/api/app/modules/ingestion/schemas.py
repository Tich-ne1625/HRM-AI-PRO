from __future__ import annotations

import math
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BatchRowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_code: str = Field(min_length=2, max_length=32)
    kpi_code: str = Field(min_length=2, max_length=32)
    period_date: date
    value: float = Field(ge=0)
    source_key: str | None = Field(default=None, max_length=120)
    note: str = Field(default="", max_length=500)

    @field_validator("employee_code", "kpi_code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned:
            raise ValueError("Code must not be blank")
        return cleaned

    @field_validator("value")
    @classmethod
    def ensure_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Value must be finite")
        return value


class BatchUploadJsonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str | None = Field(default=None, max_length=120)
    content_base64: str | None = None
    csv_text: str | None = None
    rows: list[BatchRowInput] | None = None
    idempotency_key: str | None = Field(default=None, max_length=160)


class AnomalyItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_index: int
    employee_code: str
    kpi_code: str
    period_date: date
    value: float
    z_score: float
    mean: float
    std: float
    reason: str


class BatchRejectedRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_index: int
    employee_code: str | None = None
    kpi_code: str | None = None
    reason: str


class IngestionResultResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    source_type: Literal["github_webhook", "csv_batch", "demo_sim"]
    idempotency_key: str
    status: Literal["PROCESSED", "PARTIAL", "REJECTED"]
    duplicate: bool = False
    records_received: int = 0
    records_processed: int
    duplicates_skipped: int = 0
    anomalies_detected: int
    anomalies: list[AnomalyItem] = Field(default_factory=list)
    rejected_rows: list[BatchRejectedRow] = Field(default_factory=list)
    error_summary: str | None = None
    created_at: datetime


class SimulateSyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str | None = Field(default=None, max_length=160)
    include_anomaly: bool = True


class IngestionEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    source_type: Literal["github_webhook", "csv_batch", "demo_sim"]
    idempotency_key: str
    actor_user_id: UUID | None
    payload_hash: str
    records_processed: int
    anomalies_detected: int
    status: Literal["PROCESSED", "PARTIAL", "REJECTED"]
    error_summary: str | None
    created_at: datetime


class IngestionEventListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[IngestionEventItem]
    total: int
    page: int
    page_size: int
    total_anomalies: int
    total_records_processed: int
