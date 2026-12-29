// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InternalFeed } from "../feed";

const mocks = vi.hoisted(() => ({
  query: "",
  feed: vi.fn(),
  post: vi.fn(),
  publish: vi.fn(),
  comment: vi.fn(),
  people: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mocks.query),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: "HR" } }),
}));

vi.mock("../api", async (original) => {
  const actual = await original<typeof import("../api")>();
  return { ...actual, collaborationApi: mocks };
});

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <InternalFeed />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.query = "";
  mocks.people.mockResolvedValue({ items: [], has_more: false });
});

describe("InternalFeed extra coverage", () => {
  it("switches feed audiences, paginates, handles empty and error states, and comments", async () => {
    mocks.feed
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValueOnce({
        items: [
          {
            id: "p1",
            title: "Thông báo chung",
            body: "Nội dung bài 1",
            author: { id: "u1", name: "Minh Anh", role: "HR", department: null, department_id: null },
            mentions: [],
            department_id: null,
            department: null,
            created_at: "2026-12-01T08:00:00Z",
          },
        ],
        has_more: true,
        department_id: null,
        can_publish_company: true,
        departments: [{ id: "d1", name: "Kỹ thuật" }],
      })
      .mockResolvedValue({
        items: [],
        has_more: false,
        department_id: null,
        can_publish_company: true,
        departments: [{ id: "d1", name: "Kỹ thuật" }],
      });
    mocks.post.mockResolvedValue({
      post: {
        id: "p1",
        title: "Thông báo chung",
        body: "Nội dung bài 1",
        author: { id: "u1", name: "Minh Anh", role: "HR", department: null, department_id: null },
        mentions: [],
        department_id: null,
        department: null,
        created_at: "2026-12-01T08:00:00Z",
      },
      comments: [],
      has_more: true,
    });
    mocks.comment.mockRejectedValue(new Error("denied"));

    const user = userEvent.setup();
    mount();

    expect(await screen.findByText(/Không tải được bảng tin/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Thông báo chung")).toBeTruthy();

    // Open post detail and test failed comment retention + comment pagination
    await user.click(screen.getByRole("button", { name: "Xem bài viết và trao đổi" }));
    await screen.findByText(/Chưa có trao đổi/);
    await user.click(screen.getByRole("button", { name: "Trao đổi cũ hơn" }));
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith("p1", 2));
    await user.type(screen.getByLabelText("Phản hồi bài viết"), "Bình luận giữ lại");
    await user.click(screen.getByRole("button", { name: "Gửi trao đổi" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Đóng Bài viết và trao đổi/ }));

    // Paginate feed and switch audience to empty state
    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    expect(await screen.findByText("Chưa có bài viết trong mục này")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Toàn công ty" }));
    await waitFor(() => expect(mocks.feed).toHaveBeenLastCalledWith(1, "company"));
  });
});
