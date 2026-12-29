// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

class FakeEventSource {
  static instances: FakeEventSource[] = [];
  listeners = new Map<string, () => void>();
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  close = vi.fn();
  constructor(public url: string) {
    FakeEventSource.instances.push(this);
  }
  addEventListener(name: string, cb: () => void) {
    this.listeners.set(name, cb);
  }
}

beforeEach(() => {
  vi.resetAllMocks();
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("NotificationCenter SSE & error retries", () => {
  it("handles EventSource live status, change/error recovery, and inbox/tasks retry buttons", async () => {
    mocks.list
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue({ items: [], total: 0, unread_count: 105, page: 1, page_size: 20 });
    mocks.tasks
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue({ items: [], truncated: false });
    mocks.fetch.mockResolvedValue({});

    const cache = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(cache, "invalidateQueries");
    const user = userEvent.setup();

    render(
      <QueryClientProvider client={cache}>
        <NotificationCenter />
      </QueryClientProvider>,
    );

    const trigger = await screen.findByRole("button", { name: "Thông báo" });
    await user.click(trigger);

    expect(screen.getByRole("status").textContent).toContain("Đang kết nối lại");
    const es = FakeEventSource.instances[0]!;
    act(() => {
      es.onopen?.();
    });
    expect(screen.getByRole("status").textContent).toContain("Đang cập nhật trực tiếp");

    act(() => {
      es.listeners.get("change")?.();
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["notifications"] });

    await user.click(await screen.findByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Chưa có thông báo mới")).toBeTruthy();
    expect(trigger.textContent).toContain("99+");

    await user.click(screen.getByRole("button", { name: "Việc cần làm" }));
    expect(await screen.findByText(/Không tải được công việc/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Không còn việc đang chờ trong phạm vi của bạn")).toBeTruthy();

    act(() => {
      es.onerror?.();
    });
    expect(es.close).toHaveBeenCalled();
  });
});
