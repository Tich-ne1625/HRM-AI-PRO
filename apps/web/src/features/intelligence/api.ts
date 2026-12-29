import { apiFetch } from "../../lib/api-client";

export type RiskLevel = "LOW" | "MEDIUM" | "HIGH";
export type ScopeApplied = "SELF" | "TEAM" | "ALL";
export type RagSourceType = "work_plan" | "work_submission" | "checkin" | "feedback_summary";
export type IngestionSourceType = "github_webhook" | "csv_batch" | "demo_sim";
export type IngestionStatus = "PROCESSED" | "PARTIAL" | "REJECTED";

export interface RiskFeatureValues {
  progress_ratio: number;
  time_elapsed_ratio: number;
  pace_gap: number;
  velocity_slope: number;
  overdue_actions_count: number;
  deadline_extension_count: number;
}

export interface RiskFactorView {
  feature: string;
  label_vi: string;
  value: number;
  contribution: number;
  direction: "INCREASES_RISK" | "DECREASES_RISK";
  reason_vi: string;
}

export interface RiskPredictionView {
  id: string;
  cycle_id: string;
  work_plan_id: string;
  employee_id: string;
  employee_code: string;
  employee_name: string;
  department_name: string | null;
  risk_score: number;
  risk_level: RiskLevel;
  top_factors: RiskFactorView[];
  top_reasons_vi: string[];
  features: RiskFeatureValues;
  model_version: string;
  predicted_at: string;
}

export interface RiskOverviewResponse {
  cycle_id: string | null;
  cycle_name: string | null;
  model_version: string;
  scope_applied: ScopeApplied;
  generated_at: string;
  items: RiskPredictionView[];
}

export interface MlMetricsResponse {
  tp: number;
  tn: number;
  fp: number;
  fn: number;
  precision: number;
  recall: number;
  f1_score: number;
  accuracy: number;
  model_version: string;
  sample_count: number;
  live_sample_count: number;
  synthetic_sample_count: number;
  split_ratio: string;
}

export interface RagReindexRequest {
  cycle_id?: string | null;
}

export interface RagReindexResponse {
  cycle_id: string;
  chunks_indexed: number;
  by_source_type: Record<string, number>;
  feedback_summaries_included: number;
  feedback_summaries_suppressed: number;
  embedding_mode: string;
}

export interface RagQueryRequest {
  query: string;
  cycle_id?: string | null;
  limit?: number;
}

export interface RagCitation {
  source_type: RagSourceType;
  source_id: string;
  snippet: string;
  score: number;
  link: string;
}

export interface RagQueryResponse {
  answer: string;
  citations: RagCitation[];
  ai_mode: string;
  embedding_mode: string;
  scope_applied: ScopeApplied;
}

export interface AnomalyItem {
  row_index: number;
  employee_code: string;
  kpi_code: string;
  period_date: string;
  value: number;
  z_score: number;
  mean: number;
  std: number;
  reason: string;
}

export interface BatchRejectedRow {
  row_index: number;
  employee_code: string | null;
  kpi_code: string | null;
  reason: string;
}

export interface IngestionResultResponse {
  event_id: string;
  source_type: IngestionSourceType;
  idempotency_key: string;
  status: IngestionStatus;
  duplicate: boolean;
  records_received: number;
  records_processed: number;
  duplicates_skipped: number;
  anomalies_detected: number;
  anomalies: AnomalyItem[];
  rejected_rows: BatchRejectedRow[];
  error_summary: string | null;
  created_at: string;
}

export interface SimulateSyncRequest {
  idempotency_key?: string | null;
  include_anomaly?: boolean;
}

export interface IngestionEventItem {
  id: string;
  source_type: IngestionSourceType;
  idempotency_key: string;
  actor_user_id: string | null;
  payload_hash: string;
  records_processed: number;
  anomalies_detected: number;
  status: IngestionStatus;
  error_summary: string | null;
  created_at: string;
}

export interface IngestionEventListResponse {
  items: IngestionEventItem[];
  total: number;
  page: number;
  page_size: number;
  total_anomalies: number;
  total_records_processed: number;
}

function cycleSuffix(cycleId?: string | null): string {
  return cycleId ? `?cycle_id=${encodeURIComponent(cycleId)}` : "";
}

export const intelligenceApi = {
  risk: (cycleId?: string | null) =>
    apiFetch<RiskOverviewResponse>(`/api/v1/intelligence/risk${cycleSuffix(cycleId)}`),
  mlMetrics: (cycleId?: string | null) =>
    apiFetch<MlMetricsResponse>(`/api/v1/intelligence/ml/metrics${cycleSuffix(cycleId)}`),
  reindexRag: (body: RagReindexRequest = {}) =>
    apiFetch<RagReindexResponse>("/api/v1/intelligence/rag/reindex", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  queryRag: (body: RagQueryRequest) =>
    apiFetch<RagQueryResponse>("/api/v1/intelligence/rag/query", {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

export const ingestionApi = {
  events: (page = 1, pageSize = 10) =>
    apiFetch<IngestionEventListResponse>(
      `/api/v1/ingestion/events?page=${encodeURIComponent(String(page))}&page_size=${encodeURIComponent(String(pageSize))}`,
    ),
  simulateSync: (body: SimulateSyncRequest = { include_anomaly: true }) =>
    apiFetch<IngestionResultResponse>("/api/v1/ingestion/simulate-sync", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  batchUpload: (file: File, idempotencyKey?: string) => {
    const form = new FormData();
    form.append("file", file, file.name);
    if (idempotencyKey && idempotencyKey.trim()) {
      form.append("idempotency_key", idempotencyKey.trim());
    }
    return apiFetch<IngestionResultResponse>("/api/v1/ingestion/batch-upload", {
      method: "POST",
      body: form,
    });
  },
};
