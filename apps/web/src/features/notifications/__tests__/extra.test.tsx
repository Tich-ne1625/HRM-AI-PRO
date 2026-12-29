// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationCenter } from "../notification-center";

const mocks = vi.hoisted(() => ({
  list: vi.fn(),
  tasks: vi.fn(),
  read: vi.fn(),
  readAll: vi.fn(),
  push: vi.fn(),
  fetch: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }));
vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: "HR" } }),
}));
vi.mock("../../../lib/api-client", () => ({ apiFetch: mocks.fetch }));
vi.mock("../api", () => ({
  notificationApi: {
    list: mocks.list,
    tasks: mocks.tasks,
    read: mocks.read,
    readAll: mocks.readAll,
  },
}));

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <NotificationCenter />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
});

describe("NotificationCenter extra branches", () => {
  it("filters unread, paginates, opens tasks tab, and handles readAll errors", async () => {
    mocks.list.mockResolvedValue({
      items: [
        {
          id: "n1",
          title: "Thông báo 1",
          message: "Chi tiết",
          href: "/review-cycles",
          created_at: "2026-12-01T08:00:00Z",
          read_at: null,
        },
      ],
      total: 25,
      unread_count: 1,
      page: 1,
      page_size: 20,
    });
    mocks.tasks.mockResolvedValue({
      items: [
        {
          id: "t1",
          title: "Chốt hồ sơ Q4",
          detail: "2 hồ sơ chờ",
          href: "/review-cycles/c1",
          waiting: true,
        },
      ],
      truncated: true,
    });
    mocks.readAll.mockRejectedValue(new Error("fail"));
    const user = userEvent.setup();
    mount();

    await user.click(await screen.findByRole("button", { name: /Thông báo/ }));
    await user.click(screen.getByLabelText("Chỉ chưa đọc"));
    await waitFor(() => expect(mocks.list).toHaveBeenCalledWith(1, true));

    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    await waitFor(() => expect(mocks.list).toHaveBeenCalledWith(2, true));

    await user.click(screen.getByRole("button", { name: "Đọc tất cả" }));
    expect(await screen.findByRole("alert")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Việc cần làm" }));
    expect(await screen.findByText("Chốt hồ sơ Q4")).toBeTruthy();
    expect(screen.getByText(/Hiển thị tối đa 20 phiếu/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Chốt hồ sơ Q4/ }));
    expect(mocks.push).toHaveBeenCalledWith("/review-cycles/c1");
  });
});
