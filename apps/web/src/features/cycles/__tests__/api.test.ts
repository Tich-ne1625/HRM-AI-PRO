import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { reviewApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("reviewApi", () => {
  it("lists and fetches cycles with filtered query params", async () => {
    await reviewApi.cycles({ status: "ACTIVE", page: 2, q: "" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles?status=ACTIVE&page=2");

    await reviewApi.cycle("c-1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c-1");
  });

  it("creates, updates, activates cycles and manages participants", async () => {
    await reviewApi.saveCycle(null, { name: "Q4", start_date: "2026-10-01", end_date: "2026-12-31" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles", {
      method: "POST",
      body: JSON.stringify({ name: "Q4", start_date: "2026-10-01", end_date: "2026-12-31" }),
    });

    await reviewApi.saveCycle("c-1", { name: "Q4 v2", start_date: "2026-10-01", end_date: "2026-12-31", expected_version: 1 });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c-1", {
      method: "PATCH",
      body: JSON.stringify({ name: "Q4 v2", start_date: "2026-10-01", end_date: "2026-12-31", expected_version: 1 }),
    });

    await reviewApi.participants("c-1", { page: 1 });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c-1/participants?page=1");

    await reviewApi.enroll("c-1", 1, ["e-1"]);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c-1/participants", {
      method: "POST",
      body: JSON.stringify({ expected_version: 1, employee_ids: ["e-1"] }),
    });

    await reviewApi.remove("c-1", "p-1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c-1/participants/p-1", {
      method: "DELETE",
      body: JSON.stringify({ expected_version: 2 }),
    });

    await reviewApi.activate("c-1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c-1/activate", {
      method: "POST",
      body: JSON.stringify({ expected_version: 2 }),
    });
  });

  it("manages KPI definitions, employee allocations, actuals, and scoring defaults", async () => {
    await reviewApi.definitions({ is_active: true });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/kpis?is_active=true");

    await reviewApi.saveDefinition(null, { code: "K1", name: "KPI 1" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/kpis", {
      method: "POST",
      body: JSON.stringify({ code: "K1", name: "KPI 1" }),
    });

    await reviewApi.saveDefinition("k-1", { name: "KPI 1B", expected_version: 1 });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/kpis/k-1", {
      method: "PATCH",
      body: JSON.stringify({ name: "KPI 1B", expected_version: 1 }),
    });

    await reviewApi.options("e-1", "c-1", { page: 1 });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e-1/kpi-options?cycle_id=c-1&page=1");

    await reviewApi.allocation("e-1", "c-1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e-1/kpis?cycle_id=c-1");

    await reviewApi.replace("e-1", "c-1", 3, [{ definition_id: "k-1", target: "100", weight: "100" }]);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employees/e-1/kpis?cycle_id=c-1", {
      method: "PUT",
      body: JSON.stringify({
        expected_evidence_version: 3,
        items: [{ definition_id: "k-1", target: "100", weight: "100" }],
      }),
    });

    await reviewApi.actual("ek-1", 3, "80");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/employee-kpis/ek-1", {
      method: "PATCH",
      body: JSON.stringify({ expected_evidence_version: 3, actual: "80" }),
    });

    await reviewApi.defaults();
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/settings/scoring");

    const policy = { schema_version: 1 as const, kpi_weight: "70", feedback_weight: "30", kpi_cap: "120" };
    await reviewApi.saveDefaults(4, policy);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/settings/scoring", {
      method: "PATCH",
      body: JSON.stringify({ expected_version: 4, policy }),
    });
  });
});
