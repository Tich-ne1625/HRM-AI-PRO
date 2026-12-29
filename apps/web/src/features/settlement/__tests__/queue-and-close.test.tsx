// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import { CloseContinuousCycle } from "../close-cycle";
import { SettlementQueue } from "../queue";

const mocks = vi.hoisted(() => ({
  role: "HR",
  apiFetch: vi.fn(),
  closure: vi.fn(),
  write: vi.fn(),
}));

vi.mock("../../../lib/api-client", async (original) => {
  const actual = await original<typeof import("../../../lib/api-client")>();
  return { ...actual, apiFetch: mocks.apiFetch };
});

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-hr", role: mocks.role } }),
}));

vi.mock("../api", () => ({
  settlementApi: { closure: mocks.closure },
}));

vi.mock("../../work-management/api", async (original) => {
  const actual = await original<typeof import("../../work-management/api")>();
  return { ...actual, workApi: { ...actual.workApi, write: mocks.write } };
});

function mount(ui: React.ReactNode) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={cache}>{ui}</QueryClientProvider>);
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "HR";
});

describe("SettlementQueue", () => {
  it("renders nothing for non-HR roles", () => {
    mocks.role = "MANAGER";
    const { container } = mount(<SettlementQueue id="c1" />);
    expect(container.innerHTML).toBe("");
    expect(mocks.apiFetch).not.toHaveBeenCalled();
  });

  it("renders rows, applies filters, resets filters, and handles empty state", async () => {
    mocks.apiFetch.mockResolvedValue({
      total: 2,
      items: [
        {
          participant_id: "p1",
          employee_id: "e1",
          employee_code: "EMP01",
          display_name: "Nguyễn An",
          department_name: "Kỹ thuật",
          manager_name: "Nguyễn Lan",
          status: "PUBLISHED",
          response_due_at: "2026-12-10T00:00:00Z",
          has_plan: true,
          can_assign_feedback: true,
        },
        {
          participant_id: "p2",
          employee_id: "e2",
          employee_code: "EMP02",
          display_name: "Trần Bình",
          department_name: "Kinh doanh",
          manager_name: "Lê Minh",
          status: "PREPARING",
          response_due_at: null,
          has_plan: false,
          can_assign_feedback: false,
        },
      ],
    });
    const user = userEvent.setup();
    mount(<SettlementQueue id="c1" />);

    expect(await screen.findByText("EMP01 · Nguyễn An")).toBeTruthy();
    expect(screen.getByText("Chưa có kế hoạch được thống nhất")).toBeTruthy();
    expect(screen.getByText("Chưa công bố")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Xem kết quả & giải trình" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Phân công phản hồi" })).toBeTruthy();

    await user.type(screen.getByPlaceholderText("Tên hoặc mã"), "EMP01");
    await user.selectOptions(screen.getByLabelText("Bước hiện tại"), "PUBLISHED");
    await user.click(screen.getByRole("button", { name: "Tìm hồ sơ" }));

    await waitFor(() =>
      expect(mocks.apiFetch).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/settlements/cycles/c1/queue?page=1&q=EMP01"),
      ),
    );

    mocks.apiFetch.mockResolvedValue({ total: 0, items: [] });
    await user.click(screen.getByRole("button", { name: "Bỏ lọc" }));
    expect(await screen.findByText("Không có hồ sơ phù hợp bộ lọc.")).toBeTruthy();
  });

  it("displays an error alert when queue loading fails", async () => {
    mocks.apiFetch.mockRejectedValue(new ApiClientError(403, "forbidden", "Denied"));
    mount(<SettlementQueue id="c1" />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});

describe("CloseContinuousCycle", () => {
  it("shows loading, error, and confirms cycle closure", async () => {
    mocks.closure.mockResolvedValue({
      cycle_id: "c1",
      version: 5,
      status: "ACTIVE",
      participant_count: 10,
      scored: 8,
      insufficient_data: 2,
      issue_count: 0,
      can_close: true,
    });
    mocks.write.mockResolvedValue({ id: "c1", status: "CLOSED" });
    const user = userEvent.setup();
    mount(<CloseContinuousCycle id="c1" />);

    expect(screen.getByText("Đang kiểm tra hồ sơ cuối kỳ…")).toBeTruthy();
    expect(await screen.findByText(/8\/10 hồ sơ đã chốt có điểm/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Kiểm tra và đóng kỳ" }));
    const group = screen.getByRole("group", { name: "Xác nhận đóng kỳ" });

    await user.click(within(group).getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("group", { name: "Xác nhận đóng kỳ" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Kiểm tra và đóng kỳ" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận đóng kỳ" }));

    await waitFor(() =>
      expect(mocks.write).toHaveBeenCalledWith(
        "/api/v1/settlements/cycles/c1/close",
        expect.objectContaining({ expected_version: 5 }),
      ),
    );
  });

  it("shows load error and hides close button when can_close is false", async () => {
    mocks.closure.mockRejectedValueOnce(new Error("network"));
    mount(<CloseContinuousCycle id="c1" />);
    expect(await screen.findByRole("alert")).toBeTruthy();

    mocks.closure.mockResolvedValueOnce({
      cycle_id: "c1",
      version: 5,
      status: "ACTIVE",
      participant_count: 4,
      scored: 2,
      insufficient_data: 0,
      issue_count: 2,
      can_close: false,
    });
    mount(<CloseContinuousCycle id="c2" />);
    expect(await screen.findByText(/Còn 2 hồ sơ chưa đủ điều kiện đóng kỳ/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Kiểm tra và đóng kỳ" })).toBeNull();
  });
});
