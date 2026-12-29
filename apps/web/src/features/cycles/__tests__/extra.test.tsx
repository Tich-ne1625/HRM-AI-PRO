// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Cycle } from "../api";
import { CycleDetail } from "../cycle-detail";
import { CycleDirectory } from "../cycle-directory";

const mocks = vi.hoisted(() => ({
  role: "HR",
  cycles: vi.fn(),
  cycle: vi.fn(),
  saveCycle: vi.fn(),
  participants: vi.fn(),
  enroll: vi.fn(),
  remove: vi.fn(),
  activate: vi.fn(),
  employees: vi.fn(),
  closure: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-hr", role: mocks.role } }),
}));

vi.mock("../api", () => ({
  reviewApi: {
    cycles: mocks.cycles,
    cycle: mocks.cycle,
    saveCycle: mocks.saveCycle,
    participants: mocks.participants,
    enroll: mocks.enroll,
    remove: mocks.remove,
    activate: mocks.activate,
  },
}));

vi.mock("../../organization/api", () => ({
  organizationApi: { employees: mocks.employees },
}));

vi.mock("../../settlement/api", () => ({
  settlementApi: { closure: mocks.closure },
}));

const policy = { schema_version: 1 as const, kpi_weight: "70", feedback_weight: "30", kpi_cap: null };
const continuousDraft: Cycle = {
  id: "c-cont",
  name: "Q1-2027",
  start_date: "2027-01-01",
  end_date: "2027-03-31",
  status: "DRAFT",
  workflow_mode: "CONTINUOUS",
  workflow_schedule_frozen: true,
  workflow_schedule: {
    timezone: "Asia/Ho_Chi_Minh",
    acknowledgement_due_at: "2026-12-31T10:00:00Z",
    input_cutoff_at: "2027-04-01T10:00:00Z",
    verification_due_at: "2027-04-05T10:00:00Z",
    response_due_at: "2027-04-10T10:00:00Z",
  },
  version: 1,
  policy,
  policy_source_version: 1,
  policy_is_preview: true,
  participant_count: 1,
  can_edit: true,
  can_activate: true,
  activated_at: null,
};

function mount(ui: React.ReactNode) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={cache}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "HR";
  mocks.cycles.mockResolvedValue({ items: [continuousDraft], total: 1, page: 1, page_size: 20 });
  mocks.cycle.mockResolvedValue(continuousDraft);
  mocks.participants.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.employees.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.saveCycle.mockResolvedValue(continuousDraft);
});

describe("Cycles directory & detail extra coverage", () => {
  it("filters directory and creates a CONTINUOUS cycle with custom schedule", async () => {
    const user = userEvent.setup();
    mount(<CycleDirectory />);

    expect(await screen.findByText("Q1-2027")).toBeTruthy();
    expect(screen.getByText("Theo tiến trình")).toBeTruthy();

    await user.type(screen.getByLabelText("Tìm chu kỳ"), "Q1");
    await user.selectOptions(screen.getByLabelText("Trạng thái chu kỳ"), "DRAFT");
    await user.click(screen.getByRole("button", { name: "Lọc" }));
    await waitFor(() => expect(mocks.cycles).toHaveBeenCalledWith({ page: 1, q: "Q1", status: "DRAFT" }));

    await user.click(screen.getByRole("button", { name: "Tạo chu kỳ mới" }));
    await user.type(screen.getByLabelText("Tên chu kỳ"), "Q2-2027");
    fireEvent.change(screen.getByLabelText("Ngày bắt đầu"), { target: { value: "2027-04-01" } });
    fireEvent.change(screen.getByLabelText("Ngày kết thúc"), { target: { value: "2027-06-30" } });
    await user.click(screen.getByText("Lịch điều phối tự động (có thể tùy chỉnh)"));
    fireEvent.change(screen.getByLabelText("Hạn xác minh"), { target: { value: "2027-07-06T17:00" } });
    await user.click(screen.getByRole("button", { name: "Tạo chu kỳ nháp" }));

    await waitFor(() =>
      expect(mocks.saveCycle).toHaveBeenCalledWith(
        null,
        expect.objectContaining({
          name: "Q2-2027",
          workflow_mode: "CONTINUOUS",
          workflow_schedule: expect.objectContaining({ timezone: "Asia/Ho_Chi_Minh" }),
        }),
      ),
    );
  });

  it("renders CONTINUOUS draft detail with frozen schedule notice and enroll search", async () => {
    const user = userEvent.setup();
    mount(<CycleDetail id="c-cont" />);

    expect(await screen.findByText(/Quản lý theo tiến trình/)).toBeTruthy();
    expect(screen.getByText(/Lịch đã được dùng để thống nhất kế hoạch/)).toBeTruthy();

    await user.type(screen.getByLabelText("Tìm nhân viên để thêm"), "Lan");
    await user.click(screen.getByRole("button", { name: "Tìm nhân viên" }));
    await waitFor(() =>
      expect(mocks.employees).toHaveBeenCalledWith({
        page: 1,
        q: "Lan",
        employment_status: "ACTIVE",
      }),
    );

    await user.type(screen.getByLabelText("Tìm người tham gia"), "An");
    await user.click(screen.getByRole("button", { name: "Tìm" }));
    await waitFor(() => expect(mocks.participants).toHaveBeenCalledWith("c-cont", { page: 1, q: "An" }));
  });

  it("renders ACTIVE CONTINUOUS cycle with SettlementQueue and CloseContinuousCycle", async () => {
    mocks.cycle.mockResolvedValue({
      ...continuousDraft,
      status: "ACTIVE",
      can_edit: false,
      can_activate: false,
      workflow_mode: "CONTINUOUS",
    });
    mocks.closure.mockResolvedValue({
      cycle_id: "c-cont",
      version: 1,
      status: "ACTIVE",
      participant_count: 2,
      scored: 2,
      insufficient_data: 0,
      issue_count: 0,
      can_close: true,
    });
    mount(<CycleDetail id="c-cont" />);
    expect(await screen.findByText("Hàng đợi hồ sơ cuối kỳ")).toBeTruthy();
    expect(await screen.findByText("Đóng kỳ CONTINUOUS")).toBeTruthy();
  });

  it("handles LEGACY ACTIVE cycle participant actions and draft errors", async () => {
    mocks.cycle.mockResolvedValue({
      ...continuousDraft,
      id: "c-leg",
      workflow_mode: "LEGACY",
      status: "ACTIVE",
      can_edit: false,
      can_activate: false,
    });
    mocks.participants.mockResolvedValue({
      items: [
        {
          id: "p1",
          cycle_id: "c-leg",
          employee_id: "e1",
          employee_code: "EMP01",
          display_name: "An",
          department_id: "d1",
          department_name: "Kỹ thuật",
          position_title: "Dev",
          evidence_version: 1,
          is_snapshot: true,
          can_manage_kpis: true,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    });
    mount(<CycleDetail id="c-leg" />);
    expect(await screen.findByText("Mở đánh giá")).toBeTruthy();
    expect(screen.getByText("Phân công phản hồi")).toBeTruthy();
  });

  it("handles DRAFT CycleDetail edit error, remove error, activate error, and enroll", async () => {
    mocks.cycle.mockResolvedValue({
      ...continuousDraft,
      workflow_mode: "LEGACY",
      workflow_schedule_frozen: false,
      can_edit: true,
      can_activate: true,
    });
    mocks.participants.mockResolvedValue({
      items: [
        {
          id: "p1",
          cycle_id: "c-cont",
          employee_id: "e1",
          employee_code: "EMP01",
          display_name: "An",
          department_id: "d1",
          department_name: "Kỹ thuật",
          position_title: "Dev",
          evidence_version: 1,
          is_snapshot: false,
          can_manage_kpis: true,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    });
    mocks.employees.mockResolvedValue({
      items: [
        {
          id: "e2",
          employee_code: "EMP02",
          display_name: "Bình",
          department_id: "d1",
          department_name: "Kỹ thuật",
          position_id: "pos1",
          position_title: "Dev",
          manager_id: null,
          manager_name: null,
          user_id: "u2",
          employment_status: "ACTIVE",
          created_at: "",
          updated_at: "",
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    });
    mocks.saveCycle.mockRejectedValueOnce(new Error("edit err"));
    mocks.remove.mockRejectedValueOnce(new Error("rm err"));
    mocks.activate.mockRejectedValueOnce(new Error("act err"));
    mocks.enroll.mockResolvedValue({ version: 2, count: 1 });

    const user = userEvent.setup();
    mount(<CycleDetail id="c-cont" />);

    await screen.findByText("EMP01 · An");
    await user.click(screen.getByRole("button", { name: "Lưu thông tin chu kỳ" }));
    await waitFor(() => expect(mocks.saveCycle).toHaveBeenCalled());

    await user.click(screen.getByRole("button", { name: "Bỏ EMP01 khỏi nháp" }));
    await waitFor(() => expect(mocks.remove).toHaveBeenCalledWith("c-cont", "p1", 1));

    await user.click(screen.getByRole("button", { name: "Kích hoạt chu kỳ" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận kích hoạt" }));
    await waitFor(() => expect(mocks.activate).toHaveBeenCalledWith("c-cont", 1));

    await user.click(screen.getByLabelText("EMP02 · Bình"));
    await user.click(screen.getByRole("button", { name: "Thêm người đã chọn" }));
    await waitFor(() => expect(mocks.enroll).toHaveBeenCalledWith("c-cont", 1, ["e2"]));
  });
});
