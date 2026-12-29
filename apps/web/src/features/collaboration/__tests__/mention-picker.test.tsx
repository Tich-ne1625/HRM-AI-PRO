// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Person } from "../api";
import { MentionPicker } from "../mention-picker";

const mocks = vi.hoisted(() => ({
  people: vi.fn(),
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: "HR" } }),
}));

vi.mock("../api", () => ({
  collaborationApi: { people: mocks.people },
}));

function Harness() {
  const [selected, setSelected] = useState<Person[]>([]);
  return <MentionPicker selected={selected} change={setSelected} departmentId="d1" />;
}

function mount() {
  const cache = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={cache}>
      <Harness />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.resetAllMocks();
});

describe("MentionPicker", () => {
  it("opens options, retries on error, selects and removes mentions, and searches empty state", async () => {
    mocks.people
      .mockRejectedValueOnce(new Error("fail"))
      .mockResolvedValueOnce({
        items: [{ id: "p1", name: "Minh Anh", role: "HR", department: null, department_id: null }],
        has_more: true,
      })
      .mockResolvedValue({ items: [], has_more: false });

    const user = userEvent.setup();
    mount();

    await user.click(screen.getByRole("button", { name: /@ Nhắc người liên quan/ }));
    expect(await screen.findByText(/Không tải được danh sách/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));

    expect(await screen.findByText("Minh Anh")).toBeTruthy();
    await user.click(screen.getByRole("checkbox"));
    expect(screen.getByRole("button", { name: "Bỏ nhắc Minh Anh" })).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Sau" }));
    expect(await screen.findByText("Không tìm thấy người phù hợp.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Trước" }));

    await user.type(screen.getByLabelText("Tìm người để @nhắc"), "xyz");
    await waitFor(() => expect(mocks.people).toHaveBeenCalledWith("xyz", 1, undefined, undefined, "d1"));

    await user.click(screen.getByRole("button", { name: "Bỏ nhắc Minh Anh" }));
    expect(screen.queryByRole("button", { name: "Bỏ nhắc Minh Anh" })).toBeNull();
  });
});
