import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { settlementApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("settlementApi", () => {
  it("fetches employee settlement and cycle closure status", async () => {
    await settlementApi.employee("e1", "c1", 2);
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/settlements/employees/e1?cycle_id=c1&page=2",
    );

    await settlementApi.closure("c1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/settlements/cycles/c1");
  });
});
