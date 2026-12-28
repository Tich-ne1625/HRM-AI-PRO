import { apiFetch } from "../../lib/api-client";
import type { Page } from "../organization/api";
import type { Plan } from "../work-management/api";

export type Anchor = {kind: "PLAN" | "WORK" | "CHECKIN" | "CYCLE"; id: string};
export type Output = {
  answer: string; observations: {text: string; source_ids: string[]}[];
  hypotheses: string[]; clarifying_questions: string[];
  suggestions: {kind: string; text: string}[]; limitations: string[];
};
export type Turn = {id: string; number: number; question: string; status: string; error_code: string | null;
  freshness: "CURRENT" | "STALE" | "RESTRICTED"; as_of: string; omitted: number; output: Output | null};
export type Thread = {id: string; version: number; audience: string; created_at: string};
export type Detail = Thread & {configured: boolean; can_handoff: boolean; turns: Page<Turn>;
  facts: {cycle_status: string; selection_bounded: boolean}};
export type Source = {alias: string; kind: string; version: string; data: Record<string, unknown>; href: string | null};
export type HandoffKind = "CREATE_WORK" | "PREPARE_CHECKIN" | "SHARE_EXCERPT";
export type Preview = {id: string; kind: HandoffKind; content_hash: string; expires_at: string;
  preview: {body: string; excerpt: string; result_status?: string; shared?: boolean; recipient_ids: string[]; work?: Record<string, unknown>} | null;
  result: {kind: string; id: string; status?: string} | null};
export type Destinations = {items: {id: string; title: string; version: number; preparation_version: number; shared: boolean}[];
  page: number; has_more: boolean; plan: Plan};
export type CoachingContextOption = {
  anchor_kind: "PLAN" | "WORK" | "CHECKIN" | "CYCLE";
  anchor_id: string;
  title: string;
  subtitle: string;
};

export type CoachingThreadSummary = Thread & {
  anchor_kind: "PLAN" | "WORK" | "CHECKIN" | "CYCLE";
  anchor_id: string;
  cycle_name: string;
  title: string;
  turn_count: number;
  latest_question: string | null;
};

const base = "/api/v1/coaching";
const params = (a: Anchor) => new URLSearchParams({anchor_kind: a.kind, anchor_id: a.id});
export const coachingApi = {
  availability: (a: Anchor) => apiFetch<{configured: boolean; ai_mode?: string; anchor_version: number; title: string; audience: string}>(`${base}/availability?${params(a)}`),
  myThreads: (page: number) => apiFetch<Page<CoachingThreadSummary>>(`${base}/my-threads?page=${page}`),
  contexts: () => apiFetch<{configured: boolean; ai_mode: string; contexts: CoachingContextOption[]}>(`${base}/contexts`),
  threads: (a: Anchor, page: number) => apiFetch<Page<Thread>>(`${base}/threads?${params(a)}&page=${page}`),
  detail: (id: string, page: number) => apiFetch<Detail>(`${base}/threads/${id}?page=${page}`),
  sources: (id: string, page: number) => apiFetch<Turn & {sources: Page<Source>}>(`${base}/turns/${id}/sources?page=${page}`),
  destinations: (id: string, kind: HandoffKind, page: number) => apiFetch<Destinations>(`${base}/threads/${id}/destinations?kind=${kind}&page=${page}`),
  write: <T>(path: string, body: unknown) => apiFetch<T>(`${base}/${path}`, {method: "POST", body: JSON.stringify(body)}),
};
