// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "../../auth/auth-provider";
import type { CurrentUser } from "../../auth/types";
import { LoginForm } from "../../auth/login-form";
import { DemoRoleSwitcher } from "../demo-switcher";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  me: vi.fn<() => Promise<CurrentUser>>(),
  login: vi.fn(),
  logout: vi.fn(),
  status: vi.fn(),
  switchAccount: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push, replace: mocks.replace }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("../../auth/api", () => ({
  authApi: {
    me: mocks.me,
    login: mocks.login,
    logout: mocks.logout,
    changePassword: vi.fn(),
  },
}));

vi.mock("../api", () => ({
  demoApi: {
    status: mocks.status,
    switchAccount: mocks.switchAccount,
  },
}));

function CurrentIdentity() {
  const { user } = useAuth();
  return <div data-testid="auth-email">{user?.email ?? "anonymous"}</div>;
}

const hrUser: CurrentUser = {
  id: "u-hr",
  email: "hr.demo@example.com",
  role: "HR",
  is_active: true,
  employee_id: null,
};

const mgrUser: CurrentUser = {
  id: "u-mgr",
  email: "manager.demo@example.com",
  role: "MANAGER",
  is_active: true,
  employee_id: "emp-mgr",
};

beforeEach(() => {
  vi.resetAllMocks();
  mocks.status.mockResolvedValue({
    demo_mode: true,
    ai_mode: "demo_mock",
    accounts: [
      { email: hrUser.email, role: "HR", display_name: "Minh Anh (HR)", summary: "HR" },
      { email: mgrUser.email, role: "MANAGER", display_name: "Nguyễn Lan", summary: "Manager" },
    ],
  });
});

describe("AuthProvider + Demo mode cache synchronization", () => {
  it("updates mounted AuthProvider immediately when DemoRoleSwitcher switches account", async () => {
    mocks.me.mockResolvedValue(hrUser);
    mocks.switchAccount.mockResolvedValue(mgrUser);
    const cache = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    cache.setQueryData(["unrelated", "stale"], { ok: true });
    const user = userEvent.setup();

    render(
      <QueryClientProvider client={cache}>
        <AuthProvider>
          <CurrentIdentity />
          <DemoRoleSwitcher />
        </AuthProvider>
      </QueryClientProvider>,
    );

    await screen.findByText("hr.demo@example.com");

    await user.click(await screen.findByRole("button", { name: /Minh Anh \(HR\)/ }));
    await user.click(screen.getByRole("menuitem", { name: /Nguyễn Lan/ }));

    await waitFor(() =>
      expect(screen.getByTestId("auth-email").textContent).toBe("manager.demo@example.com"),
    );
    expect(cache.getQueryData(["unrelated", "stale"])).toBeUndefined();
    expect(mocks.push).toHaveBeenCalledWith("/dashboard");
  });

  it("updates mounted AuthProvider on LoginForm quick demo click", async () => {
    mocks.me.mockResolvedValueOnce(null as unknown as CurrentUser);
    mocks.switchAccount.mockResolvedValue(hrUser);
    const cache = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const user = userEvent.setup();

    render(
      <QueryClientProvider client={cache}>
        <AuthProvider>
          <CurrentIdentity />
          <LoginForm />
        </AuthProvider>
      </QueryClientProvider>,
    );

    const quickBtn = await screen.findByRole("button", { name: "Vào nhanh · Nhân sự" });
    await user.click(quickBtn);

    await waitFor(() =>
      expect(screen.getByTestId("auth-email").textContent).toBe("hr.demo@example.com"),
    );
    expect(mocks.replace).toHaveBeenCalledWith("/dashboard");
  });
});
