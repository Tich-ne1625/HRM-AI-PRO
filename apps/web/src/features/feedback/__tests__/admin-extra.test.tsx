// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FeedbackAdministration } from "../administration";
import { FeedbackDetail } from "../detail";

const mocks = vi.hoisted(() => ({
  role: "HR",
  context: vi.fn(),
  administration: vi.fn(),
  detail: vi.fn(),
  submit: vi.fn(),
  cycles: vi.fn(),
  participants: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-hr", role: mocks.role } }),
}));

vi.mock("../api", () => ({
  feedbackApi: {
    context: mocks.context,
    administration: mocks.administration,
    detail: mocks.detail,
    submit: mocks.submit,
  },
}));

vi.mock("../../cycles/api", () => ({
  reviewApi: {
    cycles: mocks.cycles,
    participants: mocks.participants,
  },
}));

function mount(participantId?: string, cycleId?: string) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <FeedbackAdministration participantId={participantId} cycleId={cycleId} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "HR";
  mocks.cycles.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.participants.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
});

describe("FeedbackAdministration extra coverage", () => {
  it("denies non-HR and renders root step-1 workspace when participantId is absent", async () => {
    mocks.role = "EMPLOYEE";
    mount();
    expect(screen.getByRole("alert").textContent).toContain("Chỉ HR được quản trị phân công");

    mocks.role = "HR";
    mocks.administration.mockRejectedValueOnce(new Error("fail"));
    mount();
    expect(await screen.findByText(/Chọn kỳ và người được đánh giá/)).toBeTruthy();
    expect(await screen.findByRole("alert")).toBeTruthy();
  });

  it("shows closed/finalized notice and context error retry", async () => {
    mocks.context
      .mockRejectedValueOnce(new Error("ctx err"))
      .mockResolvedValue({
        participant_id: "p1",
        cycle_id: "c1",
        employee_id: "e1",
        employee_code: "EMP01",
        display_name: "Nguyễn An",
        evidence_version: 2,
        cycle_status: "CLOSED",
        finalized: true,
        coverage: {
          ready: false,
          missing_relationships: ["SELF"],
          pending_required: 1,
          blocked_required: 1,
          pending_assignment_ids: [],
          blocked_assignment_ids: [],
        },
      });
    mocks.administration.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });

    mount("p1", "c1");
    expect(await screen.findByRole("alert")).toBeTruthy();

    mount("p2", "c1");
    expect(await screen.findByText(/Hồ sơ đã chốt hoặc kỳ đã đóng/)).toBeTruthy();
    expect(screen.getAllByText(/Chưa có phân công/).length).toBeGreaterThan(0);
  });
});

describe("FeedbackDetail extra coverage", () => {
  it("handles detail load error retry, other-reviewer notice, expired deadline, and reload failure", async () => {
    const cache = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    const user = userEvent.setup();

    mocks.detail
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValueOnce({
        id: "a1",
        participant_id: "p1",
        cycle_id: "c1",
        cycle_name: "Q4",
        cycle_status: "ACTIVE",
        start_date: "2026-10-01",
        end_date: "2026-12-31",
        employee_id: "e1",
        employee_code: "EMP01",
        display_name: "An",
        relationship: "PEER",
        required: false,
        status: "OPEN",
        due_at: null,
        version: 1,
        evidence_version: 1,
        finalized: false,
        submission: null,
        reviewer_id: "other-user",
      });

    render(<QueryClientProvider client={cache}><FeedbackDetail id="a1" /></QueryClientProvider>);
    expect(await screen.findByRole("alert")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Tải phiên bản mới, giữ nội dung" }));
    expect(await screen.findByText("Phân công của người khác")).toBeTruthy();

    // Expired due_at and reload error on submit failure
    mocks.detail
      .mockResolvedValueOnce({
        id: "a2",
        participant_id: "p1",
        cycle_id: "c1",
        cycle_name: "Q4",
        cycle_status: "ACTIVE",
        start_date: "2026-10-01",
        end_date: "2026-12-31",
        employee_id: "e1",
        employee_code: "EMP02",
        display_name: "Bình",
        relationship: "PEER",
        required: false,
        status: "OPEN",
        due_at: "2020-01-01T00:00:00Z",
        version: 1,
        evidence_version: 1,
        finalized: false,
        submission: null,
      })
      .mockResolvedValueOnce({
        id: "a3",
        participant_id: "p1",
        cycle_id: "c1",
        cycle_name: "Q4",
        cycle_status: "ACTIVE",
        start_date: "2026-10-01",
        end_date: "2026-12-31",
        employee_id: "e1",
        employee_code: "EMP03",
        display_name: "Chi",
        relationship: "PEER",
        required: false,
        status: "OPEN",
        due_at: "2099-01-01T00:00:00Z",
        version: 1,
        evidence_version: 1,
        finalized: false,
        submission: null,
      })
      .mockRejectedValueOnce(new Error("reload fail"));
    mocks.submit.mockRejectedValueOnce(new Error("submit fail"));

    render(<QueryClientProvider client={cache}><FeedbackDetail id="a2" /></QueryClientProvider>);
    expect(await screen.findByText(/Đã quá hạn/)).toBeTruthy();

    cleanup();
    const view3 = render(<QueryClientProvider client={cache}><FeedbackDetail id="a3" /></QueryClientProvider>);
    await within(view3.container).findByText("EMP03 · Chi");
    await user.selectOptions(within(view3.container).getByLabelText("Mức đánh giá"), "4");
    await user.type(within(view3.container).getByLabelText("Nhận xét"), "Tốt");
    await user.click(within(view3.container).getByRole("button", { name: "Kiểm tra và gửi" }));
    await user.click(within(view3.container).getByRole("button", { name: "Quay lại chỉnh sửa" }));
    await user.click(within(view3.container).getByRole("button", { name: "Kiểm tra và gửi" }));
    await user.click(within(view3.container).getByRole("button", { name: "Xác nhận gửi một lần" }));
    await waitFor(() => expect(mocks.submit).toHaveBeenCalled());
    await user.click(await within(view3.container).findByRole("button", { name: "Tải phiên bản mới, giữ nội dung" }));
    await waitFor(() => expect(within(view3.container).getAllByRole("alert").length).toBeGreaterThan(0));
  });
});
