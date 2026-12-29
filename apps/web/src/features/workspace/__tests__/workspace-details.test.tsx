// @vitest-environment jsdom
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useContext, useEffect } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { UserRole } from "../../auth/types";
import { DetailContext, type DetailLocation } from "../detail-context";
import { WorkspaceDetails } from "../workspace-details";

const mocks = vi.hoisted(() => ({
  role: "HR" as UserRole,
  pathname: "/dashboard",
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mocks.pathname,
}));

vi.mock("../../auth/auth-provider", () => ({
  useAuth: () => ({ user: { id: "u1", role: mocks.role } }),
}));

vi.mock("../../cycles/cycle-detail", () => ({
  CycleDetail: ({ id }: { id: string }) => <div>CycleDetail:{id}</div>,
}));
vi.mock("../../organization/employee-detail", () => ({
  EmployeeDetail: ({ id }: { id: string }) => <div>EmployeeDetail:{id}</div>,
}));
vi.mock("../../organization/manager-handover", () => ({
  ManagerHandoverReceipt: ({ id }: { id: string }) => <div>HandoverReceipt:{id}</div>,
}));
vi.mock("../../kpis/employee-kpis", () => ({
  EmployeeKpis: ({ id, cycle }: { id: string; cycle: string }) => <div>EmployeeKpis:{id}:{cycle}</div>,
}));
vi.mock("../../performance/report", () => ({
  PerformanceReport: ({ employeeId, cycleId }: { employeeId: string; cycleId: string }) => (
    <div>PerformanceReport:{employeeId}:{cycleId}</div>
  ),
}));
vi.mock("../../feedback/summary", () => ({
  FeedbackSummary: ({ employeeId, cycleId }: { employeeId: string; cycleId: string }) => (
    <div>FeedbackSummary:{employeeId}:{cycleId}</div>
  ),
}));
vi.mock("../../feedback/detail", () => ({
  FeedbackDetail: ({ id }: { id: string }) => <div>FeedbackDetail:{id}</div>,
}));
vi.mock("../../feedback/administration", () => ({
  FeedbackAdministration: ({ participantId, cycleId }: { participantId: string; cycleId: string }) => (
    <div>FeedbackAdministration:{participantId}:{cycleId}</div>
  ),
}));

function Harness({ target, blockGuard = false }: { target: DetailLocation; blockGuard?: boolean }) {
  const ctx = useContext(DetailContext);
  useEffect(() => {
    if (!blockGuard || !ctx) return;
    return ctx.registerGuard?.(() => false);
  }, [blockGuard, ctx]);
  return (
    <div>
      <button type="button" onClick={() => ctx?.open(target)}>
        Open
      </button>
      <button type="button" onClick={() => ctx?.close()}>
        CloseCtx
      </button>
      <span>active:{String(ctx?.active)}</span>
    </div>
  );
}

beforeEach(() => {
  mocks.role = "HR";
  mocks.pathname = "/dashboard";
});

describe("WorkspaceDetails", () => {
  it.each([
    [{ kind: "cycle", id: "c1", cycle: "c1", href: "/review-cycles/c1" }, "CycleDetail:c1"],
    [{ kind: "employee", id: "e1", cycle: "", href: "/employees/e1" }, "EmployeeDetail:e1"],
    [{ kind: "handover", id: "h1", cycle: "", href: "/manager-handovers/h1" }, "HandoverReceipt:h1"],
    [{ kind: "kpis", id: "e1", cycle: "c1", href: "/employees/e1/kpis?cycle_id=c1" }, "EmployeeKpis:e1:c1"],
    [{ kind: "performance", id: "e1", cycle: "c1", href: "/employees/e1/performance?cycle_id=c1" }, "PerformanceReport:e1:c1"],
    [{ kind: "feedback-summary", id: "e1", cycle: "c1", href: "/employees/e1/feedback?cycle_id=c1" }, "FeedbackSummary:e1:c1"],
    [{ kind: "assignment", id: "a1", cycle: "", href: "/feedback/a1" }, "FeedbackDetail:a1"],
    [{ kind: "administration", id: "p1", cycle: "c1", href: "/feedback-administration?participant_id=p1&cycle_id=c1" }, "FeedbackAdministration:p1:c1"],
  ] as [DetailLocation, string][])(
    "opens and renders %s inside modal dialog and closes cleanly",
    async (location, expectedText) => {
      const user = userEvent.setup();
      render(
        <WorkspaceDetails>
          <Harness target={location} />
        </WorkspaceDetails>,
      );

      await user.click(screen.getByRole("button", { name: "Open" }));
      expect(await screen.findByText(expectedText)).toBeTruthy();
      expect(screen.getByText("active:true")).toBeTruthy();

      await user.click(screen.getByRole("button", { name: "CloseCtx" }));
      await waitFor(() => expect(screen.getByText("active:false")).toBeTruthy());
    },
  );

  it("blocks disallowed routes for EMPLOYEE", async () => {
    mocks.role = "EMPLOYEE";
    const user = userEvent.setup();
    render(
      <WorkspaceDetails>
        <Harness
          target={{
            kind: "administration",
            id: "p1",
            cycle: "c1",
            href: "/feedback-administration?participant_id=p1&cycle_id=c1",
          }}
        />
      </WorkspaceDetails>,
    );

    await user.click(screen.getByRole("button", { name: "Open" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Chức năng không thuộc vai trò của bạn.");
  });

  it("prevents opening or closing when a registered guard returns false", async () => {
    const user = userEvent.setup();
    render(
      <WorkspaceDetails>
        <Harness blockGuard target={{ kind: "assignment", id: "a1", cycle: "", href: "/feedback/a1" }} />
      </WorkspaceDetails>,
    );
    await user.click(screen.getByRole("button", { name: "Open" }));
    expect(screen.queryByText("FeedbackDetail:a1")).toBeNull();
    expect(screen.getByText("active:false")).toBeTruthy();
  });
});
