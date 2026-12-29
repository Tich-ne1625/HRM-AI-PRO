// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RagPanel, resolveCitationHref } from "../rag-panel";

const mocks = vi.hoisted(() => ({
  user: { id: "u1", role: "HR" } as { id: string; role: string } | null,
  reindexRag: vi.fn(),
  queryRag: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: mocks.user }),
}));

vi.mock("../api", () => ({
  intelligenceApi: {
    reindexRag: mocks.reindexRag,
    queryRag: mocks.queryRag,
  },
}));

function mount(cycleId?: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <RagPanel cycleId={cycleId} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.user = { id: "u1", role: "HR" };
  mocks.reindexRag.mockResolvedValue({
    cycle_id: "c1",
    chunks_indexed: 24,
    by_source_type: { work_plan: 8, checkin: 10, work_submission: 6 },
    feedback_summaries_included: 2,
    feedback_summaries_suppressed: 1,
    embedding_mode: "test_hash",
  });
  mocks.queryRag.mockResolvedValue({
    answer: "Dựa trên check-in gần nhất, công việc tích hợp log đang bị vướng ở bước cấu hình.",
    citations: [
      {
        source_type: "work_plan",
        source_id: "wp1",
        snippet: "Kế hoạch KPI Q4: Hoàn thiện module đồng bộ dữ liệu.",
        score: 0.91,
        link: "/work-management?planId=wp1",
      },
      {
        source_type: "checkin",
        source_id: "ck1",
        snippet: "Check-in tuần 4: Đang chờ phê duyệt quyền API.",
        score: 0.85,
        link: "/progress?checkinId=ck1",
      },
    ],
    ai_mode: "demo_mock",
    embedding_mode: "test_hash",
    scope_applied: "ALL",
  });
});

describe("RagPanel", () => {
  it("shows RBAC scope badge, allows HR/Manager reindex, and displays grounded answer + clickable citations", async () => {
    const user = userEvent.setup();
    mount("c1");

    expect(screen.getByTestId("rag-scope-badge").textContent).toContain("ALL");
    await user.click(screen.getByTestId("rag-reindex-btn"));
    await waitFor(() => expect(mocks.reindexRag).toHaveBeenCalledWith({ cycle_id: "c1" }));
    await screen.findByTestId("rag-reindex-status");
    expect(screen.getByTestId("rag-reindex-status").textContent).toContain("24 đoạn tri thức");

    await user.click(
      screen.getByRole("button", { name: /Những công việc nào đang bị vướng/ }),
    );
    await user.click(screen.getByTestId("rag-submit-btn"));
    await waitFor(() =>
      expect(mocks.queryRag).toHaveBeenCalledWith({
        query: "Những công việc nào đang bị vướng hoặc có nguy cơ chậm tiến độ?",
        cycle_id: "c1",
        limit: 5,
      }),
    );

    await screen.findByTestId("rag-answer-card");
    expect(screen.getByTestId("rag-answer-text").textContent).toContain("tích hợp log");
    const links = screen.getAllByTestId("rag-citation-link");
    expect(links).toHaveLength(2);
    expect(links[0]!.getAttribute("href")).toBe("/work-management?planId=wp1");
    expect(links[1]!.getAttribute("href")).toBe("/work-management?tab=checkins&checkinId=ck1");
  });

  it("hides Reindex button for EMPLOYEE and scopes badge to SELF", async () => {
    mocks.user = { id: "u2", role: "EMPLOYEE" };
    mocks.queryRag.mockResolvedValueOnce({
      answer: "Không có dữ liệu ngoài phạm vi cá nhân.",
      citations: [],
      ai_mode: "demo_mock",
      embedding_mode: "test_hash",
      scope_applied: "SELF",
    });

    const user = userEvent.setup();
    mount();
    expect(screen.getByTestId("rag-scope-badge").textContent).toContain("SELF");
    expect(screen.queryByTestId("rag-reindex-btn")).toBeNull();

    await user.type(screen.getByLabelText(/Câu hỏi phân tích dữ liệu/), "Tiến độ của tôi?");
    await user.click(screen.getByTestId("rag-submit-btn"));
    await screen.findByText(/Không tìm thấy trích dẫn phù hợp/);
  });

  it("handles reindex and query errors gracefully", async () => {
    mocks.reindexRag.mockRejectedValueOnce(new Error("boom"));
    mocks.queryRag.mockRejectedValueOnce(new Error("boom"));
    const user = userEvent.setup();
    mount();

    await user.click(screen.getByTestId("rag-reindex-btn"));
    await screen.findByText(/Không đồng bộ được chỉ mục RAG/);

    await user.type(screen.getByLabelText(/Câu hỏi phân tích dữ liệu/), "Kiểm tra lỗi");
    await user.click(screen.getByTestId("rag-submit-btn"));
    await screen.findByText(/Không thể truy vấn RAG/);
  });

  it("normalizes citation hrefs safely", () => {
    expect(
      resolveCitationHref({
        source_type: "checkin",
        source_id: "1",
        snippet: "s",
        score: 0.9,
        link: "/progress",
      }),
    ).toBe("/work-management");
    expect(
      resolveCitationHref({
        source_type: "work_plan",
        source_id: "1",
        snippet: "s",
        score: 0.9,
        link: "https://evil.example",
      }),
    ).toBe("/work-management");
  });

  it("returns null when unauthenticated", () => {
    mocks.user = null;
    const { container } = mount();
    expect(container.firstChild).toBeNull();
  });
});
