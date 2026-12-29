// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Cycle } from "../../cycles/api";
import { CloseCycle } from "../close-cycle";

const mocks = vi.hoisted(() => ({
  close: vi.fn(),
}));

vi.mock("../api", () => ({
  performanceApi: { close: mocks.close },
}));

const cycle: Cycle = {
  id: "c1",
  name: "Q4",
  start_date: "2026-10-01",
  end_date: "2026-12-31",
  status: "ACTIVE",
  version: 3,
  policy: { schema_version: 1, kpi_weight: "70", feedback_weight: "30", kpi_cap: null },
  policy_source_version: 1,
  policy_is_preview: false,
  participant_count: 5,
  can_edit: false,
  can_activate: false,
  activated_at: "2026-10-01T00:00:00Z",
};

beforeEach(() => {
  vi.resetAllMocks();
});

describe("CloseCycle", () => {
  it("supports cancel, error reload, and confirmed closure", async () => {
    mocks.close.mockRejectedValueOnce(new Error("blocked")).mockResolvedValueOnce({
      id: "c1",
      status: "CLOSED",
      version: 4,
    });
    const cache = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={cache}>
        <CloseCycle cycle={cycle} />
      </QueryClientProvider>,
    );

    await user.click(screen.getByRole("button", { name: "Đóng chu kỳ" }));
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(screen.queryByRole("group", { name: "Xác nhận đóng chu kỳ" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Đóng chu kỳ" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận đóng chu kỳ" }));
    expect(await screen.findByRole("alert")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Tải bản mới" }));
    await user.click(screen.getByRole("button", { name: "Đóng chu kỳ" }));
    await user.click(screen.getByRole("button", { name: "Xác nhận đóng chu kỳ" }));
    await waitFor(() => expect(mocks.close).toHaveBeenLastCalledWith("c1", 3));
  });
});
