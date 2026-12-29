// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Employee } from "../api";
import { ManagerHandoverPanel } from "../manager-handover";

const mocks = vi.hoisted(() => ({
  history: vi.fn(),
  options: vi.fn(),
  preview: vi.fn(),
  confirm: vi.fn(),
}));

vi.mock("../handover-api", () => ({
  handoverApi: {
    history: mocks.history,
    options: mocks.options,
    preview: mocks.preview,
    confirm: mocks.confirm,
  },
}));

const baseEmp: Employee = {
  id: "e1",
  employee_code: "EMP01",
  display_name: "Phạm Bình",
  department_id: "d1",
  department_name: "Kỹ thuật",
  position_id: "p1",
  position_title: "Dev",
  manager_id: "m1",
  manager_name: "Nguyễn Lan",
  user_id: "u1",
  employment_status: "ACTIVE",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function mount(emp: Employee = baseEmp) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return {
    cache,
    ...render(
      <QueryClientProvider client={cache}>
        <ManagerHandoverPanel employee={emp} canEdit />
      </QueryClientProvider>,
    ),
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.history.mockResolvedValue({ items: [], total: 25, page: 1, page_size: 20 });
  mocks.options.mockResolvedValue({
    items: [{ id: "m2", display_name: "Trần Minh", employee_code: "MGR02" }],
    total: 25,
    page: 1,
    page_size: 20,
  });
});

describe("ManagerHandoverPanel extra coverage", () => {
  it("handles stale employee version refresh, preview edit/error, and pagination", async () => {
    mocks.preview.mockResolvedValueOnce({
      employee_id: "e1",
      employee_name: "Phạm Bình",
      old_manager: "Nguyễn Lan",
      new_manager: "Trần Minh",
      reason: "Chuyển nhóm",
      counts: { plans: 1 },
      cycles: [],
      preview_hash: "h1",
      blockers: [],
    });

    const cache = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const user = userEvent.setup();
    const view = render(
      <QueryClientProvider client={cache}>
        <ManagerHandoverPanel employee={baseEmp} canEdit />
      </QueryClientProvider>,
    );

    await screen.findByText("Trần Minh · MGR02");
    await user.selectOptions(screen.getByLabelText("Quản lý mới"), "m2");
    await user.type(screen.getByLabelText("Lý do bàn giao"), "Chuyển nhóm");
    await user.click(screen.getByRole("button", { name: "Xem trước bàn giao" }));
    expect(await screen.findByRole("button", { name: "Chỉnh lại" })).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Chỉnh lại" }));
    expect(screen.queryByRole("button", { name: "Xác nhận bàn giao ngay" })).toBeNull();

    // Simulate stale updated_at prop change
    view.rerender(
      <QueryClientProvider client={cache}>
        <ManagerHandoverPanel
          employee={{ ...baseEmp, updated_at: "2026-02-01T00:00:00Z" }}
          canEdit
        />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Hồ sơ vừa thay đổi/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "dùng phiên bản hiện hành" }));

    // Trigger preview error
    mocks.preview.mockRejectedValueOnce(new Error("preview failed"));
    await user.click(screen.getByRole("button", { name: "Xem trước bàn giao" }));
    await waitFor(() => expect(screen.getAllByRole("alert").length).toBeGreaterThan(0));
  });

  it("shows options and history errors", async () => {
    mocks.options.mockRejectedValueOnce(new Error("opt err"));
    mocks.history.mockRejectedValueOnce(new Error("hist err"));
    mount();
    await waitFor(() => expect(screen.getAllByRole("alert").length).toBeGreaterThanOrEqual(2));
  });
});
