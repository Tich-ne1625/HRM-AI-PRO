import { apiFetch } from "../../lib/api-client";

export type Score = { kpi_score: string; feedback_score: string; final_score: string; items?: {goal_id: string; normalized_score: string; weighted_score: string}[] };
export type Source = {measurement_id: string; revision_id: string; number: number; source_key: string; occurred_at: string; source_kind: string; milestone: number | null; payload: Record<string, string | null>};
export type Goal = {goal_id: string; name: string; unit: string; method: string; target: string; weight: string; actual: string | null; direction: string; sources: Source[]};
export type Excluded = {measurement_id: string; revision_id: string; source_key: string; status: string; suspended: boolean; retired: boolean; disposition: string | null};
export type Evidence = {algorithm: string; policy: {kpi_weight: string; feedback_weight: string; kpi_cap: string | null}; issues: {code: string; blocking: boolean}[]; feedback_count: number; open_optional_count?: number; outstanding_counts?: Record<string, number>; outstanding?: {id: string; kind: string; title: string; status: string; due_at: string; owner?: string}[]; progress?: {goals: Goal[]}; excluded_sources?: Excluded[]};
export type Publication = {id: string; number: number; body: string; outcome: "SCORED" | "INSUFFICIENT_DATA"; result: Score | null; content_hash: string; created_at: string; evidence: Evidence};
export type Case = {id: string; version: number; reason: string; status: string; input_due_at: string; verification_due_at: string};
export type Discussion = {id: string; publication_id: string; kind: string; body: string; author_id: string; reply_to_id: string | null; created_at: string; answered: boolean};
export type Settlement = {
  participant_id: string; plan_id: string; display_name: string; cycle_id: string; cycle_name: string; cycle_version: number; cycle_status: string;
  version: number; status: string; response_due_at: string | null; finalized_at: string | null; actions: string[]; pending_questions: number;
  can_publish: boolean;
  schedule: {timezone: string; input_cutoff_at: string; verification_due_at: string; response_due_at: string};
  preview: {hash: string; known_at: string; result: Score | null; evidence: Evidence} | null;
  publication: Publication | null; history: Omit<Publication, "evidence" | "content_hash">[];
  discussions: Discussion[]; discussion_count: number; page: number; cases: Case[];
  acknowledged: boolean; has_dissent: boolean; history_total: number;
  case_event_count: number; case_events: {id: string; case_id: string; kind: string; body: string; created_at: string}[];
};
export type Closure = {cycle_id: string; version: number; status: string; participant_count: number; scored: number; insufficient_data: number; issue_count: number; can_close: boolean};
export const settlementApi = {
  employee: (employee: string, cycle: string, page = 1) => apiFetch<Settlement>(`/api/v1/settlements/employees/${employee}?cycle_id=${encodeURIComponent(cycle)}&page=${page}`),
  closure: (cycle: string) => apiFetch<Closure>(`/api/v1/settlements/cycles/${cycle}`),
};
