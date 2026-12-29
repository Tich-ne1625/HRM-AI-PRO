import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { progressApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("progressApi", () => {
  it("fetches goal metrics with and without date window", async () => {
    await progressApi.metrics("p1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/progress/plans/p1/goals");

    await progressApi.metrics("p1", "2026-10-01", "2026-10-31");
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/progress/plans/p1/goals?from_date=2026-10-01&to_date=2026-10-31",
    );
  });

  it("fetches measurements, checkins, snapshots, coordination, and posts commands", async () => {
    await progressApi.measurements("g1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/progress/goals/g1/measurements?page=2");

    await progressApi.measurement("m1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/progress/measurements/m1?page=1");

    await progressApi.measurement("m1", 2, 3);
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/progress/measurements/m1?page=2&revision_number=3",
    );

    await progressApi.checkins("p1", 1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/checkins?plan_id=p1&page=1");

    await progressApi.checkin("c1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/checkins/c1?page=2");

    await progressApi.snapshot("s1", 3);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/progress/snapshots/s1?page=3");

    await progressApi.snapshots("p1", 1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/progress/plans/p1/snapshots?page=1");

    await progressApi.coordination("p1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/progress/plans/p1/coordination");

    await progressApi.write("checkins/c1/actions", { action: "open" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/checkins/c1/actions", {
      method: "POST",
      body: JSON.stringify({ action: "open" }),
    });
  });
});
