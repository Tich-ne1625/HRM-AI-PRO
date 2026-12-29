// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CoachingButton, exclusivePanelEvent } from "../entry";

const mocks = vi.hoisted(() => ({
  role: "HR",
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));

vi.mock("../panel", () => ({
  CoachingPanel: ({ back, dirty }: { back: () => void; dirty: (v: boolean) => void }) => (
    <div>
      <span>MockPanel</span>
      <button type="button" onClick={() => dirty(true)}>
        MarkDirty
      </button>
      <button type="button" onClick={back}>
        Back
      </button>
    </div>
  ),
}));

beforeEach(() => {
  mocks.role = "HR";
});

describe("CoachingButton standalone entry", () => {
  it("enforces role visibility, exclusive panel guard, and dirty discard confirmation", async () => {
    const cache = new QueryClient();
    const user = userEvent.setup();

    // HR only sees CoachingButton for CYCLE anchor, not PLAN
    const planView = render(
      <QueryClientProvider client={cache}>
        <CoachingButton anchor={{ kind: "PLAN", id: "p1" }} />
      </QueryClientProvider>,
    );
    expect(planView.container.innerHTML).toBe("");

    // Exclusive event cancelled -> shows warning
    const blockListener = (e: Event) => e.preventDefault();
    window.addEventListener(exclusivePanelEvent, blockListener);
    render(
      <QueryClientProvider client={cache}>
        <CoachingButton anchor={{ kind: "CYCLE", id: "c1" }} />
      </QueryClientProvider>,
    );
    await user.click(screen.getByRole("button", { name: "Trao đổi với cố vấn AI" }));
    expect(screen.getByRole("status").textContent).toContain("Chat đang có bản nháp");
    window.removeEventListener(exclusivePanelEvent, blockListener);

    // Open standalone dialog, mark dirty, test continue vs discard
    await user.click(screen.getByRole("button", { name: "Trao đổi với cố vấn AI" }));
    expect(screen.getByText("MockPanel")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "MarkDirty" }));
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("alert").textContent).toContain("Bạn có bản nhập chưa gửi.");

    await user.click(screen.getByRole("button", { name: "Tiếp tục soạn" }));
    expect(screen.queryByRole("alert")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Back" }));
    await user.click(screen.getByRole("button", { name: "Bỏ bản nhập và đóng" }));
    expect(screen.queryByText("MockPanel")).toBeNull();
  });
});
