// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import { EmployeeDetail } from "../employee-detail";
import { EmployeeDirectory } from "../employee-directory";
import { ManagerHandoverReceipt } from "../manager-handover";
import { Pagination } from "../shared";

const mocks = vi.hoisted(() => ({
  role: "HR",
  receipt: vi.fn(),
  employee: vi.fn(),
  employees: vi.fn(),
  references: vi.fn(),
  history: vi.fn(),
  options: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role, employee_id: null } }),
}));

vi.mock("../api", async (original) => {
  const actual = await original<typeof import("../api")>();
  return {
    ...actual,
    organizationApi: {
      ...actual.organizationApi,
      employee: mocks.employee,
      employees: mocks.employees,
      references: mocks.references,
    },
  };
});

vi.mock("../handover-api", () => ({
  handoverApi: {
    receipt: mocks.receipt,
    history: mocks.history,
    options: mocks.options,
  },
}));

function mount(ui: React.ReactNode) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={cache}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "HR";
  mocks.references.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.employees.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.history.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
  mocks.options.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
});

describe("ManagerHandoverReceipt & Pagination", () => {
  it("renders handover receipt summary, cycles, and error state", async () => {
    mocks.receipt.mockResolvedValueOnce({
      id: "h-1",
      employee_id: "e-1",
      employee_name: "Phạm Bình",
      old_manager: "Nguyễn Lan",
      new_manager: "Trần Minh",
      reason: "Điều chuyển phòng ban",
      effective_at: "2026-12-01T08:00:00Z",
      counts: { plans: 1, work: 3, unknown_key: 2 },
      cycles: [{ id: "c-1", name: "Q4", status: "ACTIVE" }],
    });
    mount(<ManagerHandoverReceipt id="h-1" />);

    expect(screen.getByText("Đang đọc biên nhận bàn giao…")).toBeTruthy();
    expect(await screen.findByText("Biên nhận bàn giao quản lý")).toBeTruthy();
    expect(screen.getByText(/Điều chuyển phòng ban/)).toBeTruthy();
    expect(screen.getByText("Các kỳ đang theo dõi")).toBeTruthy();
    expect(screen.getByText("Q4 · ACTIVE")).toBeTruthy();

    mocks.receipt.mockRejectedValueOnce(new ApiClientError(404, "not_found", "Không tìm thấy"));
    mount(<ManagerHandoverReceipt id="h-missing" />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
  });

  it("handles Pagination boundary clicks", async () => {
    const onPage = vi.fn();
    const user = userEvent.setup();
    render(<Pagination page={2} total={45} pending={false} onPage={onPage} />);
    await user.click(screen.getByRole("button", { name: "Trang trước" }));
    expect(onPage).toHaveBeenCalledWith(1);
    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    expect(onPage).toHaveBeenCalledWith(3);
  });

  it("renders EmployeeDetail edit/handover/error and EmployeeDirectory empty/retry", async () => {
    mocks.employee
      .mockRejectedValueOnce(new ApiClientError(404, "not_found", "Missing"))
      .mockResolvedValue({
        id: "e1",
        employee_code: "EMP01",
        display_name: "Nguyễn An",
        department_id: "d1",
        department_name: "Kỹ thuật",
        position_id: "p1",
        position_title: "Dev",
        manager_id: null,
        manager_name: null,
        user_id: null,
        employment_status: "INACTIVE",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      });
    const user = userEvent.setup();
    mount(<EmployeeDetail id="e-missing" />);
    expect(await screen.findByRole("alert")).toBeTruthy();

    mount(<EmployeeDetail id="e1" />);
    expect(await screen.findByText("Nguyễn An")).toBeTruthy();
    expect(screen.getByText("Ngừng làm việc")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Chỉnh sửa hồ sơ" }));
    expect(screen.getByRole("button", { name: "Hủy chỉnh sửa" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Hủy chỉnh sửa" }));
    await user.click(screen.getByRole("button", { name: "Bàn giao quản lý" }));
    expect(await screen.findByText(/Quản lý hiện tại:/)).toBeTruthy();

    mocks.employees
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    mount(<EmployeeDirectory />);
    expect(await screen.findByText("Không thể tải danh sách nhân viên.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Không có nhân viên phù hợp.")).toBeTruthy();
  });
});
