import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiFetch } from "../../../lib/api-client";
import { collaborationApi, dateTime } from "../api";

vi.mock("../../../lib/api-client", () => ({ apiFetch: vi.fn() }));

const mockFetch = vi.mocked(apiFetch);

beforeEach(() => {
  mockFetch.mockReset();
  mockFetch.mockResolvedValue({});
});

describe("collaborationApi", () => {
  it("queries people, feed, post, conversations, messages, and formats dateTime", async () => {
    await collaborationApi.people("an", 2, "post1", true, "dept1");
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/v1/collaboration/people?search=an&page=2&post_id=post1&department_id=dept1&own_department=true",
    );

    await collaborationApi.feed(1, "ALL");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/posts?page=1&audience=ALL");

    await collaborationApi.post("post1", 2);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/posts/post1?page=2");

    await collaborationApi.publish({ id: "c1", title: "Hello", body: "World", mentions: [], department_id: null });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/posts", {
      method: "POST",
      body: JSON.stringify({ id: "c1", title: "Hello", body: "World", mentions: [], department_id: null }),
    });

    await collaborationApi.comment("post1", { id: "c2", body: "Nice", mentions: ["u2"] });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/posts/post1/comments", {
      method: "POST",
      body: JSON.stringify({ id: "c2", body: "Nice", mentions: ["u2"] }),
    });

    await collaborationApi.conversations(1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/conversations?page=1");

    await collaborationApi.messages("u2");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/chat/u2");

    await collaborationApi.messages("u2", "msg1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/chat/u2?before=msg1");

    await collaborationApi.message("msg1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/messages/msg1");

    await collaborationApi.send("u2", { id: "c3", body: "Hi", mentions: [] });
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/chat/u2", {
      method: "POST",
      body: JSON.stringify({ id: "c3", body: "Hi", mentions: [] }),
    });

    await collaborationApi.read("u2", "msg1");
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/collaboration/chat/u2/read", {
      method: "POST",
      body: JSON.stringify({ through_id: "msg1" }),
    });

    expect(dateTime("2026-12-01T08:30:00Z")).toBeTruthy();
  });
});
