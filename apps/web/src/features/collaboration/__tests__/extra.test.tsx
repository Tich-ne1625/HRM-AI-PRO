// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ChatWidget } from "../chat-widget";

const mocks = vi.hoisted(() => ({
  query: "",
  conversations: vi.fn(),
  people: vi.fn(),
  messages: vi.fn(),
  message: vi.fn(),
  send: vi.fn(),
  read: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mocks.query),
}));
vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "me", role: "EMPLOYEE" } }),
}));
vi.mock("../api", async (original) => {
  const actual = await original<typeof import("../api")>();
  return {
    ...actual,
    collaborationApi: {
      ...actual.collaborationApi,
      conversations: mocks.conversations,
      people: mocks.people,
      messages: mocks.messages,
      message: mocks.message,
      send: mocks.send,
      read: mocks.read,
    },
  };
});

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <ChatWidget />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.query = "";
});

describe("ChatWidget extra branches", () => {
  it("opens people directory, searches colleagues, paginates messages, and handles errors", async () => {
    mocks.conversations.mockResolvedValue({ items: [], has_more: false, unread_count: 0 });
    mocks.people.mockResolvedValue({
      items: [{ id: "p2", name: "Nguyễn Bình", role: "EMPLOYEE", department: "Kỹ thuật", department_id: "d1" }],
      has_more: false,
    });
    mocks.messages
      .mockResolvedValue({
        items: [
          { id: "m1", sender_id: "p2", recipient_id: "me", body: "Tin cũ", created_at: "2026-12-01T07:00:00Z", read_at: null },
        ],
        has_more: false,
      })
      .mockResolvedValueOnce({
        items: [
          { id: "m2", sender_id: "me", recipient_id: "p2", body: "Tin mới", created_at: "2026-12-01T08:00:00Z", read_at: "2026-12-01T08:01:00Z" },
        ],
        has_more: true,
      });
    mocks.read.mockResolvedValue({});

    const user = userEvent.setup();
    mount();

    await user.click(await screen.findByRole("button", { name: "Mở chat nội bộ" }));
    await user.click(await screen.findByRole("button", { name: "Tìm đồng nghiệp để bắt đầu" }));
    await user.type(screen.getByLabelText("Tên hoặc email"), "Bình");
    await waitFor(() => expect(mocks.people).toHaveBeenCalled());

    await user.click(await screen.findByRole("button", { name: /Nguyễn Bình/ }));
    expect(await screen.findByText("Tin mới")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Xem tin cũ hơn" }));
    expect(await screen.findByText("Tin cũ")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Về tin mới hơn" }));
    await user.click(screen.getByRole("button", { name: "@ Nhắc" }));
    expect((screen.getByLabelText("Tin nhắn") as HTMLTextAreaElement).value).toContain("@Nguyễn Bình");

    await user.click(screen.getByRole("button", { name: "Danh sách trò chuyện" }));
    await user.click(screen.getByRole("button", { name: "Thu gọn chat" }));
    expect(screen.getByRole("button", { name: "Mở chat nội bộ" })).toBeTruthy();
  });

  it("handles unread badge 99+, Escape close, send error, and retry buttons", async () => {
    mocks.conversations
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue({
        items: [
          {
            peer: { id: "p2", name: "Nguyễn Bình", role: "EMPLOYEE", department: "Kỹ thuật", department_id: "d1" },
            latest: { id: "m0", sender_id: "p2", recipient_id: "me", body: "Chào", created_at: "2026-12-01T07:00:00Z", read_at: null },
          },
        ],
        has_more: false,
        unread_count: 120,
      });
    mocks.messages.mockResolvedValue({ items: [], has_more: false });
    mocks.send.mockRejectedValueOnce(new Error("fail"));

    const user = userEvent.setup();
    mount();

    await user.click(await screen.findByRole("button", { name: "Mở chat nội bộ" }));
    expect(await screen.findByText(/Chưa tải được chat/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Nguyễn Bình")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: /Nguyễn Bình/ }));
    await user.type(screen.getByLabelText("Tin nhắn"), "Thử gửi");
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    expect(await screen.findByText(/Chưa gửi được/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Làm mới trao đổi" }));
    await user.keyboard("{Escape}");
    expect(await screen.findByRole("button", { name: /Mở chat nội bộ, 120 tin chưa đọc/ })).toBeTruthy();
    expect(screen.getByText("99+")).toBeTruthy();
  });

  it("opens deep-linked message and handles message fetch error", async () => {
    mocks.query = "message=msg-err";
    mocks.conversations.mockResolvedValue({ items: [], has_more: false, unread_count: 2 });
    mocks.message.mockRejectedValue(new Error("forbidden"));
    const user = userEvent.setup();
    mount();

    expect(await screen.findByRole("alert")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Về danh sách" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
