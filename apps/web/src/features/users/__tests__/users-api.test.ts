import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { authApi } from "../../auth/api";
import { coachingApi } from "../../coaching/api";
import { usersApi } from "../users-api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("usersApi", () => {
  it("lists, creates, and updates user accounts", async () => {
    await usersApi.list(2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/users?page=2&page_size=20");

    await usersApi.create({ email: "a@b.com", password: "pw", role: "EMPLOYEE" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/users", {
      method: "POST",
      body: JSON.stringify({ email: "a@b.com", password: "pw", role: "EMPLOYEE" }),
    });

    await usersApi.update("u1", { role: "HR", is_active: false });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/users/u1", {
      method: "PATCH",
      body: JSON.stringify({ role: "HR", is_active: false }),
    });
  });
});

describe("authApi", () => {
  it("calls me, login, logout, and changePassword", async () => {
    await authApi.me();
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/auth/me");

    await authApi.login({ email: "a@b.com", password: "pw" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email: "a@b.com", password: "pw" }),
    });

    await authApi.logout();
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/auth/logout", { method: "POST" });

    await authApi.changePassword({ old_password: "old", new_password: "new" });
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/auth/change-password",
      { method: "POST", body: JSON.stringify({ old_password: "old", new_password: "new" }) },
      { skipRefresh: true },
    );
  });
});

describe("coachingApi", () => {
  it("calls all coaching endpoints", async () => {
    const anchor = { kind: "PLAN" as const, id: "p1" };
    await coachingApi.availability(anchor);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/availability?anchor_kind=PLAN&anchor_id=p1");

    await coachingApi.myThreads(2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/my-threads?page=2");

    await coachingApi.contexts();
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/contexts");

    await coachingApi.threads(anchor, 1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/threads?anchor_kind=PLAN&anchor_id=p1&page=1");

    await coachingApi.detail("t1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/threads/t1?page=2");

    await coachingApi.sources("turn1", 1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/turns/turn1/sources?page=1");

    await coachingApi.destinations("t1", "PREPARE_CHECKIN", 1);
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/coaching/threads/t1/destinations?kind=PREPARE_CHECKIN&page=1",
    );

    await coachingApi.write("threads", { question: "Help" });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/coaching/threads", {
      method: "POST",
      body: JSON.stringify({ question: "Help" }),
    });
  });
});
