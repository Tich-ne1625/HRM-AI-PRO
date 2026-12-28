import { apiFetch } from "../../lib/api-client";
import type { CurrentUser, UserRole } from "../auth/types";

export interface DemoAccountStatus {
  email: string;
  role: UserRole;
  display_name: string;
  summary: string;
}

export interface DemoStatus {
  demo_mode: boolean;
  ai_mode: "gemini" | "demo_mock" | "off";
  accounts: DemoAccountStatus[];
}

export const demoApi = {
  status: () => apiFetch<DemoStatus>("/api/v1/demo/status"),
  switchAccount: (email: string) =>
    apiFetch<CurrentUser>("/api/v1/demo/switch", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  advanceCycle: (cycleId: string, stage: "VERIFICATION_DUE" | "RESPONSE_DUE" | "RESET_SCHEDULE") =>
    apiFetch<{ cycle_id: string; stage: string }>(`/api/v1/demo/advance-cycle/${cycleId}`, {
      method: "POST",
      body: JSON.stringify({ stage }),
    }),
  reset: () => apiFetch<{ status: string }>("/api/v1/demo/reset", { method: "POST" }),
};
