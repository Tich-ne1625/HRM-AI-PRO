// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AssignmentWorkspace } from "../assignment-workspace";

const mocks = vi.hoisted(() => ({
  cycles: vi.fn(),
  participants: vi.fn(),
  references: vi.fn(),
}));

vi.mock("../../cycles/api", () => ({
  reviewApi: {
    cycles: mocks.cycles,
    participants: mocks.participants,
  },
}));

vi.mock("../../organization/api", async (original) => {
  const actual = await original<typeof import("../../organization/api")>();
  return {
    ...actual,
    organizationApi: { ...actual.organizationApi, references: mocks.references },
  };
});

function mount(onSelect = vi.fn()) {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <AssignmentWorkspace onSelect={onSelect} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.references.mockResolvedValue({
    items: [{ id: "d1", code: "ENG", name: "Kỹ thuật", is_active: true, created_at: "", updated_at: "" }],
    total: 1,
    page: 1,
    page_size: 20,
  });
});

describe("AssignmentWorkspace", () => {
  it("selects cycle status, filters participants by search & department, and resets filters", async () => {
    mocks.cycles
      .mockResolvedValueOnce({
        items: [{ id: "c1", name: "Q4 Active" }],
        total: 1,
        page: 1,
        page_size: 20,
      })
      .mockResolvedValueOnce({
        items: [],
        total: 0,
        page: 1,
        page_size: 20,
      });
    mocks.participants.mockResolvedValue({
      items: [
        {
          id: "p1",
          cycle_id: "c1",
          employee_id: "e1",
          employee_code: "EMP01",
          display_name: "Nguyễn An",
          department_id: "d1",
          department_name: "Kỹ thuật",
          position_title: "Dev",
          evidence_version: 1,
          is_snapshot: false,
          can_manage_kpis: true,
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    });
    const onSelect = vi.fn();
    const user = userEvent.setup();
    mount(onSelect);

    await screen.findByText("Q4 Active");
    await user.selectOptions(screen.getByLabelText("Chu kỳ cần phân công"), "c1");
    expect(await screen.findByText("EMP01 · Nguyễn An")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: /EMP01 · Nguyễn An/ }));
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ id: "p1" }), "c1");

    await user.type(screen.getByLabelText("Tìm người được đánh giá"), "An");
    await user.click(screen.getByRole("button", { name: "Tìm nhân viên" }));
    await waitFor(() =>
      expect(mocks.participants).toHaveBeenCalledWith("c1", {
        page: 1,
        q: "An",
        department_id: "",
      }),
    );

    await user.click(screen.getByRole("button", { name: "Bỏ lọc" }));
    await waitFor(() =>
      expect(mocks.participants).toHaveBeenCalledWith("c1", {
        page: 1,
        q: "",
        department_id: "",
      }),
    );

    // Switch cycle status to CLOSED with empty cycles list
    await user.selectOptions(screen.getByLabelText("Trạng thái kỳ"), "CLOSED");
    expect(await screen.findByText(/Không có kỳ ở trạng thái này/)).toBeTruthy();
  });
});
