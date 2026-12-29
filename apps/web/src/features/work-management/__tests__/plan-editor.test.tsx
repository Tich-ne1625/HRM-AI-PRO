// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PlanEditor } from "../plan-editor";

const mocks = vi.hoisted(() => ({
  definitions: vi.fn(),
  write: vi.fn(),
}));

vi.mock("../api", async (original) => {
  const actual = await original<typeof import("../api")>();
  return {
    ...actual,
    workApi: { ...actual.workApi, definitions: mocks.definitions, write: mocks.write },
  };
});

function mount(ui: React.ReactNode) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={cache}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.definitions.mockResolvedValue({
    items: [
      { id: "def-1", code: "REV", name: "Doanh thu", description: "", unit: "tỷ", direction: "HIGHER_IS_BETTER", is_active: true, version: 1 },
      { id: "def-2", code: "SLA", name: "Đúng hạn", description: "", unit: "%", direction: "HIGHER_IS_BETTER", is_active: true, version: 1 },
    ],
    total: 2,
    page: 1,
    page_size: 20,
  });
  mocks.write.mockResolvedValue({ id: "plan-1" });
});

describe("PlanEditor", () => {
  it("validates weights, supports RATIO and MILESTONE goals, previews, and saves", async () => {
    const user = userEvent.setup();
    const dirty = vi.fn();
    const done = vi.fn();
    mount(<PlanEditor participant="part-1" dirty={dirty} done={done} />);

    await screen.findByText(/REV · Doanh thu/);
    await user.type(screen.getByLabelText("Mục tiêu chung"), "Hoàn thành KPI Q4");

    // Fill first goal (RATIO) with weight 40 -> total != 100 triggers validation error
    await user.selectOptions(screen.getByLabelText("KPI"), "def-1");
    await user.type(screen.getByLabelText("Mục tiêu cần đạt"), "100");
    await user.type(screen.getByLabelText("Trọng số (%)"), "40");
    await user.selectOptions(screen.getByLabelText("Cách tổng hợp"), "RATIO");
    await user.type(screen.getByLabelText("Định nghĩa tử số"), "Hồ sơ đạt");
    await user.type(screen.getByLabelText("Định nghĩa mẫu số"), "Tổng hồ sơ");
    await user.type(screen.getByLabelText("Nguồn số liệu / mã hồ sơ đối chiếu"), "Jira");
    await user.type(screen.getByLabelText("Tiêu chuẩn nghiệm thu"), "QA duyệt");

    await user.click(screen.getByRole("button", { name: "Xem lại kế hoạch" }));
    expect(screen.getByRole("alert").textContent).toContain("Tổng trọng số các mục tiêu phải bằng 100%.");

    // Add second goal (MILESTONE) with weight 60
    await user.click(screen.getByRole("button", { name: "Thêm mục tiêu" }));
    const kpis = screen.getAllByLabelText("KPI");
    await user.selectOptions(kpis[1]!, "def-2");
    await user.type(screen.getAllByLabelText("Mục tiêu cần đạt")[1]!, "100");
    await user.type(screen.getAllByLabelText("Trọng số (%)")[1]!, "60");
    await user.selectOptions(screen.getAllByLabelText("Cách tổng hợp")[1]!, "MILESTONE");
    await user.click(screen.getByRole("button", { name: "+ Thêm mốc" }));
    // Remove newly added empty milestone row so existing 40+60=100 remains valid
    const removeMilestoneBtns = screen.getAllByRole("button", { name: "Xóa mốc" });
    await user.click(removeMilestoneBtns[2]!);
    await user.type(screen.getAllByLabelText("Nguồn số liệu / mã hồ sơ đối chiếu")[1]!, "Git");
    await user.type(screen.getAllByLabelText("Tiêu chuẩn nghiệm thu")[1]!, "PM ký");

    await user.click(screen.getByRole("button", { name: "Xem lại kế hoạch" }));
    expect(screen.getByText("Xem lại kế hoạch")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Lưu bản kế hoạch" }));
    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "participants/part-1/plan",
        expect.objectContaining({ objective: "Hoàn thành KPI Q4" }),
      ),
    );
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("renders existing plan in edit mode and allows removing a goal line", async () => {
    const user = userEvent.setup();
    mount(
      <PlanEditor
        participant="part-1"
        dirty={vi.fn()}
        done={vi.fn()}
        initial={{
          id: "p1",
          participant_id: "part-1",
          version: 3,
          revision: 1,
          status: "DRAFT",
          acknowledged_revision: null,
          objective: "Cũ",
          employee_name: "An",
          cycle_id: "c1",
          cycle_name: "Q4",
          cycle_status: "ACTIVE",
          start_date: "2026-10-01",
          end_date: "2026-12-31",
          actions: [],
          can_create_work: false,
          is_manager: true,
          needs_hr: false,
          schedule: {},
          goals: [
            {
              id: "g1",
              definition_id: "def-1",
              baseline: "0",
              target: "50",
              weight: "50",
              method: "SUM",
              source: "CRM",
              acceptance: "OK",
              numerator: null,
              denominator: null,
              milestones: [],
              definition: { code: "REV", name: "Doanh thu", direction: "HIGHER_IS_BETTER", unit: "tỷ" },
            },
            {
              id: "g2",
              definition_id: "def-missing",
              baseline: "0",
              target: "50",
              weight: "50",
              method: "MILESTONE",
              source: "Docs",
              acceptance: "OK",
              numerator: null,
              denominator: null,
              milestones: [{ title: "M1", weight: "80" }],
              definition: { code: "DOC", name: "Tài liệu", direction: "HIGHER_IS_BETTER", unit: "%" },
            },
          ],
        }}
      />,
    );

    expect(await screen.findByText("Sửa kế hoạch · lưu thành bản mới")).toBeTruthy();
    // Search definitions resets page
    fireEvent.change(screen.getByPlaceholderText("Mã hoặc tên KPI"), { target: { value: "REV" } });
    // Remove first goal, leaving milestone goal with 80% milestone weight != 100%
    await user.click(screen.getByRole("button", { name: "Bỏ mục tiêu 1" }));
    fireEvent.change(screen.getByLabelText("Trọng số (%)"), { target: { value: "100" } });
    await user.click(screen.getByRole("button", { name: "Xem lại kế hoạch" }));
    expect(screen.getByRole("alert").textContent).toContain("Các mốc của một mục tiêu phải có tổng 100%.");
  });
});
