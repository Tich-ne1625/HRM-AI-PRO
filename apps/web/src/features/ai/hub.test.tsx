// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { AIHub } from "./hub";

const mocks = vi.hoisted(() => ({
  role: "EMPLOYEE",
  myThreads: vi.fn(),
  contexts: vi.fn(),
  reports: vi.fn(),
  cycles: vi.fn(),
}));

vi.mock("../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));
vi.mock("../coaching/api", () => ({
  coachingApi: {
    myThreads: mocks.myThreads,
    contexts: mocks.contexts,
  },
}));
vi.mock("./api", () => ({
  aiApi: {
    reports: mocks.reports,
    detail: vi.fn(),
  },
}));
vi.mock("../cycles/api", () => ({
  reviewApi: {
    cycles: mocks.cycles,
  },
}));

function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <AIHub />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "EMPLOYEE";
  mocks.contexts.mockResolvedValue({
    configured: true,
    ai_mode: "demo_mock",
    contexts: [
      {
        anchor_kind: "WORK",
        anchor_id: "w1",
        title: "Công việc · Tích hợp log",
        subtitle: "Bình · Đang vướng",
      },
    ],
  });
  mocks.myThreads.mockResolvedValue({
    items: [
      {
        id: "t1",
        version: 2,
        audience: "EMPLOYEE_PRIVATE",
        created_at: "2026-12-10T08:00:00Z",
        anchor_kind: "WORK",
        anchor_id: "w1",
        cycle_name: "Quý 4",
        title: "Tích hợp log",
        turn_count: 1,
        latest_question: "Tôi nên làm gì?",
      },
    ],
    total: 1,
    page: 1,
    page_size: 20,
  });
  mocks.cycles.mockResolvedValue({ items: [], total: 0 });
  mocks.reports.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
});

it("displays coaching contexts, active AI mode pill, and existing threads", async () => {
  mount();
  await screen.findByText("Demo AI có căn cứ (Offline)");
  expect(screen.getByText("Tích hợp log")).toBeTruthy();
  expect(screen.getByText(/Tôi nên làm gì\?/)).toBeTruthy();
});

it("switches cleanly between Coaching tab and Saved Advisory tab", async () => {
  const user = userEvent.setup();
  mount();
  await screen.findByText("Tích hợp log");
  await user.click(screen.getByRole("tab", { name: "Báo cáo tư vấn tổng kết đã lưu" }));
  await waitFor(() => expect(mocks.reports).toHaveBeenCalled());
  await screen.findByRole("heading", { name: "Chưa có tư vấn đã lưu" });
});

it("blocks ADMIN from accessing AI Hub", () => {
  mocks.role = "ADMIN";
  mount();
  expect(screen.getByRole("alert").textContent).toContain("không có quyền");
  expect(mocks.contexts).not.toHaveBeenCalled();
});
