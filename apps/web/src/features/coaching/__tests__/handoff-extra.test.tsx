// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Detail, Turn } from "../api";
import { HandoffForm } from "../handoff";

const mocks = vi.hoisted(() => ({
  destinations: vi.fn(),
  write: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-mgr", role: "MANAGER" } }),
}));

vi.mock("../api", () => ({
  coachingApi: { destinations: mocks.destinations, write: mocks.write },
}));

const thread: Detail = {
  id: "t1",
  version: 2,
  audience: "MANAGER",
  created_at: "2026-11-20T08:00:00Z",
  configured: true,
  can_handoff: true,
  facts: { cycle_status: "ACTIVE", selection_bounded: true },
  turns: { items: [], total: 0, page: 1, page_size: 20 },
};

const turn: Turn = {
  id: "turn-1",
  number: 1,
  question: "Gợi ý?",
  status: "SUCCEEDED",
  error_code: null,
  freshness: "CURRENT",
  as_of: "2026-11-20T08:00:00Z",
  omitted: 0,
  output: {
    answer: "Kiểm tra lại tiêu chí QA",
    observations: [{ text: "Chậm tiến độ", source_ids: ["S1"] }],
    hypotheses: [],
    clarifying_questions: [],
    suggestions: [{ kind: "CHECKIN", text: "Họp 1-1 tuần này" }],
    limitations: [],
  },
};

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <HandoffForm thread={thread} turn={turn} dirty={vi.fn()} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
});

describe("HandoffForm extra coverage", () => {
  it("supports PREPARE_CHECKIN handoff with pagination, edit, retry, and completion", async () => {
    mocks.destinations.mockImplementation(async (_id: string, kind: string, page: number) => {
      if (kind === "CREATE_WORK") {
        return {
          items: [],
          page: 1,
          has_more: false,
          plan: { version: 3, start_date: "2026-10-01", end_date: "2026-12-31", goals: [] },
        };
      }
      if (page === 1) {
        return {
          items: [{ id: "chk-1", title: "Check-in tuần 4", version: 2, preparation_version: 1, shared: false }],
          page: 1,
          has_more: true,
          plan: { version: 3, start_date: "2026-10-01", end_date: "2026-12-31", goals: [] },
        };
      }
      return {
        items: [{ id: "chk-2", title: "Check-in tuần 5", version: 2, preparation_version: 1, shared: true }],
        page: 2,
        has_more: false,
        plan: { version: 3, start_date: "2026-10-01", end_date: "2026-12-31", goals: [] },
      };
    });
    mocks.write
      .mockResolvedValueOnce({
        id: "h-prev",
        kind: "PREPARE_CHECKIN",
        content_hash: "hc1",
        expires_at: "2026-12-01T00:00:00Z",
        preview: { body: "Kiểm tra lại tiêu chí QA", excerpt: "QA", recipient_ids: [] },
        result: null,
      })
      .mockRejectedValueOnce(new Error("net"))
      .mockResolvedValueOnce({
        id: "h-prev",
        kind: "PREPARE_CHECKIN",
        content_hash: "hc1",
        expires_at: "2026-12-01T00:00:00Z",
        preview: null,
        result: { kind: "PREPARE_CHECKIN", id: "chk-1" },
      });

    const user = userEvent.setup();
    mount();

    await user.selectOptions(screen.getByLabelText("Hình thức"), "PREPARE_CHECKIN");
    expect(await screen.findByText("Check-in tuần 4")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    expect(await screen.findByText(/Check-in tuần 5 · bản chuẩn bị đã chia sẻ/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Trang trước" }));
    await screen.findByText("Check-in tuần 4");

    await user.click(screen.getByLabelText("Kiểm tra lại tiêu chí QA"));
    await user.selectOptions(screen.getByLabelText("Buổi check-in cùng kế hoạch"), "chk-1");
    await user.type(screen.getByLabelText("Ý kiến bổ sung của bạn"), "Ghi chú riêng");
    await user.click(screen.getByRole("button", { name: "Xem trước nội dung và người nhận" }));

    expect(await screen.findByText("Nội dung sẽ được lưu")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Xác nhận lưu nội dung này" }));
    expect(await screen.findByRole("alert")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Thử lại cùng yêu cầu" }));
    expect(await screen.findByText(/Đã lưu chuẩn bị riêng tư cho check-in/)).toBeTruthy();
  });
});
