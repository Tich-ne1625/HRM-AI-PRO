// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { AIHub } from "../hub";

const mocks = vi.hoisted(() => ({
  role: "EMPLOYEE",
  myThreads: vi.fn(),
  contexts: vi.fn(),
  reports: vi.fn(),
  cycles: vi.fn(),
  risk: vi.fn(),
  mlMetrics: vi.fn(),
  events: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));
vi.mock("../../coaching/api", () => ({
  coachingApi: {
    myThreads: mocks.myThreads,
    contexts: mocks.contexts,
  },
}));
vi.mock("../../coaching/panel", () => ({
  CoachingPanel: ({ back }: { back: () => void }) => (
    <div data-testid="mock-coaching-panel">
      <button type="button" onClick={back}>
        Đóng panel
      </button>
    </div>
  ),
}));
vi.mock("../api", () => ({
  aiApi: {
    reports: mocks.reports,
    detail: vi.fn(),
  },
}));
vi.mock("../../cycles/api", () => ({
  reviewApi: {
    cycles: mocks.cycles,
  },
}));
vi.mock("../../intelligence/api", () => ({
  intelligenceApi: {
    risk: mocks.risk,
    mlMetrics: mocks.mlMetrics,
    reindexRag: vi.fn(),
    queryRag: vi.fn(),
  },
  ingestionApi: {
    events: mocks.events,
    simulateSync: vi.fn(),
    batchUpload: vi.fn(),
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
  window.history.replaceState(null, "", "/ai-reports");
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
  mocks.risk.mockResolvedValue({
    cycle_id: "c1",
    cycle_name: "Quý 4",
    model_version: "lr-v1",
    scope_applied: "SELF",
    generated_at: "2026-12-20T00:00:00Z",
    items: [],
  });
  mocks.mlMetrics.mockResolvedValue({
    tp: 5,
    tn: 8,
    fp: 1,
    fn: 1,
    precision: 0.833,
    recall: 0.833,
    f1_score: 0.833,
    accuracy: 0.867,
    model_version: "lr-v1",
    sample_count: 75,
    live_sample_count: 15,
    synthetic_sample_count: 60,
    split_ratio: "80/20 stratified",
  });
  mocks.events.mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 10,
    total_anomalies: 0,
    total_records_processed: 0,
  });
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

it("switches to RAG and Risk tabs, hiding Ingestion tab for EMPLOYEE", async () => {
  const user = userEvent.setup();
  mount();
  await screen.findByText("Tích hợp log");
  expect(screen.queryByTestId("ai-tab-ingestion")).toBeNull();

  await user.click(screen.getByTestId("ai-tab-rag"));
  await screen.findByTestId("rag-panel");

  await user.click(screen.getByTestId("ai-tab-risk"));
  await screen.findByTestId("risk-panel");
  await waitFor(() => expect(mocks.risk).toHaveBeenCalled());
});

it("shows Ingestion tab for HR and opens via ?tab=ingestion query param", async () => {
  mocks.role = "HR";
  window.history.replaceState(null, "", "/ai-reports?tab=ingestion");
  mount();
  await screen.findByTestId("ingestion-panel");
  await waitFor(() => expect(mocks.events).toHaveBeenCalled());
});

it("opens ?tab=risk via query param and opens coaching dialog from selected context", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/ai-reports?tab=risk");
  mount();
  await screen.findByTestId("risk-panel");

  await user.click(screen.getByTestId("ai-tab-coaching"));
  await user.click(await screen.findByRole("button", { name: "Mở Cố vấn AI" }));
  await screen.findByTestId("mock-coaching-panel");
  await user.click(screen.getByRole("button", { name: "Đóng panel" }));
  expect(screen.queryByTestId("mock-coaching-panel")).toBeNull();
});

it("blocks ADMIN from accessing AI Hub", () => {
  mocks.role = "ADMIN";
  mount();
  expect(screen.getByRole("alert").textContent).toContain("không có quyền");
  expect(mocks.contexts).not.toHaveBeenCalled();
});

it("handles context selection, reopening an existing thread, empty states, and gemini/off mode badges", async () => {
  const user = userEvent.setup();
  mocks.contexts.mockResolvedValueOnce({
    configured: true,
    ai_mode: "gemini",
    contexts: [
      {
        anchor_kind: "WORK",
        anchor_id: "w1",
        title: "Công việc · Tích hợp log",
        subtitle: "Bình · Đang vướng",
      },
      {
        anchor_kind: "PLAN",
        anchor_id: "p1",
        title: "Kế hoạch · Q4",
        subtitle: "An · Đúng tiến độ",
      },
    ],
  });
  mocks.myThreads.mockResolvedValueOnce({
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
    total: 25,
    page: 1,
    page_size: 20,
  });

  mount();
  await screen.findByText("Gemini API đang bật");
  await user.selectOptions(screen.getByLabelText("Ngữ cảnh phân tích"), "PLAN:p1");
  await user.click(screen.getByRole("button", { name: "Mở lại hội thoại →" }));
  await screen.findByTestId("mock-coaching-panel");
  await user.click(screen.getByRole("button", { name: "Đóng panel" }));

  mocks.contexts.mockResolvedValueOnce({
    configured: false,
    ai_mode: "off",
    contexts: [],
  });
  mocks.myThreads.mockResolvedValueOnce({
    items: [],
    total: 0,
    page: 2,
    page_size: 20,
  });
  await user.click(screen.getByRole("button", { name: "Trang sau" }));
  await screen.findByText(/Bạn chưa tạo phiên cố vấn nào/);
});
