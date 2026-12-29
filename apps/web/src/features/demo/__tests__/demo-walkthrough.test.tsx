// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { CurrentUser } from "../../auth/types";
import type { DemoStatus } from "../api";
import { DemoWalkthrough } from "../demo-walkthrough";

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
  reset: vi.fn<() => Promise<{ status: string }>>(),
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
    reset: mocks.reset,
  },
}));

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const result = render(
    <QueryClientProvider client={cache}>
      <DemoWalkthrough />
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
    accounts: [],
  });
});

describe("DemoWalkthrough", () => {
  it("renders nothing when demo_mode is false or user is absent", async () => {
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
      ai_mode: "demo_mock",
      accounts: [],
    });
    const second = mount();
    await waitFor(() => expect(mocks.status).toHaveBeenCalledTimes(2));
    expect(second.container.innerHTML).toBe("");
  });

  it("opens and closes the 5-step walkthrough drawer and toggles step completion", async () => {
    const user = userEvent.setup();
    mount();

    const fab = await screen.findByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" });
    expect(fab.textContent).toContain("Kịch bản Demo (0/5)");

    await user.click(fab);
    const drawer = screen.getByRole("complementary", { name: "Kịch bản trình diễn InsightHR" });
    const items = within(drawer).getAllByRole("listitem");
    expect(items).toHaveLength(5);

    // Step 1 and Step 5 match hr.demo@example.com
    expect(within(drawer).getAllByText("Đúng vai trò")).toHaveLength(2);

    const markButtons = within(drawer).getAllByRole("button", { name: "Đánh dấu xong" });
    await user.click(markButtons[0]!);
    expect(items[0]!.classList.contains("is-done")).toBe(true);
    expect(within(items[0]!).getByRole("button", { name: "Bỏ đánh dấu" })).toBeTruthy();

    await user.click(within(drawer).getByRole("button", { name: "Đóng hướng dẫn demo" }));
    expect(
      screen.getByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }).textContent,
    ).toContain("Kịch bản Demo (1/5)");

    // Reopen and unmark
    await user.click(screen.getByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }));
    await user.click(screen.getByRole("button", { name: "Bỏ đánh dấu" }));
    await user.click(screen.getByRole("button", { name: "Đóng hướng dẫn demo" }));
    expect(
      screen.getByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }).textContent,
    ).toContain("Kịch bản Demo (0/5)");
  });

  it("switches account and navigates when jumping to a step owned by another role", async () => {
    const nextUser: CurrentUser = {
      id: "u-binh",
      email: "binh.demo@example.com",
      role: "EMPLOYEE",
      is_active: true,
      employee_id: "emp-binh",
    };
    mocks.switchAccount.mockResolvedValue(nextUser);
    const user = userEvent.setup();
    const { cache } = mount();
    const removeSpy = vi.spyOn(cache, "removeQueries");
    const setQuerySpy = vi.spyOn(cache, "setQueryData");

    await user.click(await screen.findByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }));
    const goButtons = screen.getAllByRole("button", { name: "Đi tới bước này" });
    // Step 2 belongs to binh.demo@example.com
    await user.click(goButtons[1]!);

    await waitFor(() => expect(mocks.switchAccount).toHaveBeenCalledWith("binh.demo@example.com"));
    expect(mocks.resetApiSession).toHaveBeenCalledTimes(2);
    expect(setQuerySpy).toHaveBeenCalledWith(["auth", "me"], nextUser);
    expect(removeSpy).toHaveBeenCalledWith({ predicate: expect.any(Function) });
    expect(mocks.push).toHaveBeenCalledWith("/work-management");
    expect(
      screen.getByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }).textContent,
    ).toContain("Kịch bản Demo (1/5)");
  });

  it("navigates directly without switching account when already on the step role", async () => {
    const user = userEvent.setup();
    mount();

    await user.click(await screen.findByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }));
    const goButtons = screen.getAllByRole("button", { name: "Đi tới bước này" });
    // Step 1 belongs to hr.demo@example.com (current user)
    await user.click(goButtons[0]!);

    await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/dashboard"));
    expect(mocks.switchAccount).not.toHaveBeenCalled();
  });

  it("requires confirmation before resetting demo data and redirects to /login on confirm", async () => {
    mocks.reset.mockResolvedValue({ status: "ok" });
    const user = userEvent.setup();
    const { cache } = mount();
    const removeSpy = vi.spyOn(cache, "removeQueries");
    const setQuerySpy = vi.spyOn(cache, "setQueryData");

    await user.click(await screen.findByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }));
    await user.click(screen.getAllByRole("button", { name: "Đánh dấu xong" })[0]!);
    await user.click(screen.getByRole("button", { name: "Khôi phục dữ liệu Demo ban đầu" }));

    const alert = screen.getByRole("alert");
    expect(within(alert).getByText("Đặt lại toàn bộ dữ liệu demo về trạng thái sạch ban đầu?")).toBeTruthy();

    await user.click(within(alert).getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(mocks.reset).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Khôi phục dữ liệu Demo ban đầu" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận khôi phục" }));

    await waitFor(() => expect(mocks.reset).toHaveBeenCalledTimes(1));
    expect(mocks.resetApiSession).toHaveBeenCalledTimes(1);
    expect(setQuerySpy).toHaveBeenCalledWith(["auth", "me"], null);
    expect(removeSpy).toHaveBeenCalledWith({ predicate: expect.any(Function) });
    expect(mocks.push).toHaveBeenCalledWith("/login");
    expect(
      screen.getByRole("button", { name: "Mở kịch bản hướng dẫn demo 5 bước" }).textContent,
    ).toContain("Kịch bản Demo (0/5)");
  });
});
