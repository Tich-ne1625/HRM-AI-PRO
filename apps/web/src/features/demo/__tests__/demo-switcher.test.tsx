// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CurrentUser } from "../../auth/types";
import type { DemoStatus } from "../api";
import { DemoRoleSwitcher } from "../demo-switcher";

const mocks = vi.hoisted(() => ({
  user: {
    id: "u-hr",
    email: "hr.demo@example.com",
    role: "HR",
    is_active: true,
    employee_id: null,
  } as CurrentUser | null,
  push: vi.fn(),
  resetApiSession: vi.fn(),
  status: vi.fn<() => Promise<DemoStatus>>(),
  switchAccount: vi.fn<(email: string) => Promise<CurrentUser>>(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: mocks.user }),
}));

vi.mock("../../../lib/api-client", () => ({
  resetApiSession: mocks.resetApiSession,
}));

vi.mock("../api", () => ({
  demoApi: {
    status: mocks.status,
    switchAccount: mocks.switchAccount,
  },
}));

const demoAccounts: DemoStatus["accounts"] = [
  {
    email: "hr.demo@example.com",
    role: "HR",
    display_name: "Minh Anh (HR)",
    summary: "Quản trị chu kỳ & chốt kết quả",
  },
  {
    email: "manager.demo@example.com",
    role: "MANAGER",
    display_name: "Nguyễn Lan",
    summary: "Quản lý trực tiếp",
  },
  {
    email: "binh.demo@example.com",
    role: "EMPLOYEE",
    display_name: "Phạm Thanh Bình",
    summary: "Nhân viên kỹ thuật",
  },
  {
    email: "admin.demo@example.com",
    role: "ADMIN",
    display_name: "Quản trị hệ thống",
    summary: "Quản lý tài khoản",
  },
];

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={cache}>
      <DemoRoleSwitcher />
    </QueryClientProvider>,
  );
  return { cache, ...result };
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.user = {
    id: "u-hr",
    email: "hr.demo@example.com",
    role: "HR",
    is_active: true,
    employee_id: null,
  };
  mocks.status.mockResolvedValue({
    demo_mode: true,
    ai_mode: "demo_mock",
    accounts: demoAccounts,
  });
});

describe("DemoRoleSwitcher", () => {
  it("renders nothing when demo_mode is disabled or user is absent", async () => {
    mocks.status.mockResolvedValue({
      demo_mode: false,
      ai_mode: "off",
      accounts: [],
    });
    const { container } = mount();
    await waitFor(() => expect(mocks.status).toHaveBeenCalledTimes(1));
    expect(container.innerHTML).toBe("");

    mocks.user = null;
    mocks.status.mockResolvedValue({
      demo_mode: true,
      ai_mode: "gemini",
      accounts: demoAccounts,
    });
    const second = mount();
    await waitFor(() => expect(mocks.status).toHaveBeenCalledTimes(2));
    expect(second.container.innerHTML).toBe("");
  });

  it.each([
    ["gemini", "Gemini Live", false],
    ["demo_mock", "Demo AI", false],
    ["off", "AI tắt", true],
  ] as const)("displays %s AI mode badge as %s", async (ai_mode, label, isOff) => {
    mocks.status.mockResolvedValue({
      demo_mode: true,
      ai_mode,
      accounts: demoAccounts,
    });
    mount();
    const badge = await screen.findByText(label);
    const pill = badge.closest(".ai-mode-pill");
    expect(pill).toBeTruthy();
    expect(pill?.classList.contains("is-off")).toBe(isOff);
  });

  it("falls back to user email when current user is not in demo accounts list", async () => {
    mocks.user = {
      id: "u-custom",
      email: "custom@example.com",
      role: "EMPLOYEE",
      is_active: true,
      employee_id: "e-1",
    };
    mount();
    expect(await screen.findByText("custom@example.com")).toBeTruthy();
  });

  it("opens grouped account menu, marks active user, and closes on Escape or outside click", async () => {
    const user = userEvent.setup();
    mount();

    const trigger = await screen.findByRole("button", { name: /Minh Anh \(HR\)/ });
    expect(trigger.getAttribute("aria-expanded")).toBe("false");

    await user.click(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    const menu = screen.getByRole("menu", { name: "Chuyển nhanh tài khoản demo" });
    expect(within(menu).getByText("Nhân sự (HR)")).toBeTruthy();
    expect(within(menu).getByText("Quản lý")).toBeTruthy();
    expect(within(menu).getByText("Nhân viên")).toBeTruthy();
    expect(within(menu).getByText("Quản trị viên")).toBeTruthy();

    const currentItem = within(menu).getByRole("menuitem", { name: /Minh Anh \(HR\)/ }) as HTMLButtonElement;
    expect(currentItem.disabled).toBe(true);
    expect(within(currentItem).getByText("Đang dùng")).toBeTruthy();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();

    await user.click(trigger);
    expect(screen.getByRole("menu")).toBeTruthy();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("switches account, resets session, updates auth cache, and redirects to dashboard", async () => {
    const nextUser: CurrentUser = {
      id: "u-mgr",
      email: "manager.demo@example.com",
      role: "MANAGER",
      is_active: true,
      employee_id: "emp-mgr",
    };
    mocks.switchAccount.mockResolvedValue(nextUser);
    const user = userEvent.setup();
    const { cache } = mount();
    const removeSpy = vi.spyOn(cache, "removeQueries");
    const setQuerySpy = vi.spyOn(cache, "setQueryData");
    const invalidateSpy = vi.spyOn(cache, "invalidateQueries");

    await user.click(await screen.findByRole("button", { name: /Minh Anh \(HR\)/ }));
    await user.click(screen.getByRole("menuitem", { name: /Nguyễn Lan/ }));

    await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/dashboard"));
    expect(mocks.switchAccount.mock.calls[0]?.[0]).toBe("manager.demo@example.com");
    expect(mocks.resetApiSession).toHaveBeenCalledTimes(2);
    expect(setQuerySpy).toHaveBeenCalledWith(["auth", "me"], nextUser);
    expect(removeSpy).toHaveBeenCalledWith({ predicate: expect.any(Function) });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["demo", "status"] });
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("shows an error alert when switching account fails", async () => {
    mocks.switchAccount.mockRejectedValue(new Error("switch failed"));
    const user = userEvent.setup();
    mount();

    await user.click(await screen.findByRole("button", { name: /Minh Anh \(HR\)/ }));
    await user.click(screen.getByRole("menuitem", { name: /Phạm Thanh Bình/ }));

    expect(await screen.findByRole("alert")).toSatisfy(
      (el: HTMLElement) => el.textContent?.includes("Không thể chuyển tài khoản. Thử lại.") ?? false,
    );
    expect(mocks.push).not.toHaveBeenCalled();
  });
});
