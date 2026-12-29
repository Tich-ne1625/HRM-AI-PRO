import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { performanceApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("performanceApi", () => {
  it("calls all performance report, calculation, finalization, revision, and close endpoints", async () => {
    await performanceApi.report("e1", "c1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/performance/e1?cycle_id=c1");

    await performanceApi.calculate("e1", "c1", 3);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/performance/e1/calculate", {
      method: "POST",
      body: JSON.stringify({ cycle_id: "c1", expected_evidence_version: 3 }),
    });

    await performanceApi.context("r1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/reviews/r1/finalization-context");

    await performanceApi.finalize("r1", {
      review_id: "r1",
      evidence_version: 3,
      calculation_version: 2,
      readiness: { ready: true, issue_count: 0, issues: [] },
      open_optional_count: 1,
    });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/reviews/r1/finalize", {
      method: "POST",
      body: JSON.stringify({
        expected_evidence_version: 3,
        expected_calculation_version: 2,
        acknowledge_open_optional_count: 1,
      }),
    });

    await performanceApi.revisions("r1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/reviews/r1/revisions?page=2");

    await performanceApi.revision("r1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/reviews/r1/revisions/2");

    await performanceApi.close("c1", 4);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/review-cycles/c1/close", {
      method: "POST",
      body: JSON.stringify({ expected_version: 4 }),
    });
  });
});
