// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { KpiCatalog } from "../catalog";

const mocks = vi.hoisted(() => ({
  role: "HR",
  definitions: vi.fn(),
  saveDefinition: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-hr", role: mocks.role } }),
}));

vi.mock("../../cycles/api", () => ({
  reviewApi: {
    definitions: mocks.definitions,
    saveDefinition: mocks.saveDefinition,
  },
}));

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <KpiCatalog />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "HR";
});

describe("KpiCatalog extra coverage", () => {
  it("filters KPIs, edits an existing KPI, and reactivates an inactive KPI", async () => {
    mocks.definitions.mockResolvedValue({
      items: [
        {
          id: "k1",
          code: "KPI_A",
          name: "Doanh số",
          unit: "tỷ",
          description: "Desc",
          direction: "LOWER_IS_BETTER",
          is_active: false,
          version: 2,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    });
    mocks.saveDefinition.mockResolvedValue({});
    const user = userEvent.setup();
    mount();

    expect(await screen.findByText("KPI_A · Doanh số")).toBeTruthy();
    expect(screen.getByText("Càng thấp càng tốt")).toBeTruthy();

    await user.type(screen.getByLabelText("Tìm KPI"), "KPI_A");
    await user.selectOptions(screen.getByLabelText("Trạng thái KPI"), "false");
    await user.click(screen.getByRole("button", { name: "Lọc" }));
    await waitFor(() =>
      expect(mocks.definitions).toHaveBeenCalledWith({ page: 1, q: "KPI_A", is_active: false }),
    );

    await user.click(screen.getByRole("button", { name: "Sửa KPI_A" }));
    await user.clear(screen.getByLabelText("Tên KPI"));
    await user.type(screen.getByLabelText("Tên KPI"), "Doanh số mới");
    await user.click(screen.getByRole("button", { name: "Lưu định nghĩa" }));
    await waitFor(() =>
      expect(mocks.saveDefinition).toHaveBeenCalledWith(
        "k1",
        expect.objectContaining({ name: "Doanh số mới", expected_version: 2 }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "Kích hoạt lại KPI_A" }));
    await waitFor(() =>
      expect(mocks.saveDefinition).toHaveBeenCalledWith("k1", {
        is_active: true,
        expected_version: 2,
      }),
    );
  });

  it("shows read-only catalog message for non-HR role", async () => {
    mocks.role = "EMPLOYEE";
    mocks.definitions.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    mount();
    expect(await screen.findByText("Chưa có KPI phù hợp.")).toBeTruthy();
    expect(screen.getByText("Chỉ hiển thị định nghĩa đã gán trong phạm vi của bạn.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Thêm định nghĩa KPI" })).toBeNull();
  });
});
