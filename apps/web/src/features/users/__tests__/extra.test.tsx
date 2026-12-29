// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "../../../lib/api-client";
import { UserManagement } from "../user-management";

const mocks = vi.hoisted(() => ({
  role: "ADMIN",
  list: vi.fn(),
  create: vi.fn(),
  update: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u-admin", role: mocks.role } }),
}));

vi.mock("../users-api", () => ({
  usersApi: {
    list: mocks.list,
    create: mocks.create,
    update: mocks.update,
  },
}));

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <UserManagement />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "ADMIN";
});

describe("UserManagement extra coverage", () => {
  it("handles list error retry, pagination, reactivation, and API error codes", async () => {
    mocks.list
      .mockRejectedValueOnce(new Error("network"))
      .mockResolvedValueOnce({
        items: [
          { id: "u1", email: "a@example.com", role: "ADMIN", is_active: true, employee_id: null },
          { id: "u2", email: "b@example.com", role: "EMPLOYEE", is_active: false, employee_id: null },
        ],
        total: 25,
        page: 1,
        page_size: 20,
      })
      .mockResolvedValue({
        items: [
          { id: "u3", email: "c@example.com", role: "HR", is_active: true, employee_id: null },
        ],
        total: 25,
        page: 2,
        page_size: 20,
      });
    mocks.update
      .mockRejectedValueOnce(new ApiClientError(409, "last_active_admin", "Last admin"))
      .mockResolvedValue({});
    mocks.create.mockRejectedValueOnce(
      new ApiClientError(409, "email_already_exists", "Email exists"),
    );

    const user = userEvent.setup();
    mount();

    expect(await screen.findByText("Không thể tải tài khoản.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("a@example.com")).toBeTruthy();

    // Trigger last_active_admin on deactivation
    await user.click(screen.getByRole("button", { name: "Vô hiệu hóa a@example.com" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận vô hiệu hóa" }));
    expect(
      await screen.findByText("Không thể thay đổi ADMIN còn hoạt động cuối cùng."),
    ).toBeTruthy();

    // Reactivate inactive user
    await user.click(screen.getByRole("button", { name: "Kích hoạt b@example.com" }));
    await waitFor(() =>
      expect(mocks.update).toHaveBeenCalledWith("u2", { is_active: true }),
    );

    // Paginate forward and backward
    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    expect(await screen.findByText("c@example.com")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Trang trước" }));
    await waitFor(() => expect(mocks.list).toHaveBeenLastCalledWith(1));

    // Create user email_already_exists error
    await user.type(screen.getByLabelText("Email tài khoản mới"), "dup@example.com");
    await user.type(screen.getByLabelText("Mật khẩu ban đầu"), "Password12345!");
    await user.click(screen.getByRole("button", { name: "Tạo tài khoản" }));
    expect(await screen.findByText("Email này đã có tài khoản.")).toBeTruthy();
  });
});
