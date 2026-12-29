import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { notificationApi } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("notificationApi", () => {
  it("calls list, tasks, read, and readAll endpoints", async () => {
    await notificationApi.list(2, true);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/notifications?page=2&unread=true");

    await notificationApi.tasks();
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/notifications/tasks");

    await notificationApi.read("n1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/notifications/n1/read", { method: "POST" });

    await notificationApi.readAll();
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/notifications/read-all", { method: "POST" });
  });
});
