// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import type { Plan, Work } from "../api";
import { WorkError, WorkWorkspace } from "../workspace";

const mocks = vi.hoisted(() => ({
  role: "MANAGER",
  query: "",
  replace: vi.fn(),
  participants: vi.fn(),
  definitions: vi.fn(),
  plan: vi.fn(),
  items: vi.fn(),
  item: vi.fn(),
  deadlines: vi.fn(),
  history: vi.fn(),
  revisions: vi.fn(),
  goalAmendments: vi.fn(),
  write: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(mocks.query),
  useRouter: () => ({ replace: mocks.replace }),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));

vi.mock("../../coaching/entry", () => ({
  CoachingHost: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  CoachingButton: () => null,
}));

vi.mock("../../progress/workspace", () => ({
  ProgressWorkspace: ({ mode }: { mode: string }) => <div>ProgressWorkspace:{mode}</div>,
  HRProgress: ({ plan }: { plan: string }) => <div>HRProgress:{plan}</div>,
}));

vi.mock("../api", async (original) => {
  const actual = await original<typeof import("../api")>();
  return { ...actual, workApi: mocks };
});

const basePlan: Plan = {
  id: "plan-1",
  participant_id: "part-1",
  version: 2,
  revision: 1,
  status: "APPROVED",
  acknowledged_revision: 1,
  objective: "Mục tiêu Q4",
  employee_name: "An",
  cycle_id: "c1",
  cycle_name: "Q4",
  cycle_status: "ACTIVE",
  start_date: "2026-10-01",
  end_date: "2026-12-31",
  actions: ["comment"],
  can_create_work: true,
  is_manager: true,
  needs_hr: false,
  schedule: {},
  goals: [
    {
      id: "g1",
      definition_id: "d1",
      baseline: "0",
      target: "100",
      weight: "100",
      method: "RATIO",
      source: "Jira",
      acceptance: "OK",
      numerator: "Đúng hạn",
      denominator: "Tổng",
      milestones: [{ title: "M1", weight: "100" }],
      definition: { code: "SLA", name: "Đúng hạn", direction: "HIGHER_IS_BETTER", unit: "%" },
    },
  ],
};

const baseWork: Work = {
  id: "w-1",
  plan_id: "plan-1",
  version: 2,
  title: "Báo cáo tuần",
  acceptance: "Đủ số liệu",
  priority: "HIGH",
  source_key: "RPT-1",
  due_at: "2026-12-15T08:00:00Z",
  status: "IN_PROGRESS",
  goal_id: "g1",
  blocked: false,
  blocked_reason: "",
  employee_name: "An",
  cycle_name: "Q4",
  actions: ["submit", "comment"],
  needs_hr: false,
  next_actor: "Nhân viên",
  submissions: [
    {
      id: "s1",
      number: 1,
      body: "Bản nộp 1",
      url: "https://example.com/sub1",
      created_at: "2026-12-01T08:00:00Z",
    },
  ],
  submission_total: 1,
};

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <WorkWorkspace />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "MANAGER";
  mocks.query = "";
  mocks.participants.mockResolvedValue({
    items: [
      {
        participant_id: "part-1",
        employee_name: "An",
        cycle_id: "c1",
        cycle_name: "Q4",
        cycle_status: "ACTIVE",
        plan_id: "plan-1",
        plan_status: "APPROVED",
        acknowledged: true,
        can_draft: false,
        needs_hr: true,
      },
      {
        participant_id: "part-2",
        employee_name: "Bình",
        cycle_id: "c1",
        cycle_name: "Q4",
        cycle_status: "DRAFT",
        plan_id: null,
        plan_status: null,
        acknowledged: false,
        can_draft: true,
        needs_hr: false,
      },
    ],
    total: 2,
    page: 1,
    page_size: 20,
  });
  mocks.definitions.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.plan.mockResolvedValue(basePlan);
  mocks.items.mockResolvedValue({ items: [baseWork], total: 1, page: 1, page_size: 20 });
  mocks.item.mockResolvedValue(baseWork);
  mocks.deadlines.mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 20,
    original_due_at: "2026-12-15T08:00:00Z",
    effective_due_at: "2026-12-15T08:00:00Z",
    version: 2,
    can_request: false,
    actionable: false,
  });
  mocks.history.mockResolvedValue({
    items: [
      {
        id: "ev1",
        kind: "comment",
        body: "Đã trao đổi",
        actor: "An",
        revision: 1,
        created_at: "2026-12-01T08:00:00Z",
      },
    ],
    total: 1,
    page: 1,
    page_size: 20,
  });
  mocks.revisions.mockResolvedValue({
    items: [
      {
        number: 1,
        objective: "Mục tiêu Q4",
        created_at: "2026-10-01T00:00:00Z",
        goals: basePlan.goals.map(({ id: _id, ...rest }) => rest),
      },
    ],
    total: 1,
    page: 1,
    page_size: 20,
  });
  mocks.goalAmendments.mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 20,
    version: 2,
    measurement_version: 1,
    can_propose: false,
    actionable: false,
  });
  mocks.write.mockResolvedValue({ version: 3 });
});

describe("WorkWorkspace extended coverage", () => {
  it("denies ADMIN and allows switching between plans, measurements, and checkins views", async () => {
    mocks.role = "ADMIN";
    mount();
    expect(screen.getByRole("alert").textContent).toContain("Bạn không có quyền truy cập công việc.");

    mocks.role = "MANAGER";
    const user = userEvent.setup();
    mount();

    await screen.findByText("Báo cáo tuần");
    await user.click(screen.getByRole("button", { name: "Số đo KPI" }));
    expect(screen.getByText("ProgressWorkspace:measurements")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Check-in" }));
    expect(screen.getByText("ProgressWorkspace:checkins")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Kế hoạch & mục tiêu" }));
    expect(await screen.findByText("An")).toBeTruthy();
    expect(screen.getByText(/Cần HR kiểm tra tài khoản/)).toBeTruthy();

    // Open draft modal
    await user.click(screen.getByRole("button", { name: "Lập kế hoạch" }));
    expect(await screen.findByRole("dialog")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Đóng Lập kế hoạch/ }));
  });

  it("opens plan dialog tabs: revisions, new work form, discussion, and history", async () => {
    const user = userEvent.setup();
    mount();

    await user.click(screen.getByRole("button", { name: "Kế hoạch & mục tiêu" }));
    await user.click(await screen.findByRole("button", { name: "Xem kế hoạch" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Mục tiêu Q4")).toBeTruthy();

    await user.click(within(dialog).getByRole("tab", { name: "Tiến trình & bằng chứng" }));
    await user.click(within(dialog).getByRole("button", { name: "Giao công việc" }));
    fireEvent.change(within(dialog).getByLabelText("Tên công việc"), { target: { value: "Task mới" } });
    fireEvent.change(within(dialog).getByLabelText("Đầu ra và tiêu chuẩn nghiệm thu"), { target: { value: "Done" } });
    fireEvent.change(within(dialog).getByLabelText("Mã nguồn / hồ sơ duy nhất"), { target: { value: "SRC-9" } });
    fireEvent.change(within(dialog).getByLabelText("Hạn hoàn thành"), { target: { value: "2026-12-20T17:00" } });
    await user.click(within(dialog).getByRole("button", { name: "Xem lại công việc" }));
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận giao việc" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "plans/plan-1/items",
        expect.objectContaining({ title: "Task mới", source_key: "SRC-9" }),
      ),
    );

    await user.click(within(dialog).getByRole("tab", { name: "Lịch sử" }));
    await user.click(within(dialog).getByRole("button", { name: "Xem các phiên bản kế hoạch" }));
    expect(await within(dialog).findByText("Kế hoạch bản 1")).toBeTruthy();
  });

  it("opens work item dialog, submits evidence with URL, and renders WorkError codes", async () => {
    const user = userEvent.setup();
    mount();

    await user.click(await screen.findByRole("button", { name: "Mở công việc" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Thực hiện / cập nhật tiến trình" }));

    expect(within(dialog).getByRole("link", { name: /Mở liên kết bằng chứng/ })).toBeTruthy();
    await user.type(within(dialog).getByLabelText("Bằng chứng và kết quả thực hiện"), "Đã hoàn tất");
    await user.type(within(dialog).getByLabelText("Liên kết bằng chứng (không bắt buộc)"), "https://example.com/e");
    await user.click(within(dialog).getByRole("button", { name: "Xem lại trước khi gửi" }));
    await user.click(within(dialog).getByRole("button", { name: "Xác nhận gửi" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "items/w-1/actions",
        expect.objectContaining({ action: "submit", url: "https://example.com/e" }),
      ),
    );

    // WorkError coverage
    const reload = vi.fn();
    render(
      <div>
        <WorkError error={new ApiClientError(409, "stale_version", "stale")} reload={reload} />
        <WorkError error={new ApiClientError(400, "unknown_code", "bad")} />
        <WorkError error={new Error("net")} />
      </div>,
    );
    expect(screen.getByText(/Dữ liệu vừa thay đổi/)).toBeTruthy();
    expect(screen.getByText(/Chưa lưu được/)).toBeTruthy();
    expect(screen.getByText(/Chưa kết nối được máy chủ/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Tải lại trạng thái" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
