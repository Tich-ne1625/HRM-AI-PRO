// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EmployeeKpis } from "../employee-kpis";

const mocks = vi.hoisted(() => ({
  role: "MANAGER",
  allocation: vi.fn(),
  cycle: vi.fn(),
  actual: vi.fn(),
  replace: vi.fn(),
  options: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-mgr", role: mocks.role } }),
}));

vi.mock("../../cycles/api", () => ({
  reviewApi: {
    allocation: mocks.allocation,
    cycle: mocks.cycle,
    actual: mocks.actual,
    replace: mocks.replace,
    options: mocks.options,
  },
}));

const baseAllocation = {
  cycle_status: "ACTIVE" as const,
  participant: {
    id: "p1",
    cycle_id: "c1",
    employee_id: "e1",
    employee_code: "EMP01",
    display_name: "Nguyễn An",
    department_id: "d1",
    department_name: "Kỹ thuật",
    position_title: "Dev",
    evidence_version: 2,
    is_snapshot: true,
    can_manage_kpis: true,
  },
  items: [
    {
      id: "line-1",
      definition_id: "def-1",
      definition: {
        schema_version: 1 as const,
        version: 1,
        code: "REV",
        name: "Doanh thu",
        description: "",
        unit: "tỷ",
        direction: "LOWER_IS_BETTER" as const,
      },
      target: "100",
      weight: "100",
      actual: "50",
    },
  ],
};

function mount(cycle = "c1") {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <EmployeeKpis id="e1" cycle={cycle} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "MANAGER";
  mocks.allocation.mockResolvedValue(baseAllocation);
  mocks.cycle.mockResolvedValue({ id: "c1", name: "Q4", workflow_mode: "LEGACY" });
  mocks.options.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
});

describe("EmployeeKpis extra coverage", () => {
  it("prompts cycle selection when cycle is empty and handles CONTINUOUS cycle notice", async () => {
    mount("");
    expect(screen.getByText(/Hãy chọn chu kỳ và người tham gia/)).toBeTruthy();

    mocks.cycle.mockResolvedValue({ id: "c-cont", name: "Q4 Cont", workflow_mode: "CONTINUOUS" });
    mount("c-cont");
    expect(await screen.findByText(/Mở số đo & nguồn bằng chứng/)).toBeTruthy();
  });

  it("handles allocation load error retry, actual cancel/error, and allocation edit toggle", async () => {
    mocks.allocation
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue(baseAllocation);
    mocks.actual.mockRejectedValueOnce(new Error("conflict"));

    const user = userEvent.setup();
    mount("c1");

    expect(await screen.findByRole("alert")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Tải bản mới" }));
    expect(await screen.findByText("KPI · Nguyễn An")).toBeTruthy();
    expect(screen.getByText(/Càng thấp càng tốt/)).toBeTruthy();

    // Open actual form and cancel, then reopen and trigger save error
    await user.click(screen.getByRole("button", { name: "Nhập thực tế REV" }));
    await user.click(screen.getByRole("button", { name: "Hủy nhập thực tế" }));
    await user.click(screen.getByRole("button", { name: "Nhập thực tế REV" }));
    await user.clear(screen.getByLabelText("Thực tế REV"));
    await user.click(screen.getByRole("button", { name: "Lưu thực tế REV" }));
    await waitFor(() => expect(mocks.actual).toHaveBeenCalledWith("line-1", 2, null));
    expect(await screen.findByRole("alert")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Tải bản mới" }));

    // Open and cancel AllocationEditor
    await user.click(screen.getByRole("button", { name: "Chỉnh phân bổ KPI" }));
    expect(await screen.findByText("Phân bổ trọn bộ KPI")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Hủy chỉnh phân bổ" }));
    expect(screen.queryByText("Phân bổ trọn bộ KPI")).toBeNull();
  });
});
