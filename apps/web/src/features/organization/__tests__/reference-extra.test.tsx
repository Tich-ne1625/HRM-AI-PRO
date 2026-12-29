// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ReferenceManagement } from "../reference-management";

const mocks = vi.hoisted(() => ({
  role: "HR",
  references: vi.fn(),
  saveReference: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));

vi.mock("../api", async (original) => {
  const actual = await original<typeof import("../api")>();
  return {
    ...actual,
    organizationApi: {
      ...actual.organizationApi,
      references: mocks.references,
      saveReference: mocks.saveReference,
    },
  };
});

function mount(kind: "departments" | "positions" = "positions") {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <ReferenceManagement kind={kind} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.role = "HR";
});

describe("ReferenceManagement extra coverage", () => {
  it("handles error retry, filtering, editing, and reactivation on positions", async () => {
    const posRow = {
      id: "pos-1",
      code: "DEV",
      title: "Kỹ sư",
      is_active: false,
      created_at: "2026-01-01",
      updated_at: "2026-01-01",
    };
    mocks.references
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValue({ items: [posRow], total: 1, page: 1, page_size: 20 });
    mocks.saveReference.mockResolvedValue({});

    const user = userEvent.setup();
    mount("positions");

    expect(await screen.findByText("Không thể tải danh sách.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("DEV")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Kích hoạt DEV" }));
    await waitFor(() =>
      expect(mocks.saveReference).toHaveBeenCalledWith("positions", "pos-1", { is_active: true }),
    );

    await user.click(screen.getByRole("button", { name: "Chỉnh sửa DEV" }));
    await user.clear(screen.getByLabelText("Tên chức danh"));
    await user.type(screen.getByLabelText("Tên chức danh"), "Kỹ sư trưởng");
    await user.click(screen.getByRole("button", { name: "Lưu thay đổi" }));
    await waitFor(() =>
      expect(mocks.saveReference).toHaveBeenCalledWith("positions", "pos-1", {
        code: "DEV",
        title: "Kỹ sư trưởng",
        is_active: false,
      }),
    );

    mocks.references.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    await user.type(screen.getByLabelText("Tìm chức danh"), "NONE");
    await user.selectOptions(screen.getByLabelText("Trạng thái"), "true");
    await user.click(screen.getByRole("button", { name: "Lọc" }));
    expect(await screen.findByText("Chưa có chức danh phù hợp.")).toBeTruthy();
  });
});
