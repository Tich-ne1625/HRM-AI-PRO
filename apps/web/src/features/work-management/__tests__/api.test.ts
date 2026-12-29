import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { workApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("workApi", () => {
  it("queries participants, definitions, plans, items, deadlines, history, revisions, and amendments", async () => {
    await workApi.goalAmendments("p1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/plans/p1/goal-amendments?page=2");

    await workApi.participants(1, "c1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/participants?page=1&cycle_id=c1");

    await workApi.definitions(2, "KPI");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/definitions?page=2&q=KPI");

    await workApi.plan("p1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/plans/p1");

    await workApi.items(1, "TODO", "", "p1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/items?page=1&status=TODO&plan_id=p1");

    await workApi.item("w1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/items/w1?page=2");

    await workApi.deadlines("w1", 3);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/items/w1/deadline-requests?page=3");

    await workApi.history("p1", 1, "w1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/plans/p1/history?page=1&work_id=w1");

    await workApi.revisions("p1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/work-management/plans/p1/revisions?page=2");
  });
});
