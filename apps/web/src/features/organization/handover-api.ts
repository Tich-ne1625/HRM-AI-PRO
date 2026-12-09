import { apiFetch } from "../../lib/api-client";
import type { Page } from "./api";

export type HandoverSummary = {
  employee_id: string; employee_name: string; old_manager: string; new_manager: string;
  reason: string; counts: Record<string, number>;
  cycles: {id: string; name: string; status: string}[];
};
export type HandoverImpact = HandoverSummary & {preview_hash: string; blockers: {code: string; cycle?: string}[]};
export type HandoverReceipt = HandoverSummary & {id: string; effective_at: string};
export type HandoverDraft = {new_manager_id: string; expected_updated_at: string; reason: string};
export const handoverApi = {
  options: (id: string, page: number, q: string) => apiFetch<Page<{id: string; display_name: string; employee_code: string}>>(`/api/v1/employees/${id}/manager-handover-options?page=${page}&q=${encodeURIComponent(q)}`),
  preview: (id: string, body: HandoverDraft) => apiFetch<HandoverImpact>(`/api/v1/employees/${id}/manager-handovers/preview`, {method: "POST", body: JSON.stringify(body)}),
  confirm: (id: string, body: HandoverDraft & {preview_hash: string; client_request_id: string}) => apiFetch<HandoverReceipt>(`/api/v1/employees/${id}/manager-handovers`, {method: "POST", body: JSON.stringify(body)}),
  history: (id: string, page: number) => apiFetch<Page<HandoverReceipt>>(`/api/v1/employees/${id}/manager-handovers?page=${page}`),
  receipt: (id: string) => apiFetch<HandoverReceipt>(`/api/v1/employees/manager-handovers/${id}`),
};
